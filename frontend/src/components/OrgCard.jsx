import { Settings, Users } from "lucide-react";

export default function OrgCard({ org, isActive, onOpenWorkspace, onManage, onApply }) {
  const isMember = org.membership_status === "member";
  const isPending = org.membership_status === "pending";

  return (
    <div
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
              onClick={() => onOpenWorkspace(org)}
            >
              Open Workspace
            </button>
            {org.role === "admin" && (
              <button
                className="btn btn-secondary"
                onClick={() => onManage(org)}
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
          <button className="btn btn-primary btn-full" onClick={() => onApply(org.id)}>
            Apply to Join
          </button>
        )}
      </div>
    </div>
  );
}
