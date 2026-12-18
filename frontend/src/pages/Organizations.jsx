import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Building2, Check, Copy, LogOut, Plus, Settings, Trash2, Users, X } from "lucide-react";
import api, { runApi } from "../api";
import { useAuth } from "../context/AuthContext";
import UserAvatar from "../components/UserAvatar";

export default function Organizations() {
  const { user, activeOrg, refreshOrgs, selectOrg, logout } = useAuth();
  const [portalOrgs, setPortalOrgs] = useState([]);
  const [portalPage, setPortalPage] = useState(1);
  const [portalMeta, setPortalMeta] = useState({ count: 0, next: null, previous: null });
  const [portalSearch, setPortalSearch] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [managingOrg, setManagingOrg] = useState(null);
  const [members, setMembers] = useState([]);
  const [requests, setRequests] = useState([]);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const navigate = useNavigate();

  const fetchPortal = (page = portalPage, search = portalSearch) =>
    runApi(setError, "Failed to load organizations.", async () => {
      const q = new URLSearchParams({ page: String(page) });
      if (search.trim()) q.set("search", search.trim());
      const res = await api.get(`/organizations/portal/?${q.toString()}`);
      const list = Array.isArray(res.data) ? res.data : res.data.results || [];
      setPortalOrgs(list);
      setPortalMeta({
        count: res.data.count ?? list.length,
        next: res.data.next ?? null,
        previous: res.data.previous ?? null,
      });
    });

  useEffect(() => {
    fetchPortal(portalPage, portalSearch);
  }, [portalPage]);

  const handleOpenWorkspace = (org) => {
    selectOrg(org);
    navigate("/dashboard");
  };

  const handleCreate = (e) => {
    e.preventDefault();
    setSuccess("");
    runApi(setError, "Could not create organization.", async () => {
      const res = await api.post("/organizations/", { name, description });
      await refreshOrgs();
      await fetchPortal();
      selectOrg(res.data);
      setName("");
      setDescription("");
      setShowCreate(false);
      setSuccess(`Organization "${res.data.name}" created!`);
    });
  };

  const handleJoinCode = (e) => {
    e.preventDefault();
    setSuccess("");
    runApi(setError, "Could not join organization.", async () => {
      const res = await api.post("/organizations/join/", { invite_code: inviteCode.trim() });
      await refreshOrgs();
      await fetchPortal();
      selectOrg(res.data);
      setInviteCode("");
      setShowCreate(false);
      setSuccess(`Joined "${res.data.name}"!`);
    });
  };

  const handleApply = (orgId) => {
    setSuccess("");
    runApi(setError, "Could not apply.", async () => {
      await api.post(`/organizations/${orgId}/apply/`);
      await fetchPortal();
      setSuccess("Application submitted! Waiting for admin approval.");
    });
  };

  const openManage = (org) => {
    setManagingOrg(org);
    runApi(setError, "Could not load organization details.", async () => {
      const [mRes, rRes] = await Promise.all([
        api.get(`/organizations/${org.id}/members/`),
        api.get(`/organizations/${org.id}/requests/`),
      ]);
      setMembers(mRes.data);
      setRequests(rRes.data);
    });
  };

  const handleRequestAction = (reqId, action) =>
    runApi(setError, `Could not ${action} request.`, async () => {
      await api.post(`/organizations/${managingOrg.id}/requests/${reqId}/${action}/`);
      await openManage(managingOrg);
      await fetchPortal();
      await refreshOrgs();
    });

  const handleRoleChange = (membershipId, role) =>
    runApi(setError, "Could not update role.", async () => {
      await api.patch(`/organizations/${managingOrg.id}/members/${membershipId}/`, { role });
      await openManage(managingOrg);
      await refreshOrgs();
    });

  const handleRemoveMember = (membershipId) =>
    runApi(setError, "Could not remove member.", async () => {
      await api.delete(`/organizations/${managingOrg.id}/members/${membershipId}/remove/`);
      await openManage(managingOrg);
      await fetchPortal();
      await refreshOrgs();
    });

  return (
    <div style={{ minHeight: "100vh", background: "#f8fafc" }}>
      <header
        style={{
          background: "#ffffff",
          borderBottom: "1px solid #e2e8f0",
          padding: "0.85rem 2rem",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <Building2 size={20} color="#2563eb" />
          <strong style={{ fontSize: "1.05rem", color: "#0f172a" }}>GoalTrack</strong>
          <span className="badge" style={{ background: "#f1f5f9", color: "#475569" }}>Enterprise Portal</span>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "1rem" }}>
          <UserAvatar user={user} size="32px" fontSize="0.78rem" />
          <button
            className="btn btn-danger"
            style={{ padding: "0.4rem 0.75rem", fontSize: "0.82rem" }}
            onClick={() => {
              logout();
              navigate("/login");
            }}
          >
            <LogOut size={14} /> Logout
          </button>
        </div>
      </header>

      <div style={{ maxWidth: "1280px", margin: "0 auto", padding: "2rem" }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "1.5rem", flexWrap: "wrap", gap: "1rem" }}>
          <div>
            <h1 style={{ fontSize: "1.5rem", color: "#0f172a", fontWeight: 700 }}>All Organizations</h1>
            <p style={{ color: "#64748b", fontSize: "0.9rem" }}>
              Manage or switch between workspaces and domains
            </p>
          </div>
          <div style={{ display: "flex", gap: "0.6rem", alignItems: "center", flexWrap: "wrap" }}>
            <input
              type="search"
              className="form-control"
              style={{ width: "220px" }}
              value={portalSearch}
              onChange={(e) => {
                const val = e.target.value;
                setPortalSearch(val);
                setPortalPage(1);
                fetchPortal(1, val);
              }}
              placeholder="Search organizations..."
            />
            <button className="btn btn-primary" onClick={() => setShowCreate(!showCreate)}>
              <Plus size={16} /> Create Organization
            </button>
          </div>
        </div>

        {error && <div className="alert alert-error">{error}</div>}
        {success && <div className="alert alert-success">{success}</div>}

        {showCreate && (
          <div className="grid-2" style={{ marginBottom: "1.5rem" }}>
            <div className="card">
              <h3 style={{ marginBottom: "1rem", color: "var(--blue-900)" }}>Create New Organization</h3>
              <form onSubmit={handleCreate}>
                <div className="form-group">
                  <label>Organization Name</label>
                  <input className="form-control" value={name} onChange={(e) => setName(e.target.value)} required />
                </div>
                <div className="form-group">
                  <label>Description</label>
                  <input className="form-control" value={description} onChange={(e) => setDescription(e.target.value)} />
                </div>
                <button type="submit" className="btn btn-primary">Create Organization</button>
              </form>
            </div>

            <div className="card">
              <h3 style={{ marginBottom: "1rem", color: "var(--blue-900)" }}>Join with Invite Code</h3>
              <form onSubmit={handleJoinCode}>
                <div className="form-group">
                  <label>Invite Code</label>
                  <input
                    className="form-control"
                    value={inviteCode}
                    onChange={(e) => setInviteCode(e.target.value)}
                    placeholder="e.g. A1B2C3D4"
                    required
                  />
                </div>
                <button type="submit" className="btn btn-secondary">Join Instantly</button>
              </form>
            </div>
          </div>
        )}

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))",
            gap: "1.15rem",
          }}
        >
          {portalOrgs.map((org) => {
            const isMember = org.membership_status === "member";
            const isPending = org.membership_status === "pending";
            const isActive = activeOrg?.id === org.id;

            return (
              <div
                key={org.id}
                className="card"
                style={{
                  marginBottom: 0,
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                  border: isActive ? "1.5px solid #2563eb" : "1px solid #e2e8f0",
                }}
              >
                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "0.5rem", marginBottom: "0.5rem" }}>
                    <h3 style={{ fontSize: "1.05rem", color: "#0f172a" }}>{org.name}</h3>
                    {isMember && isActive && (
                      <span className="badge" style={{ background: "#dcfce7", color: "#166534" }}>Active Space</span>
                    )}
                    {isPending && (
                      <span className="badge" style={{ background: "#fef9c3", color: "#854d0e" }}>Application Pending</span>
                    )}
                    {!isMember && !isPending && (
                      <span className="badge" style={{ background: "#f1f5f9", color: "#64748b" }}>Access Restricted</span>
                    )}
                  </div>

                  <p style={{ fontSize: "0.84rem", color: "#64748b", marginBottom: "0.85rem", minHeight: "2.4rem" }}>
                    {org.description || "Collaborative organization workspace."}
                  </p>

                  <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap", marginBottom: "1rem" }}>
                    <span className="badge" style={{ background: "#f1f5f9", color: "#334155" }}>
                      <Users size={11} style={{ marginRight: "3px", verticalAlign: "middle" }} />
                      {org.member_count} {org.member_count === 1 ? "Member" : "Members"}
                    </span>
                    {org.owner_name && (
                      <span className="badge" style={{ background: "#f1f5f9", color: "#334155" }}>
                        Owner: {org.owner_name}
                      </span>
                    )}
                    {org.role && (
                      <span className="badge" style={{ textTransform: "capitalize" }}>
                        {org.role === "admin" ? "Owner" : org.role}
                      </span>
                    )}
                  </div>
                </div>

                <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                  {isMember ? (
                    <>
                      <button
                        className="btn btn-primary"
                        style={{ flex: 1 }}
                        onClick={() => handleOpenWorkspace(org)}
                      >
                        Open Workspace
                      </button>
                      {org.role === "admin" && (
                        <button
                          className="btn btn-secondary"
                          onClick={() => openManage(org)}
                          title="Manage Members & Requests"
                        >
                          <Settings size={15} />
                          {org.pending_requests_count > 0 && (
                            <span style={{ background: "#dc2626", color: "#fff", borderRadius: "999px", padding: "0 5px", fontSize: "0.7rem" }}>
                              {org.pending_requests_count}
                            </span>
                          )}
                        </button>
                      )}
                    </>
                  ) : isPending ? (
                    <button className="btn btn-secondary btn-full" disabled>
                      Application Pending (ADMIN)
                    </button>
                  ) : (
                    <button className="btn btn-primary btn-full" onClick={() => handleApply(org.id)}>
                      Apply to Join
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>

        {(portalMeta.previous || portalMeta.next) && (
          <div style={{ display: "flex", justifyContent: "center", alignItems: "center", gap: "0.75rem", marginTop: "1.25rem" }}>
            <button
              className="btn btn-secondary"
              disabled={!portalMeta.previous}
              onClick={() => setPortalPage((p) => Math.max(1, p - 1))}
            >
              Previous
            </button>
            <span style={{ fontSize: "0.85rem", color: "#475569" }}>
              Page {portalPage} ({portalMeta.count} total)
            </span>
            <button
              className="btn btn-secondary"
              disabled={!portalMeta.next}
              onClick={() => setPortalPage((p) => p + 1)}
            >
              Next
            </button>
          </div>
        )}

        {managingOrg && (
          <div className="card" style={{ marginTop: "1.5rem", border: "1.5px solid #2563eb" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
              <div>
                <h3 style={{ color: "#0f172a" }}>Manage — {managingOrg.name}</h3>
                <span style={{ fontSize: "0.82rem", color: "#64748b" }}>
                  Invite Code: <code>{managingOrg.invite_code}</code>{" "}
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ padding: "0.15rem 0.4rem", marginLeft: "0.25rem" }}
                    onClick={() => {
                      navigator.clipboard?.writeText(managingOrg.invite_code);
                      setSuccess(`Copied invite code: ${managingOrg.invite_code}`);
                    }}
                  >
                    <Copy size={12} />
                  </button>
                </span>
              </div>
              <button className="btn btn-secondary" onClick={() => setManagingOrg(null)}>Close</button>
            </div>

            {requests.length > 0 && (
              <div style={{ marginBottom: "1.25rem" }}>
                <h4 style={{ marginBottom: "0.5rem", color: "#1e40af" }}>Pending Join Requests</h4>
                <table className="table">
                  <tbody>
                    {requests.map((r) => (
                      <tr key={r.id}>
                        <td><strong>{r.user_name}</strong> ({r.user_email})</td>
                        <td style={{ display: "flex", gap: "0.4rem", justifyContent: "flex-end" }}>
                          <button className="btn btn-primary" onClick={() => handleRequestAction(r.id, "approve")}>
                            <Check size={14} /> Approve
                          </button>
                          <button className="btn btn-danger" onClick={() => handleRequestAction(r.id, "reject")}>
                            <X size={14} /> Reject
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <h4 style={{ marginBottom: "0.5rem", color: "#1e40af" }}>Members</h4>
            <table className="table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Remove</th>
                </tr>
              </thead>
              <tbody>
                {members.map((m) => (
                  <tr key={m.id}>
                    <td><strong>{m.user_name}</strong></td>
                    <td>{m.user_email}</td>
                    <td>
                      <select
                        className="form-control"
                        style={{ width: "auto", padding: "0.25rem 0.5rem" }}
                        value={m.role}
                        onChange={(e) => handleRoleChange(m.id, e.target.value)}
                      >
                        <option value="admin">admin</option>
                        <option value="member">member</option>
                        <option value="viewer">viewer</option>
                      </select>
                    </td>
                    <td>
                      <button className="btn btn-danger" onClick={() => handleRemoveMember(m.id)}>
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
