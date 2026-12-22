import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Columns3, List, Plus, Search, Trash2 } from "lucide-react";
import api, { WS_ORIGIN, getAccessToken, runApi } from "../api";
import { useAuth } from "../context/AuthContext";
import TaskBoardView, { DEADLINE_BADGES } from "../components/TaskBoardView";
import TaskCreateForm from "../components/TaskCreateForm";
import TaskDetailModal from "../components/TaskDetailModal";
import { toIsoDateTime } from "../components/SectionMetrics";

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
    const token = getAccessToken();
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
        due_date: toIsoDateTime(form.due_date),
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

  return (
    <div>
      <div className="page-header" style={{ flexWrap: "wrap", gap: "0.75rem" }}>
        <h2>Issues & Kanban Board</h2>
        <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
          <button className={viewMode === "board" ? "btn btn-primary" : "btn btn-secondary"} onClick={() => setViewMode("board")}>
            <Columns3 size={16} /> Board
          </button>
          <button className={viewMode === "list" ? "btn btn-primary" : "btn btn-secondary"} onClick={() => setViewMode("list")}>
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
        <TaskCreateForm
          form={form}
          setForm={setForm}
          projects={projects}
          sprints={sprints}
          goals={goals}
          subgoals={subgoals}
          members={members}
          user={user}
          activeOrg={activeOrg}
          onSubmit={handleCreate}
          onCancel={() => setShowCreate(false)}
        />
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
        <TaskBoardView
          tasks={filteredTasks}
          isViewer={isViewer}
          onDragStart={setDraggedId}
          onDropStatus={handleDropStatus}
          onSelectTask={setSelectedTaskId}
        />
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
                <th>Progress / Deadline</th>
                <th>Duration</th>
                <th>Subtasks</th>
                {!isViewer && <th>Delete</th>}
              </tr>
            </thead>
            <tbody>
              {filteredTasks.map((t) => {
                const dbadge = DEADLINE_BADGES[t.deadline_status];
                return (
                  <tr key={t.id} onClick={() => setSelectedTaskId(t.id)} style={{ cursor: "pointer" }}>
                    <td><code>{t.display_key}</code></td>
                    <td><span className="badge">{t.issue_type}</span></td>
                    <td><strong>{t.title}</strong></td>
                    <td>{t.goal_title || "—"}</td>
                    <td>{t.assignee_name || "—"}</td>
                    <td><span className="badge">{t.status}</span></td>
                    <td>
                      <div style={{ display: "flex", gap: "0.35rem", alignItems: "center" }}>
                        <span>{t.completion_percent ?? 0}%</span>
                        {dbadge && (
                          <span className="badge" style={{ background: dbadge.bg, color: dbadge.color, fontSize: "0.7rem" }}>
                            {dbadge.label}
                          </span>
                        )}
                      </div>
                    </td>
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
                );
              })}
              {filteredTasks.length === 0 && (
                <tr><td colSpan={isViewer ? 9 : 10} style={{ color: "var(--slate-500)" }}>No issues found.</td></tr>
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
