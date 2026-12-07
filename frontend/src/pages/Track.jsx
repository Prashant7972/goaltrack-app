import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import api, { getErrorMessage } from "../api";
import { useAuth } from "../context/AuthContext";

export default function Track() {
  const { activeOrg } = useAuth();
  const [logs, setLogs] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [form, setForm] = useState({ task: "", hours: "", date: new Date().toISOString().slice(0, 10), note: "" });
  const [error, setError] = useState("");
  const isViewer = activeOrg?.role === "viewer";

  const fetchData = async () => {
    if (!activeOrg) return;
    try {
      const [lRes, tRes] = await Promise.all([
        api.get(`/workspace/timelogs/?organization=${activeOrg.id}`),
        api.get(`/workspace/tasks/?organization=${activeOrg.id}`),
      ]);
      setLogs(lRes.data);
      setTasks(tRes.data);
    } catch (err) {
      setError(getErrorMessage(err, "Failed to load time logs."));
    }
  };

  useEffect(() => {
    fetchData();
  }, [activeOrg]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!activeOrg) return;
    setError("");
    try {
      await api.post("/workspace/timelogs/", {
        ...form,
        organization: activeOrg.id,
        task: form.task || null,
      });
      setForm({ task: "", hours: "", date: new Date().toISOString().slice(0, 10), note: "" });
      fetchData();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to log time."));
    }
  };

  const handleDelete = async (id) => {
    setError("");
    try {
      await api.delete(`/workspace/timelogs/${id}/`);
      fetchData();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to delete time log."));
    }
  };

  if (!activeOrg) return <div className="card">Please select or create an organization first.</div>;

  const totalHours = logs.reduce((sum, l) => sum + parseFloat(l.hours || 0), 0);

  return (
    <div>
      <div className="page-header">
        <h2>Track Time & Progress</h2>
        <span className="badge">Total: {totalHours.toFixed(1)}h</span>
      </div>
      {error && <div className="alert alert-error">{error}</div>}

      {!isViewer && (
        <div className="card">
          <h3 style={{ marginBottom: "1rem", color: "var(--blue-900)" }}>Log Time</h3>
          <form onSubmit={handleSubmit} className="grid-2">
            <div className="form-group">
              <label>Task (Optional)</label>
              <select
                className="form-control"
                value={form.task}
                onChange={(e) => setForm({ ...form, task: e.target.value })}
              >
                <option value="">General</option>
                {tasks.map((t) => (
                  <option key={t.id} value={t.id}>{t.title}</option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label>Hours</label>
              <input
                type="number"
                step="0.25"
                min="0.25"
                className="form-control"
                value={form.hours}
                onChange={(e) => setForm({ ...form, hours: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label>Date</label>
              <input
                type="date"
                className="form-control"
                value={form.date}
                onChange={(e) => setForm({ ...form, date: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label>Note</label>
              <input
                className="form-control"
                value={form.note}
                onChange={(e) => setForm({ ...form, note: e.target.value })}
                placeholder="What did you work on?"
              />
            </div>
            <div>
              <button type="submit" className="btn btn-primary">Log Time</button>
            </div>
          </form>
        </div>
      )}

      <div className="card">
        <table className="table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Member</th>
              <th>Task</th>
              <th>Hours</th>
              <th>Note</th>
              {!isViewer && <th>Action</th>}
            </tr>
          </thead>
          <tbody>
            {logs.map((l) => (
              <tr key={l.id}>
                <td>{l.date}</td>
                <td>{l.user_name}</td>
                <td>{l.task_title || "General"}</td>
                <td><strong>{l.hours}h</strong></td>
                <td>{l.note || "—"}</td>
                {!isViewer && (
                  <td>
                    <button className="btn btn-danger" onClick={() => handleDelete(l.id)}>
                      <Trash2 size={15} />
                    </button>
                  </td>
                )}
              </tr>
            ))}
            {logs.length === 0 && (
              <tr><td colSpan={isViewer ? 5 : 6} style={{ color: "var(--slate-500)" }}>No time logs yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
