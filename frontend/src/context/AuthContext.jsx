import { createContext, useContext, useEffect, useState } from "react";
import api from "../api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [orgs, setOrgs] = useState([]);
  const [activeOrg, setActiveOrg] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadSession = async () => {
    const token = localStorage.getItem("access_token");
    if (!token) {
      setLoading(false);
      return;
    }
    try {
      const [meRes, orgRes] = await Promise.all([
        api.get("/auth/me/"),
        api.get("/organizations/"),
      ]);
      setUser(meRes.data);
      setOrgs(orgRes.data);
      const savedOrgId = localStorage.getItem("active_org_id");
      const found = orgRes.data.find((o) => String(o.id) === savedOrgId) || orgRes.data[0] || null;
      setActiveOrg(found);
      if (found) localStorage.setItem("active_org_id", String(found.id));
    } catch {
      localStorage.removeItem("access_token");
      localStorage.removeItem("refresh_token");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSession();
  }, []);

  const saveAuth = async (tokens, userData) => {
    localStorage.setItem("access_token", tokens.access);
    localStorage.setItem("refresh_token", tokens.refresh);
    setUser(userData);
    const orgRes = await api.get("/organizations/");
    setOrgs(orgRes.data);
    const first = orgRes.data[0] || null;
    setActiveOrg(first);
    if (first) localStorage.setItem("active_org_id", String(first.id));
  };

  const selectOrg = (orgOrId, listOverride = null) => {
    if (orgOrId && typeof orgOrId === "object") {
      setActiveOrg(orgOrId);
      localStorage.setItem("active_org_id", String(orgOrId.id));
      return;
    }
    const source = listOverride || orgs;
    const found = source.find((o) => String(o.id) === String(orgOrId)) || null;
    setActiveOrg(found);
    if (found) localStorage.setItem("active_org_id", String(found.id));
    else localStorage.removeItem("active_org_id");
  };

  const refreshOrgs = async () => {
    const orgRes = await api.get("/organizations/");
    const freshList = orgRes.data;
    setOrgs(freshList);
    if (activeOrg) {
      const updated = freshList.find((o) => o.id === activeOrg.id) || freshList[0] || null;
      setActiveOrg(updated);
      if (updated) localStorage.setItem("active_org_id", String(updated.id));
      else localStorage.removeItem("active_org_id");
    } else if (freshList.length > 0) {
      setActiveOrg(freshList[0]);
      localStorage.setItem("active_org_id", String(freshList[0].id));
    }
    return freshList;
  };

  const logout = () => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    localStorage.removeItem("active_org_id");
    setUser(null);
    setOrgs([]);
    setActiveOrg(null);
  };

  return (
    <AuthContext.Provider
      value={{ user, orgs, activeOrg, loading, saveAuth, selectOrg, refreshOrgs, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
