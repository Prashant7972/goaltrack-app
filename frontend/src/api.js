export const API_ORIGIN = import.meta.env.VITE_API_ORIGIN || "";
export const WS_ORIGIN = API_ORIGIN
  ? API_ORIGIN.replace(/^http/, "ws")
  : `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}`;

let accessToken = null;
let refreshPromise = null;

export function setAccessToken(token) {
  accessToken = token || null;
}

export function getAccessToken() {
  return accessToken;
}

export async function refreshAccessToken() {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const refRes = await fetch(`${API_ORIGIN}/api/v1/auth/token/refresh/`, {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({}),
        });
        if (!refRes.ok) {
          accessToken = null;
          return null;
        }
        const refData = await refRes.json();
        accessToken = refData.access || null;
        return accessToken;
      } catch {
        accessToken = null;
        return null;
      }
    })().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

async function request(method, path, body, retried = false) {
  const headers = {};
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const res = await fetch(`${API_ORIGIN}/api/v1${path}`, {
    method,
    credentials: "include",
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (res.status === 401 && !retried && !path.includes("/auth/")) {
    const newAccess = await refreshAccessToken();
    if (newAccess) {
      return request(method, path, body, true);
    }
    accessToken = null;
    window.location.href = "/login";
    throw new Error("Session expired.");
  }

  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    const isHtml =
      (res.headers.get("content-type") || "").includes("text/html") ||
      /^\s*<!doctype|^\s*<html/i.test(text);
    data = {
      detail: isHtml
        ? `Request failed (HTTP ${res.status}).`
        : text.slice(0, 200) || `Request failed (HTTP ${res.status}).`,
    };
  }

  if (!res.ok) {
    const err = new Error(data?.detail || "Request failed");
    err.response = { status: res.status, data };
    throw err;
  }

  return { data };
}

const api = {
  get: (path) => request("GET", path),
  post: (path, body) => request("POST", path, body),
  patch: (path, body) => request("PATCH", path, body),
  delete: (path) => request("DELETE", path),
};

export function getErrorMessage(err, fallback = "Something went wrong.") {
  const data = err?.response?.data;
  if (!data) return fallback;
  if (typeof data.detail === "string") return data.detail;
  const firstKey = Object.keys(data)[0];
  if (firstKey && Array.isArray(data[firstKey])) return `${firstKey}: ${data[firstKey][0]}`;
  if (firstKey && typeof data[firstKey] === "string") return data[firstKey];
  return fallback;
}

export async function runApi(setError, fallback, fn) {
  setError("");
  try {
    return await fn();
  } catch (err) {
    setError(getErrorMessage(err, fallback));
    return null;
  }
}

export default api;
