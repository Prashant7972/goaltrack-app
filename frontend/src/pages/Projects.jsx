import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FolderKanban, Layers, Plus, Trash2 } from "lucide-react";
import api, { getErrorMessage } from "../api";
import { useAuth } from "../context/AuthContext";

export default function Projects() {
  const { activeOrg } = useAuth();
  const [projects, setProjects] = useState([]);
  const [members, setMembers] = useState([]);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ name: "", key: "", lead: "", description: "" });
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const isViewer = activeOrg?.role === "viewer";

  const fetchData = async () => {
    if (!activeOrg) return;
    try {
      const [pRes, mRes] = await Promise.all([
        api.get(`/workspace/projects/?organization=${activeOrg.id}`),
        api.get(`/organizations/${activeOrg.id}/members/`),
      ]);
      setProjects(pRes.data);
      setMembers(mRes.data);
    } catch (err) {
      setError(getErrorMessage(err, "Failed to load projects."));
    }
  };

  useEffect(() => {
    fetchData();
  }, [activeOrg]);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!activeOrg) return;
    setError("");
    try {
      await api.post("/workspace/projects/", {
        ...form,
        organization: activeOrg.id,
        key: form.key.trim().toUpperCase(),
        lead: form.lead || null,
      });
      setForm({ name: "", key: "", lead: "", description: "" });
      setShowCreate(false);
      fetchData();
    } catch (err) {
      setError(getErrorMessage(err, "Could not create project."));
    }
  };

  const handleDelete = async (id) => {
    setError("");
    try {
      await api.delete(`/workspace/projects/${id}/`);
      fetchData();
    } catch (err) {
      setError(getErrorMessage(err, "Could not delete project."));
    }
  };

  if (!activeOrg) return <div className="card">Please select or create an organization first.</div>;

  return (
    <div>
      <div className="page-header">
        <h2>Projects</h2>
        {!isViewer && (
          <button className="btn btn-primary" onClick={() => setShowCreate(!showCreate)}>
            <Plus size={16} /> Create Project
          </button>
        )}
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {showCreate && !isViewer && (
        <div className="card">
          <h3 style={{ marginBottom: "1rem", color: "var(--blue-900)" }}>New Project</h3>
          <form onSubmit={handleCreate} className="grid-2">
            <div className="form-group">
              <label>Project Name</label>
              <input
                className="form-control"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="e.g. Core Platform"
                required
              />
            </div>
            <div className="form-group">
              <label>Project Key (2–10 chars)</label>
              <input
                className="form-control"
                value={form.key}
                onChange={(e) => setForm({ ...form, key: e.target.value.toUpperCase() })}
                placeholder="e.g. GT"
                maxLength={10}
                required
              />
            </div>
            <div className="form-group">
              <label>Project Lead</label>
              <select
                className="form-control"
                value={form.lead}
                onChange={(e) => setForm({ ...form, lead: e.target.value })}
              >
                <option value="">Unassigned</option>
                {members.map((m) => (
                  <option key={m.user} value={m.user}>{m.user_name}</option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label>Description</label>
              <input
                className="form-control"
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
              />
            </div>
            <div style={{ gridColumn: "1 / -1", display: "flex", gap: "0.5rem" }}>
              <button type="submit" className="btn btn-primary">Create Project</button>
              <button type="button" className="btn btn-secondary" onClick={() => setShowCreate(false)}>Cancel</button>
            </div>
          </form>
        </div>
      )}

      <div className="grid-2">
        {projects.map((p) => (
          <div key={p.id} className="card" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.45rem" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "0.55rem" }}>
                  <span className="badge" style={{ background: "#2563eb", color: "#fff" }}>{p.key}</span>
                  <strong style={{ fontSize: "1.08rem", color: "#0f172a" }}>{p.name}</strong>
                </div>
                {!isViewer && (
                  <button className="btn btn-danger" style={{ padding: "0.35rem 0.5rem" }} onClick={() => handleDelete(p.id)}>
                    <Trash2 size={14} />
                  </button>
                )}
              </div>
              <p style={{ fontSize: "0.85rem", color: "#64748b", marginBottom: "0.75rem" }}>
                {p.description || "Software project board & sprint backlog."}
              </p>
              <div style={{ display: "flex", gap: "0.65rem", flexWrap: "wrap", fontSize: "0.8rem", color: "#475569", marginBottom: "1rem" }}>
                <span>Lead: <strong>{p.lead_name || "Unassigned"}</strong></span>
                <span>Issues: <strong>{p.task_count}</strong></span>
                {p.active_sprint_name && (
                  <span className="badge" style={{ background: "#dcfce7", color: "#166534" }}>
                    Active: {p.active_sprint_name}
                  </span>
                )}
              </div>
            </div>

            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button className="btn btn-primary" style={{ flex: 1 }} onClick={() => navigate(`/tasks?project=${p.id}`)}>
                <FolderKanban size={15} /> Open Board
              </button>
              <button className="btn btn-secondary" style={{ flex: 1 }} onClick={() => navigate(`/backlog?project=${p.id}`)}>
                <Layers size={15} /> Backlog & Sprints
              </button>
            </div>
          </div>
        ))}
      </div>

      {projects.length === 0 && (
        <div className="card" style={{ color: "var(--slate-500)" }}>
          No projects yet. Create your first project (e.g. key <code>GT</code>) to organize sprints and auto-number issues like <code>GT-1</code>.
        </div>
      )}
    </div>
  );
}
