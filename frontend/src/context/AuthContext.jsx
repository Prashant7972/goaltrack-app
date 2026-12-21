import { createContext, useContext, useEffect, useState } from "react";
import api, { refreshAccessToken, setAccessToken } from "../api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [activeOrg, setActiveOrg] = useState(null);
  const [loading, setLoading] = useState(true);

  const selectOrg = (org) => {
    setActiveOrg(org || null);
    if (org) localStorage.setItem("active_org_id", String(org.id));
    else localStorage.removeItem("active_org_id");
  };

  useEffect(() => {
    refreshAccessToken()
      .then((token) => {
        if (!token) return null;
        return Promise.all([api.get("/auth/me/"), api.get("/organizations/")]);
      })
      .then((res) => {
        if (!res) return;
        const [meRes, orgRes] = res;
        setUser(meRes.data);
        const saved = localStorage.getItem("active_org_id");
        selectOrg(orgRes.data.find((o) => String(o.id) === saved) || orgRes.data[0]);
      })
      .catch(() => {
        setAccessToken(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const saveAuth = async (tokens, userData) => {
    setAccessToken(tokens.access);
    setUser(userData);
    const orgRes = await api.get("/organizations/");
    selectOrg(orgRes.data[0]);
  };

  const refreshOrgs = async () => {
    const orgRes = await api.get("/organizations/");
    const list = orgRes.data;
    selectOrg(activeOrg ? list.find((o) => o.id === activeOrg.id) || list[0] : list[0]);
  };

  const logout = async () => {
    try {
      await api.post("/auth/logout/", {});
    } catch (err) {
      if (err?.response?.status === 401) {
        const refreshed = await refreshAccessToken();
        if (refreshed) {
          await api.post("/auth/logout/", {}).catch(() => {});
        }
      }
    } finally {
      setAccessToken(null);
      setUser(null);
      selectOrg(null);
    }
  };

  return (
    <AuthContext.Provider value={{ user, activeOrg, loading, saveAuth, selectOrg, refreshOrgs, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
