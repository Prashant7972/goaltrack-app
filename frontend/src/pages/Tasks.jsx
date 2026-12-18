import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CheckSquare, Columns3, List, MessageSquare, Plus, Search, Trash2 } from "lucide-react";
import api, { WS_ORIGIN, runApi } from "../api";
import { useAuth } from "../context/AuthContext";
import TaskDetailModal from "../components/TaskDetailModal";

const EMPTY_FORM = {
  title: "",
  description: "",
  issue_type: "task",
  status: "todo",
  priority: "medium",
  duration_hours: "1.0",
  story_points: "",
  labels: "",
  project: "",
  sprint: "",
  subgoal: "",
  assignee: "",
  due_date: "",
};

const COLUMNS = [
  { key: "todo", label: "To Do", accent: "#64748b" },
  { key: "in_progress", label: "In Progress", accent: "#2563eb" },
  { key: "in_review", label: "In Review", accent: "#7c3aed" },
  { key: "done", label: "Done", accent: "#16a34a" },
];

const TYPE_STYLES = {
  story: { bg: "#dcfce7", color: "#166534" },
  task: { bg: "#dbeafe", color: "#1e40af" },
  bug: { bg: "#fee2e2", color: "#dc2626" },
  subtask: { bg: "#f1f5f9", color: "#475569" },
};

export default function Tasks() {
  const { activeOrg, user } = useAuth();
  const [searchParams] = useSearchParams();
  const [tasks, setTasks] = useState([]);
  const [goals, setGoals] = useState([]);
  const [subgoals, setSubgoals] = useState([]);
  const [projects, setProjects] = useState([]);
  const [sprints, setSprints] = useState([]);
  const [members, setMembers] = useState([]);
  const [viewMode, setViewMode] = useState("board");
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [selectedTaskId, setSelectedTaskId] = useState(null);
  const [draggedId, setDraggedId] = useState(null);
  const [search, setSearch] = useState("");
  const [filterProject, setFilterProject] = useState(searchParams.get("project") || "");
  const [filterSprint, setFilterSprint] = useState("");
  const [filterType, setFilterType] = useState("");
  const [filterPriority, setFilterPriority] = useState("");
  const [filterAssignee, setFilterAssignee] = useState("");
  const [error, setError] = useState("");
  const isViewer = activeOrg?.role === "viewer";

  const fetchData = () => {
    if (!activeOrg) return;
    runApi(setError, "Failed to load tasks.", async () => {
      const [tRes, gRes, sgRes, pRes, sRes, mRes] = await Promise.all([
        api.get(`/workspace/tasks/?organization=${activeOrg.id}`),
        api.get(`/workspace/goals/?organization=${activeOrg.id}`),
        api.get(`/workspace/subgoals/?organization=${activeOrg.id}`),
        api.get(`/workspace/projects/?organization=${activeOrg.id}`),
        api.get(`/workspace/sprints/?organization=${activeOrg.id}`),
        api.get(`/organizations/${activeOrg.id}/members/`),
      ]);
      setTasks(tRes.data);
      setGoals(gRes.data);
      setSubgoals(sgRes.data);
      setProjects(pRes.data);
      setSprints(sRes.data);
      setMembers(mRes.data);
    });
  };

  useEffect(() => {
    fetchData();
    if (!activeOrg) return;
    const token = localStorage.getItem("access_token");
    if (!token) return;
    const ws = new WebSocket(`${WS_ORIGIN}/ws/board/${activeOrg.id}/`);
    ws.onopen = () => {
      ws.send(JSON.stringify({ type: "auth", token }));
    };
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.event === "board_updated") fetchData();
      } catch {
        // Ignore malformed frames.
      }
    };
    return () => ws.close();
  }, [activeOrg?.id]);

  const handleCreate = (e) => {
    e.preventDefault();
    if (!activeOrg) return;
    runApi(setError, "Failed to create issue.", async () => {
      await api.post("/workspace/tasks/", {
        ...form,
        organization: activeOrg.id,
        project: form.project ? Number(form.project) : undefined,
        sprint: form.sprint || null,
        subgoal: Number(form.subgoal),
        assignee: Number(form.assignee || user?.id),
        story_points: form.story_points === "" ? null : Number(form.story_points),
        due_date: form.due_date || null,
      });
      setForm(EMPTY_FORM);
      setShowCreate(false);
      fetchData();
    });
  };

  const handleDropStatus = async (newStatus) => {
    if (!draggedId || isViewer) return;
    const task = tasks.find((t) => t.id === draggedId);
    setDraggedId(null);
    if (!task || task.status === newStatus) return;

    setTasks((prev) => prev.map((t) => (t.id === task.id ? { ...t, status: newStatus } : t)));
    const ok = await runApi(setError, "Could not move issue.", () =>
      api.patch(`/workspace/tasks/${task.id}/`, { status: newStatus })
    );
    fetchData();
    if (!ok) return;
  };

  const handleDelete = (id) =>
    runApi(setError, "Failed to delete issue.", async () => {
      await api.delete(`/workspace/tasks/${id}/`);
      if (selectedTaskId === id) setSelectedTaskId(null);
      fetchData();
    });

  if (!activeOrg) return <div className="card">Please select or create an organization first.</div>;

  const filteredTasks = tasks.filter((t) => {
    if (viewMode === "board" && t.parent) return false;
    if (search && !t.title.toLowerCase().includes(search.toLowerCase()) && !(t.display_key || "").toLowerCase().includes(search.toLowerCase())) return false;
    if (filterProject && String(t.project || "") !== filterProject) return false;
    if (filterSprint === "backlog" && t.sprint) return false;
    if (filterSprint && filterSprint !== "backlog" && String(t.sprint || "") !== filterSprint) return false;
    if (filterType && t.issue_type !== filterType) return false;
    if (filterPriority && t.priority !== filterPriority) return false;
    if (filterAssignee && String(t.assignee || "") !== filterAssignee) return false;
    return true;
  });

  const selectedTask = tasks.find((t) => t.id === selectedTaskId) || null;

  const selectedSubgoalObj = subgoals.find((sg) => String(sg.id) === String(form.subgoal));
  const selectedGoalObj = goals.find((g) => g.id === selectedSubgoalObj?.goal);
  const canAssignOthers = !selectedGoalObj || selectedGoalObj.owner === user?.id || activeOrg.role === "admin";
  const goalMembersList = selectedGoalObj?.members || [];

  return (
    <div>
      <div className="page-header" style={{ flexWrap: "wrap", gap: "0.75rem" }}>
        <h2>Issues & Kanban Board</h2>
        <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
          <button
            className={viewMode === "board" ? "btn btn-primary" : "btn btn-secondary"}
            onClick={() => setViewMode("board")}
          >
            <Columns3 size={16} /> Board
          </button>
          <button
            className={viewMode === "list" ? "btn btn-primary" : "btn btn-secondary"}
            onClick={() => setViewMode("list")}
          >
            <List size={16} /> List
          </button>
          {!isViewer && (
            <button className="btn btn-primary" onClick={() => setShowCreate(!showCreate)}>
              <Plus size={16} /> Create Issue
            </button>
          )}
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {showCreate && !isViewer && (
        <div className="card">
          <h3 style={{ marginBottom: "1rem", color: "var(--blue-900)" }}>Create Issue</h3>
          <form onSubmit={handleCreate} className="grid-2">
            <div className="form-group">
              <label>Summary / Title</label>
              <input className="form-control" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
            </div>
            <div className="form-group">
              <label>Issue Type</label>
              <select className="form-control" value={form.issue_type} onChange={(e) => setForm({ ...form, issue_type: e.target.value })}>
                <option value="story">Story</option>
                <option value="task">Task</option>
                <option value="bug">Bug</option>
              </select>
            </div>
            <div className="form-group">
              <label>Project</label>
              <select className="form-control" value={form.project} onChange={(e) => setForm({ ...form, project: e.target.value, sprint: "" })}>
                <option value="">None</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>{p.key} — {p.name}</option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label>Sprint</label>
              <select className="form-control" value={form.sprint} onChange={(e) => setForm({ ...form, sprint: e.target.value })}>
                <option value="">Backlog</option>
                {sprints
                  .filter((s) => !form.project || String(s.project) === String(form.project))
                  .map((s) => (
                    <option key={s.id} value={s.id}>{s.name} ({s.status})</option>
                  ))}
              </select>
            </div>
            <div className="form-group">
              <label>Sub-Goal (under Project → Goal)</label>
              <select
                className="form-control"
                value={form.subgoal}
                onChange={(e) => {
                  const sg = subgoals.find((x) => String(x.id) === e.target.value);
                  const g = goals.find((x) => x.id === sg?.goal);
                  setForm({
                    ...form,
                    subgoal: e.target.value,
                    project: g ? String(g.project) : form.project,
                    assignee: g && g.owner !== user?.id && activeOrg.role !== "admin" ? String(user?.id) : form.assignee || String(user?.id),
                  });
                }}
                required
              >
                <option value="">Select Sub-Goal...</option>
                {subgoals
                  .filter((sg) => {
                    if (!form.project) return true;
                    const g = goals.find((x) => x.id === sg.goal);
                    return g && String(g.project) === String(form.project);
                  })
                  .map((sg) => (
                    <option key={sg.id} value={sg.id}>{sg.goal_title} → {sg.title}</option>
                  ))}
              </select>
            </div>
            <div className="form-group">
              <label>Assignee {canAssignOthers ? "(Goal Member)" : "(Self Only)"}</label>
              <select
                className="form-control"
                value={form.assignee || String(user?.id || "")}
                onChange={(e) => setForm({ ...form, assignee: e.target.value })}
                disabled={!canAssignOthers}
                required
              >
                {canAssignOthers ? (
                  (goalMembersList.length > 0 ? goalMembersList : members).map((m) => (
                    <option key={m.user} value={m.user}>{m.user_name}</option>
                  ))
                ) : (
                  <option value={user?.id}>{user?.full_name} (You)</option>
                )}
              </select>
            </div>
            <div className="form-group">
              <label>Priority</label>
              <select className="form-control" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
              </select>
            </div>
            <div className="form-group">
              <label>Status</label>
              <select className="form-control" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
                {COLUMNS.map((c) => (
                  <option key={c.key} value={c.key}>{c.label}</option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label>Duration (Hours)</label>
              <input type="number" step="0.5" min="0.5" className="form-control" value={form.duration_hours} onChange={(e) => setForm({ ...form, duration_hours: e.target.value })} required />
            </div>
            <div className="form-group">
              <label>Story Points (Optional)</label>
              <input type="number" min="0" className="form-control" value={form.story_points} onChange={(e) => setForm({ ...form, story_points: e.target.value })} />
            </div>
            <div className="form-group">
              <label>Due Date</label>
              <input type="date" className="form-control" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} />
            </div>
            <div className="form-group">
              <label>Labels (comma-separated)</label>
              <input className="form-control" value={form.labels} onChange={(e) => setForm({ ...form, labels: e.target.value })} placeholder="frontend, urgent" />
            </div>
            <div className="form-group">
              <label>Description</label>
              <input className="form-control" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </div>
            <div style={{ gridColumn: "1 / -1", display: "flex", gap: "0.5rem" }}>
              <button type="submit" className="btn btn-primary">Create</button>
              <button type="button" className="btn btn-secondary" onClick={() => setShowCreate(false)}>Cancel</button>
            </div>
          </form>
        </div>
      )}

      <div className="card" style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", alignItems: "center", padding: "0.85rem 1rem" }}>
        <div style={{ position: "relative", flex: "1 1 200px" }}>
          <Search size={15} style={{ position: "absolute", left: "10px", top: "50%", transform: "translateY(-50%)", color: "#64748b" }} />
          <input
            className="form-control"
            style={{ paddingLeft: "2rem" }}
            placeholder="Search issues..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select className="form-control" style={{ width: "auto" }} value={filterProject} onChange={(e) => { setFilterProject(e.target.value); setFilterSprint(""); }}>
          <option value="">All Projects</option>
          {projects.map((p) => (
            <option key={p.id} value={String(p.id)}>{p.key} — {p.name}</option>
          ))}
        </select>
        <select className="form-control" style={{ width: "auto" }} value={filterSprint} onChange={(e) => setFilterSprint(e.target.value)}>
          <option value="">All Sprints</option>
          <option value="backlog">Backlog</option>
          {sprints
            .filter((s) => !filterProject || String(s.project) === filterProject)
            .map((s) => (
              <option key={s.id} value={String(s.id)}>{s.name}</option>
            ))}
        </select>
        <select className="form-control" style={{ width: "auto" }} value={filterType} onChange={(e) => setFilterType(e.target.value)}>
          <option value="">All Types</option>
          <option value="story">Story</option>
          <option value="task">Task</option>
          <option value="bug">Bug</option>
          <option value="subtask">Subtask</option>
        </select>
        <select className="form-control" style={{ width: "auto" }} value={filterPriority} onChange={(e) => setFilterPriority(e.target.value)}>
          <option value="">All Priorities</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
        <select className="form-control" style={{ width: "auto" }} value={filterAssignee} onChange={(e) => setFilterAssignee(e.target.value)}>
          <option value="">All Assignees</option>
          {members.map((m) => (
            <option key={m.user} value={String(m.user)}>{m.user_name}</option>
          ))}
        </select>
      </div>

      {viewMode === "board" ? (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(230px, 1fr))", gap: "1rem", overflowX: "auto" }}>
          {COLUMNS.map((col) => {
            const colTasks = filteredTasks.filter((t) => t.status === col.key);
            return (
              <div
                key={col.key}
                onDragOver={(e) => e.preventDefault()}
                onDrop={() => handleDropStatus(col.key)}
                style={{
                  background: "#f1f5f9",
                  borderRadius: "12px",
                  padding: "0.75rem",
                  minHeight: "60vh",
                  borderTop: `3px solid ${col.accent}`,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
                  <strong style={{ fontSize: "0.88rem", color: "#0f172a" }}>{col.label}</strong>
                  <span className="badge">{colTasks.length}</span>
                </div>

                <div style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}>
                  {colTasks.map((t) => {
                    const typeStyle = TYPE_STYLES[t.issue_type] || TYPE_STYLES.task;
                    return (
                      <div
                        key={t.id}
                        draggable={!isViewer}
                        onDragStart={() => setDraggedId(t.id)}
                        onClick={() => setSelectedTaskId(t.id)}
                        className="card"
                        style={{
                          marginBottom: 0,
                          padding: "0.85rem",
                          cursor: "pointer",
                          border: "1px solid #e2e8f0",
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.35rem" }}>
                          <span className="badge" style={{ background: typeStyle.bg, color: typeStyle.color, textTransform: "uppercase", fontSize: "0.68rem" }}>
                            {t.issue_type} · {t.display_key}
                          </span>
                          <span style={{ fontSize: "0.72rem", fontWeight: 600, color: t.priority === "high" ? "#dc2626" : "#64748b", textTransform: "uppercase" }}>
                            {t.priority}
                          </span>
                        </div>

                        <div style={{ fontWeight: 600, fontSize: "0.92rem", color: "#0f172a", marginBottom: "0.45rem" }}>
                          {t.title}
                        </div>

                        {t.goal_title && (
                          <div style={{ fontSize: "0.75rem", color: "#1d4ed8", marginBottom: "0.35rem" }}>
                            {t.goal_title} → {t.subgoal_title}
                          </div>
                        )}
                        {t.labels && (
                          <div style={{ display: "flex", gap: "0.3rem", flexWrap: "wrap", marginBottom: "0.45rem" }}>
                            {t.labels.split(",").map((l) => l.trim()).filter(Boolean).map((lbl) => (
                              <span key={lbl} className="badge" style={{ background: "#ede9fe", color: "#5b21b6", fontSize: "0.68rem" }}>
                                {lbl}
                              </span>
                            ))}
                          </div>
                        )}

                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: "0.75rem", color: "#64748b", paddingTop: "0.4rem", borderTop: "1px solid #f1f5f9" }}>
                          <div style={{ display: "flex", gap: "0.55rem", alignItems: "center" }}>
                            <span>{t.duration_hours}h</span>
                            {t.story_points != null && <span>{t.story_points} pts</span>}
                            {t.subtask_count > 0 && (
                              <span style={{ display: "inline-flex", alignItems: "center", gap: "2px" }}>
                                <CheckSquare size={12} /> {t.completed_subtask_count}/{t.subtask_count}
                              </span>
                            )}
                            {t.comment_count > 0 && (
                              <span style={{ display: "inline-flex", alignItems: "center", gap: "2px" }}>
                                <MessageSquare size={12} /> {t.comment_count}
                              </span>
                            )}
                          </div>
                          <span>{t.assignee_name || "Unassigned"}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="card">
          <table className="table">
            <thead>
              <tr>
                <th>Key</th>
                <th>Type</th>
                <th>Title</th>
                <th>Goal</th>
                <th>Assignee</th>
                <th>Status</th>
                <th>Duration</th>
                <th>Subtasks</th>
                {!isViewer && <th>Delete</th>}
              </tr>
            </thead>
            <tbody>
              {filteredTasks.map((t) => (
                <tr key={t.id} onClick={() => setSelectedTaskId(t.id)} style={{ cursor: "pointer" }}>
                  <td><code>{t.display_key}</code></td>
                  <td><span className="badge">{t.issue_type}</span></td>
                  <td><strong>{t.title}</strong></td>
                  <td>{t.goal_title || "—"}</td>
                  <td>{t.assignee_name || "—"}</td>
                  <td><span className="badge">{t.status}</span></td>
                  <td>{t.duration_hours}h</td>
                  <td>{t.completed_subtask_count}/{t.subtask_count}</td>
                  {!isViewer && (
                    <td onClick={(e) => e.stopPropagation()}>
                      <button className="btn btn-danger" onClick={() => handleDelete(t.id)}>
                        <Trash2 size={14} />
                      </button>
                    </td>
                  )}
                </tr>
              ))}
              {filteredTasks.length === 0 && (
                <tr><td colSpan={isViewer ? 8 : 9} style={{ color: "var(--slate-500)" }}>No issues found.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {selectedTask && (
        <TaskDetailModal
          task={selectedTask}
          allTasks={tasks}
          subgoals={subgoals}
          goals={goals}
          members={members}
          projects={projects}
          sprints={sprints}
          activeOrg={activeOrg}
          user={user}
          isViewer={isViewer}
          onClose={() => setSelectedTaskId(null)}
          onUpdated={fetchData}
          onDeleted={handleDelete}
        />
      )}
    </div>
  );
}
