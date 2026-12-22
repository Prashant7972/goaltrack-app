import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "../api";
import { useAuth } from "../context/AuthContext";
import { formatSuccessRatio } from "../components/SectionMetrics";

export default function Dashboard() {
  const { activeOrg } = useAuth();
  const [analytics, setAnalytics] = useState(null);

  useEffect(() => {
    if (!activeOrg) return;
    api
      .get(`/workspace/analytics/?organization=${activeOrg.id}`)
      .then((res) => setAnalytics(res.data))
      .catch(() => {});
  }, [activeOrg?.id]);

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
  const projectBreakdown = analytics?.project_breakdown || [];
  const workload = analytics?.assignee_workload || [];
  const totalTasks = analytics?.total_tasks || 0;
  const status = analytics?.status_counts || { todo: 0, in_progress: 0, in_review: 0, done: 0 };
  const summary = analytics?.completion_summary || {
    done_tasks: 0,
    completed_on_time: 0,
    completed_avg: 0,
    completed_late: 0,
    overdue_grace: 0,
    overdue_incomplete: 0,
    good_count: 0,
    avg_count: 0,
    low_count: 0,
    tasks_with_deadline: 0,
    evaluated_deadlined_tasks: 0,
    completion_rate: 0,
    success_ratio: null,
    on_time_success_ratio: null,
    avg_completeness: 0,
  };
  const overallRatio = summary.success_ratio ?? summary.on_time_success_ratio;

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

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: "1rem", marginBottom: "1.25rem" }}>
        <div className="card" style={{ marginBottom: 0 }}>
          <div style={{ color: "#64748b", fontSize: "0.82rem" }}>Completion Rate</div>
          <div style={{ fontSize: "1.7rem", fontWeight: 700, color: "#16a34a" }}>
            {summary.completion_rate.toFixed(1)}%
          </div>
          <div style={{ fontSize: "0.75rem", color: "#64748b" }}>
            {summary.done_tasks}/{totalTasks} tasks completed
          </div>
        </div>
        <div className="card" style={{ marginBottom: 0 }}>
          <div style={{ color: "#64748b", fontSize: "0.82rem" }}>Success Ratio</div>
          <div style={{ fontSize: "1.7rem", fontWeight: 700, color: "#1d4ed8" }}>
            {formatSuccessRatio(overallRatio)}
          </div>
          <div style={{ fontSize: "0.75rem", color: "#64748b" }}>
            Good 100% · Avg (≤2h) 50% · Low (&gt;2h) 0% ({summary.evaluated_deadlined_tasks ?? 0} rated)
          </div>
        </div>
        <div className="card" style={{ marginBottom: 0 }}>
          <div style={{ color: "#64748b", fontSize: "0.82rem" }}>Avg. Completeness</div>
          <div style={{ fontSize: "1.7rem", fontWeight: 700, color: "#7c3aed" }}>
            {summary.avg_completeness.toFixed(1)}%
          </div>
          <div style={{ fontSize: "0.75rem", color: "#64748b" }}>
            Subtask / status progress across tasks
          </div>
        </div>
        <div className="card" style={{ marginBottom: 0 }}>
          <div style={{ color: "#64748b", fontSize: "0.82rem" }}>Good / Avg / Low</div>
          <div style={{ fontSize: "1.55rem", fontWeight: 700, display: "flex", gap: "0.45rem", alignItems: "center" }}>
            <span style={{ color: "#16a34a" }}>{summary.good_count ?? summary.completed_on_time}</span>
            <span style={{ color: "#94a3b8", fontSize: "1.1rem" }}>/</span>
            <span style={{ color: "#ca8a04" }}>{summary.avg_count ?? 0}</span>
            <span style={{ color: "#94a3b8", fontSize: "1.1rem" }}>/</span>
            <span style={{ color: "#dc2626" }}>{summary.low_count ?? (summary.completed_late + summary.overdue_incomplete)}</span>
          </div>
          <div style={{ fontSize: "0.75rem", color: "#64748b" }}>
            On time / ≤2h late / &gt;2h late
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

      <div className="card" style={{ marginTop: "1.25rem" }}>
        <h3 style={{ fontSize: "1rem", color: "#0f172a" }}>Project Completeness & Success Ratio</h3>
        <p style={{ fontSize: "0.8rem", color: "#64748b", marginBottom: "1rem" }}>
          Individual roll-up across visible tasks for each project (Completeness vs. weighted 3-tier timeliness)
        </p>
        <div style={{ overflowX: "auto" }}>
          <table className="table">
            <thead>
              <tr>
                <th>Project</th>
                <th>Done / Total</th>
                <th>Completeness</th>
                <th>Good / Avg / Low</th>
                <th>Success Ratio</th>
              </tr>
            </thead>
            <tbody>
              {projectBreakdown.map((p) => (
                <tr key={p.project_id}>
                  <td>
                    <span className="badge" style={{ background: "#2563eb", color: "#fff", marginRight: "0.45rem" }}>{p.project_key}</span>
                    <strong>{p.project_name}</strong>
                  </td>
                  <td>{p.done_tasks}/{p.total_tasks} ({p.completion_rate}%)</td>
                  <td>{p.completeness_percent}%</td>
                  <td>
                    <span style={{ color: "#166534", fontWeight: 600 }}>{p.good_count}</span>
                    {" / "}
                    <span style={{ color: "#854d0e", fontWeight: 600 }}>{p.avg_count}</span>
                    {" / "}
                    <span style={{ color: "#dc2626", fontWeight: 600 }}>{p.low_count}</span>
                  </td>
                  <td><strong>{formatSuccessRatio(p.success_ratio)}</strong></td>
                </tr>
              ))}
              {projectBreakdown.length === 0 && (
                <tr><td colSpan="5" style={{ color: "#64748b" }}>No projects yet.</td></tr>
              )}
            </tbody>
          </table>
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
          <h3 style={{ fontSize: "1rem", color: "#0f172a" }}>Team Workload & Success Ratio</h3>
          <p style={{ fontSize: "0.8rem", color: "#64748b", marginBottom: "1rem" }}>
            Completed, on-time, late, overdue, and completeness percentage per assignee
          </p>
          <div style={{ overflowX: "auto" }}>
            <table className="table">
              <thead>
                <tr>
                  <th>Member</th>
                  <th>Done/Total</th>
                  <th>Good / Avg / Low</th>
                  <th>Avg %</th>
                  <th>Success Ratio</th>
                </tr>
              </thead>
              <tbody>
                {workload.map((w) => (
                  <tr key={w.assignee_id ?? w.name}>
                    <td><strong>{w.name}</strong></td>
                    <td>{w.done_tasks}/{w.total_tasks ?? w.open_tasks + w.done_tasks} ({w.completion_rate ?? 0}%)</td>
                    <td>
                      <span style={{ color: "#166534", fontWeight: 600 }}>{w.good_count ?? w.completed_on_time ?? 0}</span>
                      {" / "}
                      <span style={{ color: "#854d0e", fontWeight: 600 }}>{w.avg_count ?? 0}</span>
                      {" / "}
                      <span style={{ color: "#dc2626", fontWeight: 600 }}>{w.low_count ?? ((w.completed_late ?? 0) + (w.overdue_tasks ?? 0))}</span>
                    </td>
                    <td>{w.avg_completeness ?? 0}%</td>
                    <td>
                      <strong>{formatSuccessRatio(w.success_ratio ?? w.on_time_success_ratio)}</strong>
                    </td>
                  </tr>
                ))}
                {workload.length === 0 && (
                  <tr><td colSpan="5" style={{ color: "#64748b" }}>No tasks yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
