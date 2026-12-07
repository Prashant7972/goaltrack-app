import { useEffect, useState } from "react";
import { Trash2, Edit3 } from "lucide-react";
import api, { getErrorMessage } from "../api";
import { useAuth } from "../context/AuthContext";

const EMPTY_FORM = { title: "", status: "todo", priority: "medium", duration_hours: "1.0", goal: "", assignee: "", due_date: "" };

export default function Tasks() {
  const { activeOrg } = useAuth();
  const [tasks, setTasks] = useState([]);
  const [goals, setGoals] = useState([]);
  const [members, setMembers] = useState([]);
  const [form, setForm] = useState(EMPTY_FORM);
  const [editingId, setEditingId] = useState(null);
  const [error, setError] = useState("");
  const isViewer = activeOrg?.role === "viewer";

  const fetchData = async () => {
    if (!activeOrg) return;
    try {
      const [tRes, gRes, mRes] = await Promise.all([
        api.get(`/workspace/tasks/?organization=${activeOrg.id}`),
        api.get(`/workspace/goals/?organization=${activeOrg.id}`),
        api.get(`/organizations/${activeOrg.id}/members/`),
      ]);
      setTasks(tRes.data);
      setGoals(gRes.data);
      setMembers(mRes.data);
    } catch (err) {
      setError(getErrorMessage(err, "Failed to load tasks."));
    }
  };

  useEffect(() => {
    fetchData();
  }, [activeOrg]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!activeOrg) return;
    setError("");
    const payload = {
      ...form,
      organization: activeOrg.id,
      goal: form.goal || null,
      assignee: form.assignee || null,
      due_date: form.due_date || null,
    };
    try {
      if (editingId) {
        await api.patch(`/workspace/tasks/${editingId}/`, payload);
        setEditingId(null);
      } else {
        await api.post("/workspace/tasks/", payload);
      }
      setForm(EMPTY_FORM);
      fetchData();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to save task."));
    }
  };

  const handleEdit = (t) => {
    setEditingId(t.id);
    setForm({
      title: t.title,
      status: t.status,
      priority: t.priority,
      duration_hours: t.duration_hours || "1.0",
      goal: t.goal || "",
      assignee: t.assignee || "",
      due_date: t.due_date || "",
    });
  };

  const handleDelete = async (id) => {
    setError("");
    try {
      await api.delete(`/workspace/tasks/${id}/`);
      fetchData();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to delete task."));
    }
  };

  if (!activeOrg) return <div className="card">Please select or create an organization first.</div>;

  return (
    <div>
      <div className="page-header">
        <h2>Tasks</h2>
      </div>
      {error && <div className="alert alert-error">{error}</div>}

      {!isViewer && (
        <div className="card">
          <h3 style={{ marginBottom: "1rem", color: "var(--blue-900)" }}>
            {editingId ? "Edit Task" : "New Task"}
          </h3>
          <form onSubmit={handleSubmit} className="grid-2">
            <div className="form-group">
              <label>Task Title</label>
              <input
                className="form-control"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label>Linked Goal (Optional)</label>
              <select
                className="form-control"
                value={form.goal}
                onChange={(e) => setForm({ ...form, goal: e.target.value })}
              >
                <option value="">None</option>
                {goals.map((g) => (
                  <option key={g.id} value={g.id}>{g.title}</option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label>Assignee (Optional)</label>
              <select
                className="form-control"
                value={form.assignee}
                onChange={(e) => setForm({ ...form, assignee: e.target.value })}
              >
                <option value="">Unassigned</option>
                {members.map((m) => (
                  <option key={m.user} value={m.user}>{m.user_name} ({m.user_email})</option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label>Status</label>
              <select
                className="form-control"
                value={form.status}
                onChange={(e) => setForm({ ...form, status: e.target.value })}
              >
                <option value="todo">To Do</option>
                <option value="in_progress">In Progress</option>
                <option value="done">Done</option>
              </select>
            </div>
            <div className="form-group">
              <label>Priority</label>
              <select
                className="form-control"
                value={form.priority}
                onChange={(e) => setForm({ ...form, priority: e.target.value })}
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
              </select>
            </div>
            <div className="form-group">
              <label>Duration (Hours)</label>
              <input
                type="number"
                step="0.5"
                min="0.5"
                className="form-control"
                value={form.duration_hours}
                onChange={(e) => setForm({ ...form, duration_hours: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label>Due Date</label>
              <input
                type="date"
                className="form-control"
                value={form.due_date}
                onChange={(e) => setForm({ ...form, due_date: e.target.value })}
              />
            </div>
            <div style={{ gridColumn: "1 / -1" }}>
              <button type="submit" className="btn btn-primary">
                {editingId ? "Update Task" : "Add Task"}
              </button>
              {editingId && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ marginLeft: "0.5rem" }}
                  onClick={() => {
                    setEditingId(null);
                    setForm(EMPTY_FORM);
                  }}
                >
                  Cancel
                </button>
              )}
            </div>
          </form>
        </div>
      )}

      <div className="card">
        <table className="table">
          <thead>
            <tr>
              <th>Title</th>
              <th>Goal</th>
              <th>Task Owner</th>
              <th>Assignee</th>
              <th>Status</th>
              <th>Priority</th>
              <th>Duration</th>
              <th>Logged</th>
              <th>Due Date</th>
              {!isViewer && <th>Actions</th>}
            </tr>
          </thead>
          <tbody>
            {tasks.map((t) => (
              <tr key={t.id}>
                <td><strong>{t.title}</strong></td>
                <td>{t.goal_title || "—"}</td>
                <td>{t.created_by_name || "—"}</td>
                <td>{t.assignee_name || "—"}</td>
                <td><span className="badge">{t.status}</span></td>
                <td>{t.priority}</td>
                <td>{t.duration_hours}h</td>
                <td>{(t.logged_hours ?? 0).toFixed(1)}h</td>
                <td>{t.due_date || "—"}</td>
                {!isViewer && (
                  <td style={{ display: "flex", gap: "0.4rem" }}>
                    <button className="btn btn-secondary" onClick={() => handleEdit(t)}><Edit3 size={15} /></button>
                    <button className="btn btn-danger" onClick={() => handleDelete(t.id)}><Trash2 size={15} /></button>
                  </td>
                )}
              </tr>
            ))}
            {tasks.length === 0 && (
              <tr><td colSpan={isViewer ? 8 : 9} style={{ color: "var(--slate-500)" }}>No tasks yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
