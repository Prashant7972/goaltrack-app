export const API_ORIGIN = import.meta.env.VITE_API_ORIGIN || "http://127.0.0.1:8000";
export const WS_ORIGIN = API_ORIGIN.replace(/^http/, "ws");

let refreshPromise = null;

async function refreshAccessToken() {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const refresh = localStorage.getItem("refresh_token");
      if (!refresh) return null;
      try {
        const refRes = await fetch(`${API_ORIGIN}/api/v1/auth/token/refresh/`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh }),
        });
        if (!refRes.ok) return null;
        const refData = await refRes.json();
        localStorage.setItem("access_token", refData.access);
        if (refData.refresh) localStorage.setItem("refresh_token", refData.refresh);
        return refData.access;
      } catch {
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
  const token = localStorage.getItem("access_token");
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const res = await fetch(`${API_ORIGIN}/api/v1${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (res.status === 401 && !retried && !path.includes("/auth/")) {
    const newAccess = await refreshAccessToken();
    if (newAccess) {
      return request(method, path, body, true);
    }
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    window.location.href = "/login";
    throw new Error("Session expired.");
  }

  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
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
