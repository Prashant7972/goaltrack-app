import { useEffect, useState } from "react";
import { ChevronDown, ChevronUp, Edit3, Trash2 } from "lucide-react";
import api, { getErrorMessage } from "../api";
import { useAuth } from "../context/AuthContext";

export default function Goals() {
  const { activeOrg } = useAuth();
  const [goals, setGoals] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [expandedGoalId, setExpandedGoalId] = useState(null);
  const [form, setForm] = useState({ title: "", description: "", status: "planned", progress: 0, target_date: "" });
  const [editingId, setEditingId] = useState(null);
  const [error, setError] = useState("");
  const isViewer = activeOrg?.role === "viewer";

  const fetchGoals = async () => {
    if (!activeOrg) return;
    try {
      const [gRes, tRes] = await Promise.all([
        api.get(`/workspace/goals/?organization=${activeOrg.id}`),
        api.get(`/workspace/tasks/?organization=${activeOrg.id}`),
      ]);
      setGoals(gRes.data);
      setTasks(tRes.data);
    } catch (err) {
      setError(getErrorMessage(err, "Failed to load goals."));
    }
  };

  useEffect(() => {
    fetchGoals();
  }, [activeOrg]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!activeOrg) return;
    setError("");
    const payload = { ...form, organization: activeOrg.id, target_date: form.target_date || null };
    try {
      if (editingId) {
        await api.patch(`/workspace/goals/${editingId}/`, payload);
        setEditingId(null);
      } else {
        await api.post("/workspace/goals/", payload);
      }
      setForm({ title: "", description: "", status: "planned", progress: 0, target_date: "" });
      fetchGoals();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to save goal."));
    }
  };

  const handleEdit = (g) => {
    setEditingId(g.id);
    setForm({
      title: g.title,
      description: g.description || "",
      status: g.status,
      progress: g.progress,
      target_date: g.target_date || "",
    });
  };

  const handleDelete = async (id) => {
    setError("");
    try {
      await api.delete(`/workspace/goals/${id}/`);
      fetchGoals();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to delete goal."));
    }
  };

  if (!activeOrg) return <div className="card">Please select or create an organization first.</div>;

  return (
    <div>
      <div className="page-header">
        <h2>Goals</h2>
      </div>
      {error && <div className="alert alert-error">{error}</div>}

      {!isViewer && (
        <div className="card">
          <h3 style={{ marginBottom: "1rem", color: "var(--blue-900)" }}>
            {editingId ? "Edit Goal" : "New Goal"}
          </h3>
          <form onSubmit={handleSubmit} className="grid-2">
            <div className="form-group">
              <label>Title</label>
              <input
                className="form-control"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label>Status</label>
              <select
                className="form-control"
                value={form.status}
                onChange={(e) => setForm({ ...form, status: e.target.value })}
              >
                <option value="planned">Planned</option>
                <option value="in_progress">In Progress</option>
                <option value="completed">Completed</option>
              </select>
            </div>
            <div className="form-group">
              <label>Progress ({form.progress}%)</label>
              <input
                type="range"
                min="0"
                max="100"
                value={form.progress}
                onChange={(e) => setForm({ ...form, progress: Number(e.target.value) })}
                style={{ width: "100%" }}
              />
            </div>
            <div className="form-group">
              <label>Target Date</label>
              <input
                type="date"
                className="form-control"
                value={form.target_date}
                onChange={(e) => setForm({ ...form, target_date: e.target.value })}
              />
            </div>
            <div className="form-group" style={{ gridColumn: "1 / -1" }}>
              <label>Description</label>
              <input
                className="form-control"
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
              />
            </div>
            <div>
              <button type="submit" className="btn btn-primary">
                {editingId ? "Update Goal" : "Add Goal"}
              </button>
              {editingId && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ marginLeft: "0.5rem" }}
                  onClick={() => {
                    setEditingId(null);
                    setForm({ title: "", description: "", status: "planned", progress: 0, target_date: "" });
                  }}
                >
                  Cancel
                </button>
              )}
            </div>
          </form>
        </div>
      )}

      {goals.map((g) => {
        const goalTasks = tasks.filter((t) => t.goal === g.id);
        const isExpanded = expandedGoalId === g.id;
        return (
          <div key={g.id} className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", flexWrap: "wrap" }}>
                  <strong style={{ fontSize: "1.05rem", color: "#0f172a" }}>{g.title}</strong>
                  <span className="badge">{g.status}</span>
                  <span className="badge" style={{ background: "#f1f5f9", color: "#334155" }}>
                    Owner: {g.owner_name}
                  </span>
                </div>
                {g.description && (
                  <p style={{ fontSize: "0.85rem", color: "#64748b", marginTop: "0.25rem" }}>{g.description}</p>
                )}
                <div style={{ display: "flex", gap: "1rem", fontSize: "0.82rem", color: "#475569", marginTop: "0.45rem", flexWrap: "wrap" }}>
                  <span>Progress: <strong>{g.progress}%</strong></span>
                  <span>Tasks: <strong>{g.completed_task_count}/{g.task_count} done</strong></span>
                  <span>Planned Duration: <strong>{(g.total_duration_hours ?? 0).toFixed(1)}h</strong></span>
                  <span>Logged: <strong>{(g.logged_hours ?? 0).toFixed(1)}h</strong></span>
                  <span>Target: <strong>{g.target_date || "—"}</strong></span>
                </div>
              </div>

              <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                <button
                  className="btn btn-secondary"
                  onClick={() => setExpandedGoalId(isExpanded ? null : g.id)}
                >
                  {isExpanded ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                  Tasks ({goalTasks.length})
                </button>
                {!isViewer && (
                  <>
                    <button className="btn btn-secondary" onClick={() => handleEdit(g)}><Edit3 size={15} /></button>
                    <button className="btn btn-danger" onClick={() => handleDelete(g.id)}><Trash2 size={15} /></button>
                  </>
                )}
              </div>
            </div>

            {isExpanded && (
              <div style={{ marginTop: "1rem", paddingTop: "0.85rem", borderTop: "1px solid var(--slate-200)" }}>
                <table className="table">
                  <thead>
                    <tr>
                      <th>Task</th>
                      <th>Task Owner</th>
                      <th>Assignee</th>
                      <th>Duration</th>
                      <th>Logged</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {goalTasks.map((t) => (
                      <tr key={t.id}>
                        <td><strong>{t.title}</strong></td>
                        <td>{t.created_by_name}</td>
                        <td>{t.assignee_name || "Unassigned"}</td>
                        <td>{t.duration_hours}h</td>
                        <td>{(t.logged_hours ?? 0).toFixed(1)}h</td>
                        <td><span className="badge">{t.status}</span></td>
                      </tr>
                    ))}
                    {goalTasks.length === 0 && (
                      <tr><td colSpan="6" style={{ color: "var(--slate-500)" }}>No tasks linked to this goal yet.</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        );
      })}

      {goals.length === 0 && (
        <div className="card" style={{ color: "var(--slate-500)" }}>No goals yet.</div>
      )}
    </div>
  );
}
