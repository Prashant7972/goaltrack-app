import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  ArrowLeftRight,
  Calendar,
  CheckSquare,
  Clock,
  FolderKanban,
  Layers,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  Target,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

export default function Layout() {
  const { user, activeOrg, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const initials = (user?.full_name || user?.email || "U")
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="app-layout" style={{ background: "#f8fafc" }}>
      <aside
        style={{
          width: "230px",
          background: "#ffffff",
          borderRight: "1px solid #e2e8f0",
          display: "flex",
          flexDirection: "column",
          padding: "1.25rem 0.9rem",
        }}
      >
        <Link
          to="/organizations"
          style={{
            display: "flex",
            alignItems: "center",
            gap: "0.65rem",
            textDecoration: "none",
            padding: "0 0.4rem 1.25rem",
            borderBottom: "1px solid #f1f5f9",
            marginBottom: "1rem",
          }}
        >
          <div
            style={{
              width: "34px",
              height: "34px",
              borderRadius: "10px",
              background: "#2563eb",
              color: "#fff",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <Target size={18} />
          </div>
          <div>
            <div style={{ fontWeight: 700, fontSize: "0.98rem", color: "#0f172a" }}>GoalTrack</div>
            <div style={{ fontSize: "0.72rem", color: "#64748b" }}>Organization Hub</div>
          </div>
        </Link>

        <nav style={{ display: "flex", flexDirection: "column", gap: "0.25rem", flex: 1 }}>
          {[
            { to: "/dashboard", icon: <LayoutDashboard size={17} />, label: "Track & Analytics" },
            { to: "/projects", icon: <FolderKanban size={17} />, label: "Projects" },
            { to: "/backlog", icon: <Layers size={17} />, label: "Backlog & Sprints" },
            { to: "/tasks", icon: <CheckSquare size={17} />, label: "Board & Issues" },
            { to: "/goals", icon: <Target size={17} />, label: "Goals (Epics)" },
            { to: "/messages", icon: <MessageSquare size={17} />, label: "Messages" },
            { to: "/calendar", icon: <Calendar size={17} />, label: "Calendar" },
            { to: "/track", icon: <Clock size={17} />, label: "Time Logs" },
          ].map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              style={({ isActive }) => ({
                display: "flex",
                alignItems: "center",
                gap: "0.65rem",
                padding: "0.6rem 0.75rem",
                borderRadius: "8px",
                textDecoration: "none",
                fontSize: "0.88rem",
                fontWeight: isActive ? 600 : 500,
                background: isActive ? "#eff6ff" : "transparent",
                color: isActive ? "#2563eb" : "#475569",
              })}
            >
              {item.icon}
              {item.label}
            </NavLink>
          ))}
        </nav>

        <button
          onClick={handleLogout}
          style={{
            display: "flex",
            alignItems: "center",
            gap: "0.6rem",
            padding: "0.6rem 0.75rem",
            borderRadius: "8px",
            border: "1px solid #fee2e2",
            background: "#fff5f5",
            color: "#dc2626",
            fontWeight: 600,
            fontSize: "0.85rem",
            cursor: "pointer",
          }}
        >
          <LogOut size={16} /> Logout
        </button>
      </aside>

      <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
        <header
          style={{
            background: "#ffffff",
            borderBottom: "1px solid #e2e8f0",
            padding: "0.75rem 1.75rem",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", flexWrap: "wrap" }}>
            <span style={{ fontSize: "0.85rem", color: "#64748b" }}>Active Organization:</span>
            <strong style={{ fontSize: "0.95rem", color: "#0f172a" }}>
              {activeOrg ? activeOrg.name : "None Selected"}
            </strong>
            {activeOrg?.role && (
              <span className="badge" style={{ textTransform: "capitalize" }}>
                {activeOrg.role === "admin" ? "Owner" : activeOrg.role}
              </span>
            )}
            <Link
              to="/organizations"
              className="btn btn-secondary"
              style={{ padding: "0.35rem 0.7rem", fontSize: "0.82rem" }}
            >
              <ArrowLeftRight size={14} /> Switch Organization
            </Link>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "0.65rem" }}>
            <div
              style={{
                width: "34px",
                height: "34px",
                borderRadius: "50%",
                background: "#dbeafe",
                color: "#1e40af",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontWeight: 700,
                fontSize: "0.8rem",
              }}
            >
              {initials}
            </div>
            <div style={{ lineHeight: 1.2 }}>
              <div style={{ fontSize: "0.85rem", fontWeight: 600, color: "#0f172a" }}>{user?.full_name}</div>
              <div style={{ fontSize: "0.75rem", color: "#64748b" }}>{user?.email}</div>
            </div>
          </div>
        </header>

        <main className="main-content" style={{ padding: "1.5rem 1.75rem" }}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
