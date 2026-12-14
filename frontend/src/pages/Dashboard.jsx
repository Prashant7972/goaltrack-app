import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "../api";
import { useAuth } from "../context/AuthContext";

export default function Dashboard() {
  const { activeOrg } = useAuth();
  const [analytics, setAnalytics] = useState(null);

  useEffect(() => {
    if (!activeOrg) return;
    api
      .get(`/workspace/analytics/?organization=${activeOrg.id}`)
      .then((res) => setAnalytics(res.data))
      .catch(() => {});
  }, [activeOrg]);

  if (!activeOrg) {
    return (
      <div className="card">
        <h2>No Active Organization</h2>
        <p style={{ margin: "0.75rem 0", color: "var(--slate-500)" }}>
          Select or create an organization from the All Organizations portal.
        </p>
        <Link to="/organizations" className="btn btn-primary">
          Go to All Organizations
        </Link>
      </div>
    );
  }

  const daily = analytics?.daily_volume || [];
  const maxHours = Math.max(...daily.map((d) => d.hours), 1);
  const velocity = analytics?.sprint_velocity || [];
  const maxPoints = Math.max(...velocity.map((s) => s.total_points || s.completed_points), 1);
  const workload = analytics?.assignee_workload || [];
  const totalTasks = analytics?.total_tasks || 0;
  const status = analytics?.status_counts || { todo: 0, in_progress: 0, in_review: 0, done: 0 };

  const pct = (count) => (totalTasks > 0 ? Math.round((count / totalTasks) * 100) : 0);

  return (
    <div>
      <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem" }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
            <h2 style={{ fontSize: "1.25rem", color: "#0f172a" }}>Workspace & Task Analytics</h2>
            <span className="badge" style={{ background: "#eff6ff", color: "#2563eb" }}>• Live Analytics</span>
          </div>
          <p style={{ fontSize: "0.85rem", color: "#64748b", marginTop: "0.2rem" }}>
            Real-time goal progress, task duration, and tracked hours for {activeOrg.name}.
          </p>
        </div>
        <Link to="/tasks" className="btn btn-secondary">Manage Tasks</Link>
      </div>

      <div className="grid-3" style={{ marginBottom: "1.25rem" }}>
        <div className="card" style={{ marginBottom: 0 }}>
          <div style={{ color: "#64748b", fontSize: "0.82rem" }}>Total Goals</div>
          <div style={{ fontSize: "1.8rem", fontWeight: 700, color: "#1d4ed8" }}>{analytics?.total_goals ?? 0}</div>
        </div>
        <div className="card" style={{ marginBottom: 0 }}>
          <div style={{ color: "#64748b", fontSize: "0.82rem" }}>Estimated Task Duration</div>
          <div style={{ fontSize: "1.8rem", fontWeight: 700, color: "#1d4ed8" }}>
            {(analytics?.total_estimated_hours ?? 0).toFixed(1)}h
          </div>
        </div>
        <div className="card" style={{ marginBottom: 0 }}>
          <div style={{ color: "#64748b", fontSize: "0.82rem" }}>Logged Hours</div>
          <div style={{ fontSize: "1.8rem", fontWeight: 700, color: "#16a34a" }}>
            {(analytics?.total_logged_hours ?? 0).toFixed(1)}h
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3 style={{ fontSize: "1rem", color: "#0f172a" }}>7-Day Tracked Hours Volume</h3>
          <p style={{ fontSize: "0.8rem", color: "#64748b", marginBottom: "1.5rem" }}>
            Daily logged work hours for this organization
          </p>
          <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", height: "160px", gap: "0.75rem", paddingTop: "1rem" }}>
            {daily.map((d) => {
              const barHeight = Math.max((d.hours / maxHours) * 110, d.hours > 0 ? 14 : 6);
              return (
                <div key={d.date} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: "0.35rem" }}>
                  <span style={{ fontSize: "0.75rem", fontWeight: 600, color: "#2563eb" }}>{d.hours}h</span>
                  <div
                    style={{
                      width: "100%",
                      maxWidth: "42px",
                      height: `${barHeight}px`,
                      background: "linear-gradient(180deg, #3b82f6 0%, #1d4ed8 100%)",
                      borderRadius: "6px 6px 2px 2px",
                    }}
                  />
                  <span style={{ fontSize: "0.75rem", color: "#64748b" }}>{d.day}</span>
                </div>
              );
            })}
          </div>
        </div>

        <div className="card">
          <h3 style={{ fontSize: "1rem", color: "#0f172a" }}>Task Status Distribution</h3>
          <p style={{ fontSize: "0.8rem", color: "#64748b", marginBottom: "1.25rem" }}>
            Breakdown across {totalTasks} total tasks
          </p>

          {[
            { label: "Completed (Done)", count: status.done, color: "#16a34a" },
            { label: "In Review", count: status.in_review || 0, color: "#7c3aed" },
            { label: "In Progress", count: status.in_progress, color: "#2563eb" },
            { label: "To Do", count: status.todo, color: "#94a3b8" },
          ].map((row) => {
            const p = pct(row.count);
            return (
              <div key={row.label} style={{ marginBottom: "1rem" }}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.85rem", marginBottom: "0.3rem" }}>
                  <strong>{row.label}</strong>
                  <span style={{ color: "#475569" }}>{p}% ({row.count} tasks)</span>
                </div>
                <div style={{ height: "8px", background: "#f1f5f9", borderRadius: "999px", overflow: "hidden" }}>
                  <div style={{ width: `${p}%`, height: "100%", background: row.color, borderRadius: "999px" }} />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      <div className="grid-2" style={{ marginTop: "1.25rem" }}>
        <div className="card">
          <h3 style={{ fontSize: "1rem", color: "#0f172a" }}>Sprint Velocity (Story Points)</h3>
          <p style={{ fontSize: "0.8rem", color: "#64748b", marginBottom: "1.25rem" }}>
            Completed vs. committed points across recent completed sprints
          </p>
          {velocity.length === 0 ? (
            <div style={{ color: "#64748b", fontSize: "0.86rem" }}>Complete a sprint to see velocity history.</div>
          ) : (
            <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-around", height: "150px", gap: "0.75rem" }}>
              {velocity.map((s) => {
                const hTotal = Math.max((s.total_points / maxPoints) * 100, 8);
                const hDone = Math.max((s.completed_points / maxPoints) * 100, s.completed_points > 0 ? 8 : 0);
                return (
                  <div key={s.id} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: "0.3rem" }}>
                    <span style={{ fontSize: "0.72rem", fontWeight: 600, color: "#16a34a" }}>
                      {s.completed_points}/{s.total_points} pts
                    </span>
                    <div style={{ display: "flex", alignItems: "flex-end", gap: "4px", height: "105px" }}>
                      <div style={{ width: "16px", height: `${hTotal}px`, background: "#cbd5e1", borderRadius: "4px 4px 0 0" }} title="Committed" />
                      <div style={{ width: "16px", height: `${hDone}px`, background: "#16a34a", borderRadius: "4px 4px 0 0" }} title="Completed" />
                    </div>
                    <span style={{ fontSize: "0.72rem", color: "#64748b", textAlign: "center" }}>{s.name}</span>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="card">
          <h3 style={{ fontSize: "1rem", color: "#0f172a" }}>Team Workload</h3>
          <p style={{ fontSize: "0.8rem", color: "#64748b", marginBottom: "1rem" }}>
            Open vs. done issues and estimates per assignee
          </p>
          <table className="table">
            <thead>
              <tr>
                <th>Member</th>
                <th>Open</th>
                <th>Done</th>
                <th>Est.</th>
              </tr>
            </thead>
            <tbody>
              {workload.map((w) => (
                <tr key={w.name}>
                  <td><strong>{w.name}</strong></td>
                  <td>{w.open_tasks}</td>
                  <td>{w.done_tasks}</td>
                  <td>{w.estimated_hours.toFixed(1)}h · {w.story_points} pts</td>
                </tr>
              ))}
              {workload.length === 0 && (
                <tr><td colSpan="4" style={{ color: "#64748b" }}>No tasks yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
