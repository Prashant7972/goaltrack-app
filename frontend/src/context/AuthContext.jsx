import { createContext, useContext, useEffect, useState } from "react";
import api from "../api";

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
    if (!localStorage.getItem("access_token")) {
      setLoading(false);
      return;
    }
    Promise.all([api.get("/auth/me/"), api.get("/organizations/")])
      .then(([meRes, orgRes]) => {
        setUser(meRes.data);
        const saved = localStorage.getItem("active_org_id");
        selectOrg(orgRes.data.find((o) => String(o.id) === saved) || orgRes.data[0]);
      })
      .catch(() => {
        localStorage.removeItem("access_token");
        localStorage.removeItem("refresh_token");
      })
      .finally(() => setLoading(false));
  }, []);

  const saveAuth = async (tokens, userData) => {
    localStorage.setItem("access_token", tokens.access);
    localStorage.setItem("refresh_token", tokens.refresh);
    setUser(userData);
    const orgRes = await api.get("/organizations/");
    selectOrg(orgRes.data[0]);
  };

  const refreshOrgs = async () => {
    const orgRes = await api.get("/organizations/");
    const list = orgRes.data;
    selectOrg(activeOrg ? list.find((o) => o.id === activeOrg.id) || list[0] : list[0]);
  };

  const logout = () => {
    const refresh = localStorage.getItem("refresh_token");
    if (refresh) {
      api.post("/auth/logout/", { refresh }).catch(() => {});
    }
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    setUser(null);
    selectOrg(null);
  };

  return (
    <AuthContext.Provider value={{ user, activeOrg, loading, saveAuth, selectOrg, refreshOrgs, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
