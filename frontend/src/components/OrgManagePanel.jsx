import { Check, Copy, Trash2, X } from "lucide-react";

export default function OrgManagePanel({
  org,
  requests,
  members,
  onCopyInvite,
  onClose,
  onRequestAction,
  onRoleChange,
  onRemoveMember,
}) {
  return (
    <div className="card" style={{ marginTop: "1.5rem", border: "1.5px solid #2563eb" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
        <div>
          <h3 style={{ color: "#0f172a" }}>Manage — {org.name}</h3>
          <span style={{ fontSize: "0.82rem", color: "#64748b" }}>
            Invite Code: <code>{org.invite_code}</code>{" "}
            <button
              type="button"
              className="btn btn-secondary"
              style={{ padding: "0.15rem 0.4rem", marginLeft: "0.25rem" }}
              onClick={() => onCopyInvite(org.invite_code)}
            >
              <Copy size={12} />
            </button>
          </span>
        </div>
        <button className="btn btn-secondary" onClick={onClose}>Close</button>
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
                    <button className="btn btn-primary" onClick={() => onRequestAction(r.id, "approve")}>
                      <Check size={14} /> Approve
                    </button>
                    <button className="btn btn-danger" onClick={() => onRequestAction(r.id, "reject")}>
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
                  onChange={(e) => onRoleChange(m.id, e.target.value)}
                >
                  <option value="admin">admin</option>
                  <option value="member">member</option>
                  <option value="viewer">viewer</option>
                </select>
              </td>
              <td>
                <button className="btn btn-danger" onClick={() => onRemoveMember(m.id)}>
                  <Trash2 size={14} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
