import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Building2, Check, Copy, LogOut, Plus, Settings, Trash2, Users, X } from "lucide-react";
import api, { getErrorMessage } from "../api";
import { useAuth } from "../context/AuthContext";

export default function Organizations() {
  const { user, activeOrg, refreshOrgs, selectOrg, logout } = useAuth();
  const [portalOrgs, setPortalOrgs] = useState([]);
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

  const fetchPortal = async () => {
    try {
      const res = await api.get("/organizations/portal/");
      setPortalOrgs(res.data);
    } catch (err) {
      setError(getErrorMessage(err, "Failed to load organizations."));
    }
  };

  useEffect(() => {
    fetchPortal();
  }, []);

  const handleOpenWorkspace = (org) => {
    selectOrg(org);
    navigate("/dashboard");
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    try {
      const res = await api.post("/organizations/", { name, description });
      const freshList = await refreshOrgs();
      await fetchPortal();
      selectOrg(res.data, freshList);
      setName("");
      setDescription("");
      setShowCreate(false);
      setSuccess(`Organization "${res.data.name}" created!`);
    } catch (err) {
      setError(getErrorMessage(err, "Could not create organization."));
    }
  };

  const handleJoinCode = async (e) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    try {
      const res = await api.post("/organizations/join/", { invite_code: inviteCode.trim() });
      const freshList = await refreshOrgs();
      await fetchPortal();
      selectOrg(res.data, freshList);
      setInviteCode("");
      setShowCreate(false);
      setSuccess(`Joined "${res.data.name}"!`);
    } catch (err) {
      setError(getErrorMessage(err, "Could not join organization."));
    }
  };

  const handleApply = async (orgId) => {
    setError("");
    setSuccess("");
    try {
      await api.post(`/organizations/${orgId}/apply/`);
      await fetchPortal();
      setSuccess("Application submitted! Waiting for admin approval.");
    } catch (err) {
      setError(getErrorMessage(err, "Could not apply."));
    }
  };

  const openManage = async (org) => {
    setManagingOrg(org);
    setError("");
    try {
      const [mRes, rRes] = await Promise.all([
        api.get(`/organizations/${org.id}/members/`),
        api.get(`/organizations/${org.id}/requests/`),
      ]);
      setMembers(mRes.data);
      setRequests(rRes.data);
    } catch (err) {
      setError(getErrorMessage(err, "Could not load organization details."));
    }
  };

  const handleRequestAction = async (reqId, action) => {
    try {
      await api.post(`/organizations/${managingOrg.id}/requests/${reqId}/${action}/`);
      await openManage(managingOrg);
      await fetchPortal();
      await refreshOrgs();
    } catch (err) {
      setError(getErrorMessage(err, `Could not ${action} request.`));
    }
  };

  const handleRoleChange = async (membershipId, role) => {
    try {
      await api.patch(`/organizations/${managingOrg.id}/members/${membershipId}/`, { role });
      await openManage(managingOrg);
      await refreshOrgs();
    } catch (err) {
      setError(getErrorMessage(err, "Could not update role."));
    }
  };

  const handleRemoveMember = async (membershipId) => {
    try {
      await api.delete(`/organizations/${managingOrg.id}/members/${membershipId}/remove/`);
      await openManage(managingOrg);
      await fetchPortal();
      await refreshOrgs();
    } catch (err) {
      setError(getErrorMessage(err, "Could not remove member."));
    }
  };

  const initials = (user?.full_name || user?.email || "U")
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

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
          <div style={{ display: "flex", alignItems: "center", gap: "0.55rem" }}>
            <div
              style={{
                width: "32px",
                height: "32px",
                borderRadius: "50%",
                background: "#dbeafe",
                color: "#1e40af",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontWeight: 700,
                fontSize: "0.78rem",
              }}
            >
              {initials}
            </div>
            <div style={{ lineHeight: 1.2 }}>
              <div style={{ fontSize: "0.82rem", fontWeight: 600 }}>{user?.full_name}</div>
              <div style={{ fontSize: "0.72rem", color: "#64748b" }}>{user?.email}</div>
            </div>
          </div>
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
          <button className="btn btn-primary" onClick={() => setShowCreate(!showCreate)}>
            <Plus size={16} /> Create Organization
          </button>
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
