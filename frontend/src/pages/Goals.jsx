import { useEffect, useState } from "react";
import { ChevronDown, ChevronUp, Edit3, Plus, Trash2, Users } from "lucide-react";
import api, { runApi } from "../api";
import { useAuth } from "../context/AuthContext";
import SectionMetrics from "../components/SectionMetrics";

export default function Goals() {
  const { activeOrg, user } = useAuth();
  const [goals, setGoals] = useState([]);
  const [projects, setProjects] = useState([]);
  const [subgoals, setSubgoals] = useState([]);
  const [orgMembers, setOrgMembers] = useState([]);
  const [expandedGoalId, setExpandedGoalId] = useState(null);
  const [form, setForm] = useState({ project: "", title: "", description: "", status: "planned", progress: 0, target_date: "" });
  const [editingId, setEditingId] = useState(null);
  const [subgoalTitle, setSubgoalTitle] = useState("");
  const [memberToAdd, setMemberToAdd] = useState("");
  const [error, setError] = useState("");
  const isViewer = activeOrg?.role === "viewer";

  const fetchGoals = () => {
    if (!activeOrg) return;
    runApi(setError, "Failed to load goals.", async () => {
      const [gRes, pRes, sgRes, mRes] = await Promise.all([
        api.get(`/workspace/goals/?organization=${activeOrg.id}`),
        api.get(`/workspace/projects/?organization=${activeOrg.id}`),
        api.get(`/workspace/subgoals/?organization=${activeOrg.id}`),
        api.get(`/organizations/${activeOrg.id}/members/`),
      ]);
      setGoals(gRes.data);
      setProjects(pRes.data);
      setSubgoals(sgRes.data);
      setOrgMembers(mRes.data);
      if (!form.project && pRes.data.length > 0) {
        setForm((prev) => ({ ...prev, project: String(pRes.data[0].id) }));
      }
    });
  };

  useEffect(() => {
    fetchGoals();
  }, [activeOrg]);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!activeOrg) return;
    const payload = {
      ...form,
      organization: activeOrg.id,
      project: Number(form.project),
      target_date: form.target_date || null,
    };
    runApi(setError, "Failed to save goal.", async () => {
      if (editingId) {
        await api.patch(`/workspace/goals/${editingId}/`, payload);
        setEditingId(null);
      } else {
        await api.post("/workspace/goals/", payload);
      }
      setForm({ project: projects[0]?.id ? String(projects[0].id) : "", title: "", description: "", status: "planned", progress: 0, target_date: "" });
      fetchGoals();
    });
  };

  const handleEdit = (g) => {
    setEditingId(g.id);
    setForm({
      project: String(g.project),
      title: g.title,
      description: g.description || "",
      status: g.status,
      progress: g.progress,
      target_date: g.target_date || "",
    });
  };

  const handleDelete = (id) =>
    runApi(setError, "Failed to delete goal.", async () => {
      await api.delete(`/workspace/goals/${id}/`);
      fetchGoals();
    });

  const handleAddSubgoal = (e, goalId) => {
    e.preventDefault();
    if (!subgoalTitle.trim()) return;
    runApi(setError, "Failed to create sub-goal.", async () => {
      await api.post("/workspace/subgoals/", {
        organization: activeOrg.id,
        goal: goalId,
        title: subgoalTitle.trim(),
      });
      setSubgoalTitle("");
      fetchGoals();
    });
  };

  const handleDeleteSubgoal = (id) =>
    runApi(setError, "Failed to delete sub-goal.", async () => {
      await api.delete(`/workspace/subgoals/${id}/`);
      fetchGoals();
    });

  const handleAddMember = (goalId) => {
    if (!memberToAdd) return;
    runApi(setError, "Could not add member to goal.", async () => {
      await api.post(`/workspace/goals/${goalId}/add_member/`, { user_id: Number(memberToAdd) });
      setMemberToAdd("");
      fetchGoals();
    });
  };

  const handleRemoveMember = (goalId, userId) =>
    runApi(setError, "Could not remove member from goal.", async () => {
      await api.post(`/workspace/goals/${goalId}/remove_member/`, { user_id: userId });
      fetchGoals();
    });

  if (!activeOrg) return <div className="card">Please select or create an organization first.</div>;

  return (
    <div>
      <div className="page-header">
        <h2>Goals & Sub-Goals</h2>
      </div>
      {error && <div className="alert alert-error">{error}</div>}

      {!isViewer && (
        <div className="card">
          <h3 style={{ marginBottom: "1rem", color: "var(--blue-900)" }}>
            {editingId ? "Edit Goal" : "New Goal (under Project)"}
          </h3>
          {projects.length === 0 ? (
            <div style={{ color: "#64748b", fontSize: "0.9rem" }}>Create a Project first in the Projects tab before creating Goals.</div>
          ) : (
            <form onSubmit={handleSubmit} className="grid-2">
              <div className="form-group">
                <label>Project</label>
                <select className="form-control" value={form.project} onChange={(e) => setForm({ ...form, project: e.target.value })} required>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>{p.key} — {p.name}</option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label>Goal Title</label>
                <input className="form-control" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
              </div>
              <div className="form-group">
                <label>Status</label>
                <select className="form-control" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
                  <option value="planned">Planned</option>
                  <option value="in_progress">In Progress</option>
                  <option value="completed">Completed</option>
                </select>
              </div>
              <div className="form-group">
                <label>Target Date</label>
                <input type="date" className="form-control" value={form.target_date} onChange={(e) => setForm({ ...form, target_date: e.target.value })} />
              </div>
              <div className="form-group">
                <label>Progress ({form.progress}%)</label>
                <input type="range" min="0" max="100" value={form.progress} onChange={(e) => setForm({ ...form, progress: Number(e.target.value) })} style={{ width: "100%" }} />
              </div>
              <div className="form-group">
                <label>Description</label>
                <input className="form-control" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
              </div>
              <div style={{ gridColumn: "1 / -1" }}>
                <button type="submit" className="btn btn-primary">{editingId ? "Update Goal" : "Add Goal"}</button>
                {editingId && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ marginLeft: "0.5rem" }}
                    onClick={() => {
                      setEditingId(null);
                      setForm({ project: projects[0]?.id ? String(projects[0].id) : "", title: "", description: "", status: "planned", progress: 0, target_date: "" });
                    }}
                  >
                    Cancel
                  </button>
                )}
              </div>
            </form>
          )}
        </div>
      )}

      {goals.map((g) => {
        const goalSubgoals = subgoals.filter((sg) => sg.goal === g.id);
        const isExpanded = expandedGoalId === g.id;
        const canManageMembers = !isViewer && (g.owner === user?.id || activeOrg.role === "admin");
        const existingUserIds = new Set((g.members || []).map((m) => m.user));
        const canEditSubgoals = !isViewer && (canManageMembers || existingUserIds.has(user?.id));
        const availableMembers = orgMembers.filter((m) => !existingUserIds.has(m.user));

        return (
          <div key={g.id} className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.55rem", flexWrap: "wrap" }}>
                  <span className="badge" style={{ background: "#2563eb", color: "#fff" }}>{g.project_key}</span>
                  <strong style={{ fontSize: "1.05rem", color: "#0f172a" }}>{g.title}</strong>
                  <span className="badge">{g.status}</span>
                  <span className="badge" style={{ background: "#f1f5f9", color: "#334155" }}>Creator: {g.owner_name}</span>
                  <span className="badge" style={{ background: "#f1f5f9", color: "#334155" }}>
                    <Users size={11} style={{ marginRight: "3px", verticalAlign: "middle" }} />
                    {g.member_count}/10 Members
                  </span>
                </div>
                {g.description && <p style={{ fontSize: "0.85rem", color: "#64748b", marginTop: "0.25rem" }}>{g.description}</p>}
                <div style={{ display: "flex", gap: "1rem", fontSize: "0.82rem", color: "#475569", marginTop: "0.45rem", flexWrap: "wrap" }}>
                  <span>Sub-Goals: <strong>{goalSubgoals.length}</strong></span>
                  <span>Visible Tasks: <strong>{g.completed_task_count}/{g.task_count}</strong></span>
                  <span>Planned Duration: <strong>{(g.total_duration_hours ?? 0).toFixed(1)}h</strong></span>
                  <span>Target: <strong>{g.target_date || "—"}</strong></span>
                </div>
                <SectionMetrics item={g} />
              </div>

              <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                <button className="btn btn-secondary" onClick={() => setExpandedGoalId(isExpanded ? null : g.id)}>
                  {isExpanded ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                  Sub-Goals & Members
                </button>
                {canManageMembers && (
                  <>
                    <button className="btn btn-secondary" onClick={() => handleEdit(g)}><Edit3 size={15} /></button>
                    <button className="btn btn-danger" onClick={() => handleDelete(g.id)}><Trash2 size={15} /></button>
                  </>
                )}
              </div>
            </div>

            {isExpanded && (
              <div style={{ marginTop: "1rem", paddingTop: "0.9rem", borderTop: "1px solid var(--slate-200)", display: "grid", gridTemplateColumns: "1.4fr 1fr", gap: "1.25rem" }}>
                <div>
                  <h4 style={{ color: "var(--blue-900)", marginBottom: "0.55rem" }}>Sub-Goals ({goalSubgoals.length})</h4>
                  <div style={{ display: "flex", flexDirection: "column", gap: "0.4rem", marginBottom: "0.65rem" }}>
                    {goalSubgoals.map((sg) => (
                      <div key={sg.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "0.45rem 0.65rem", background: "#f8fafc", borderRadius: "6px", border: "1px solid #e2e8f0" }}>
                        <div>
                          <strong>{sg.title}</strong>{" "}
                          <span className="badge">{sg.completed_task_count ?? 0}/{sg.task_count} tasks</span>
                          <SectionMetrics item={sg} compact />
                        </div>
                        {canEditSubgoals && (
                          <button className="btn btn-danger" style={{ padding: "0.25rem 0.45rem" }} onClick={() => handleDeleteSubgoal(sg.id)}>
                            <Trash2 size={13} />
                          </button>
                        )}
                      </div>
                    ))}
                    {goalSubgoals.length === 0 && <div style={{ fontSize: "0.84rem", color: "#64748b" }}>No sub-goals yet.</div>}
                  </div>
                  {canEditSubgoals && (
                    <form onSubmit={(e) => handleAddSubgoal(e, g.id)} style={{ display: "flex", gap: "0.4rem" }}>
                      <input className="form-control" style={{ padding: "0.4rem 0.65rem", fontSize: "0.85rem" }} value={subgoalTitle} onChange={(e) => setSubgoalTitle(e.target.value)} placeholder="New sub-goal title..." />
                      <button type="submit" className="btn btn-primary"><Plus size={14} /> Add</button>
                    </form>
                  )}
                </div>

                <div>
                  <h4 style={{ color: "var(--blue-900)", marginBottom: "0.55rem" }}>Goal Members ({g.member_count}/10)</h4>
                  <div style={{ display: "flex", flexDirection: "column", gap: "0.35rem", marginBottom: "0.65rem" }}>
                    {(g.members || []).map((gm) => (
                      <div key={gm.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "0.35rem 0.6rem", background: "#f8fafc", borderRadius: "6px", fontSize: "0.84rem" }}>
                        <span>{gm.user_name} {gm.user === g.owner && <span className="badge">Creator</span>}</span>
                        {canManageMembers && gm.user !== g.owner && (
                          <button className="btn btn-danger" style={{ padding: "0.2rem 0.4rem" }} onClick={() => handleRemoveMember(g.id, gm.user)}>
                            <Trash2 size={12} />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                  {canManageMembers && g.member_count < 10 && availableMembers.length > 0 && (
                    <div style={{ display: "flex", gap: "0.4rem" }}>
                      <select className="form-control" style={{ padding: "0.35rem 0.5rem", fontSize: "0.84rem" }} value={memberToAdd} onChange={(e) => setMemberToAdd(e.target.value)}>
                        <option value="">Select org member...</option>
                        {availableMembers.map((m) => (
                          <option key={m.user} value={m.user}>{m.user_name}</option>
                        ))}
                      </select>
                      <button type="button" className="btn btn-secondary" onClick={() => handleAddMember(g.id)}>Add</button>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        );
      })}

      {goals.length === 0 && <div className="card" style={{ color: "var(--slate-500)" }}>No goals yet.</div>}
    </div>
  );
}
