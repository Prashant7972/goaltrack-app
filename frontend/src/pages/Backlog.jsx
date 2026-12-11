import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CheckCircle2, Play, Plus } from "lucide-react";
import api, { getErrorMessage } from "../api";
import { useAuth } from "../context/AuthContext";
import TaskDetailModal from "../components/TaskDetailModal";

export default function Backlog() {
  const { activeOrg, user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const [projects, setProjects] = useState([]);
  const [selectedProjectId, setSelectedProjectId] = useState(searchParams.get("project") || "");
  const [sprints, setSprints] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [goals, setGoals] = useState([]);
  const [members, setMembers] = useState([]);
  const [showSprintForm, setShowSprintForm] = useState(false);
  const [sprintForm, setSprintForm] = useState({ name: "", goal: "", start_date: "", end_date: "" });
  const [quickTitle, setQuickTitle] = useState("");
  const [selectedTaskId, setSelectedTaskId] = useState(null);
  const [error, setError] = useState("");
  const isViewer = activeOrg?.role === "viewer";

  const fetchAll = async (projIdOverride = selectedProjectId) => {
    if (!activeOrg) return;
    try {
      const [pRes, gRes, mRes] = await Promise.all([
        api.get(`/workspace/projects/?organization=${activeOrg.id}`),
        api.get(`/workspace/goals/?organization=${activeOrg.id}`),
        api.get(`/organizations/${activeOrg.id}/members/`),
      ]);
      setProjects(pRes.data);
      setGoals(gRes.data);
      setMembers(mRes.data);

      const effectiveProjId =
        projIdOverride && pRes.data.some((p) => String(p.id) === String(projIdOverride))
          ? projIdOverride
          : pRes.data[0]?.id
          ? String(pRes.data[0].id)
          : "";

      if (effectiveProjId !== projIdOverride) {
        setSelectedProjectId(effectiveProjId);
      }

      if (effectiveProjId) {
        const [sRes, tRes] = await Promise.all([
          api.get(`/workspace/sprints/?organization=${activeOrg.id}&project=${effectiveProjId}`),
          api.get(`/workspace/tasks/?organization=${activeOrg.id}&project=${effectiveProjId}`),
        ]);
        setSprints(sRes.data);
        setTasks(tRes.data);
      } else {
        const tRes = await api.get(`/workspace/tasks/?organization=${activeOrg.id}`);
        setSprints([]);
        setTasks(tRes.data);
      }
    } catch (err) {
      setError(getErrorMessage(err, "Failed to load backlog."));
    }
  };

  useEffect(() => {
    fetchAll(searchParams.get("project") || selectedProjectId);
  }, [activeOrg]);

  const handleProjectChange = (pid) => {
    setSelectedProjectId(pid);
    if (pid) setSearchParams({ project: pid });
    else setSearchParams({});
    fetchAll(pid);
  };

  const handleCreateSprint = async (e) => {
    e.preventDefault();
    if (!selectedProjectId) return;
    setError("");
    try {
      await api.post("/workspace/sprints/", {
        ...sprintForm,
        organization: activeOrg.id,
        project: Number(selectedProjectId),
        start_date: sprintForm.start_date || null,
        end_date: sprintForm.end_date || null,
      });
      setSprintForm({ name: "", goal: "", start_date: "", end_date: "" });
      setShowSprintForm(false);
      fetchAll();
    } catch (err) {
      setError(getErrorMessage(err, "Could not create sprint."));
    }
  };

  const handleSprintAction = async (sprintId, action) => {
    setError("");
    try {
      await api.post(`/workspace/sprints/${sprintId}/${action}/`);
      fetchAll();
    } catch (err) {
      setError(getErrorMessage(err, `Could not ${action} sprint.`));
    }
  };

  const handleMoveSprint = async (taskId, sprintValue) => {
    setError("");
    try {
      await api.patch(`/workspace/tasks/${taskId}/`, {
        sprint: sprintValue ? Number(sprintValue) : null,
      });
      fetchAll();
    } catch (err) {
      setError(getErrorMessage(err, "Could not move issue."));
    }
  };

  const handleQuickBacklogAdd = async (e) => {
    e.preventDefault();
    if (!quickTitle.trim() || !selectedProjectId) return;
    setError("");
    try {
      await api.post("/workspace/tasks/", {
        organization: activeOrg.id,
        project: Number(selectedProjectId),
        sprint: null,
        title: quickTitle.trim(),
        issue_type: "task",
        status: "todo",
        duration_hours: "1.0",
      });
      setQuickTitle("");
      fetchAll();
    } catch (err) {
      setError(getErrorMessage(err, "Could not add issue to backlog."));
    }
  };

  const handleDeleteTask = async (id) => {
    try {
      await api.delete(`/workspace/tasks/${id}/`);
      if (selectedTaskId === id) setSelectedTaskId(null);
      fetchAll();
    } catch (err) {
      setError(getErrorMessage(err, "Could not delete issue."));
    }
  };

  if (!activeOrg) return <div className="card">Please select or create an organization first.</div>;

  const activeOrPlannedSprints = sprints.filter((s) => s.status !== "completed");
  const backlogTasks = tasks.filter((t) => !t.parent && !t.sprint);
  const selectedTask = tasks.find((t) => t.id === selectedTaskId) || null;

  const renderIssueRow = (t) => (
    <tr key={t.id} style={{ cursor: "pointer" }} onClick={() => setSelectedTaskId(t.id)}>
      <td><code>{t.display_key}</code></td>
      <td><span className="badge">{t.issue_type}</span></td>
      <td><strong>{t.title}</strong></td>
      <td><span className="badge">{t.status}</span></td>
      <td>{t.story_points ?? "—"} pts · {t.duration_hours}h</td>
      <td>{t.assignee_name || "Unassigned"}</td>
      {!isViewer && (
        <td onClick={(e) => e.stopPropagation()}>
          <select
            className="form-control"
            style={{ width: "auto", padding: "0.25rem 0.5rem", fontSize: "0.82rem" }}
            value={t.sprint || ""}
            onChange={(e) => handleMoveSprint(t.id, e.target.value)}
          >
            <option value="">Backlog</option>
            {activeOrPlannedSprints.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
        </td>
      )}
    </tr>
  );

  return (
    <div>
      <div className="page-header" style={{ flexWrap: "wrap", gap: "0.75rem" }}>
        <h2>Backlog & Sprints</h2>
        <div style={{ display: "flex", gap: "0.6rem", alignItems: "center" }}>
          <select
            className="form-control"
            style={{ width: "auto" }}
            value={selectedProjectId}
            onChange={(e) => handleProjectChange(e.target.value)}
          >
            {projects.length === 0 && <option value="">No Projects</option>}
            {projects.map((p) => (
              <option key={p.id} value={p.id}>{p.key} — {p.name}</option>
            ))}
          </select>
          {!isViewer && selectedProjectId && (
            <button className="btn btn-primary" onClick={() => setShowSprintForm(!showSprintForm)}>
              <Plus size={16} /> Create Sprint
            </button>
          )}
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {!selectedProjectId && (
        <div className="card">Create a Project in the Projects tab first to plan Sprints and Backlogs.</div>
      )}

      {showSprintForm && !isViewer && selectedProjectId && (
        <div className="card">
          <h3 style={{ marginBottom: "1rem", color: "var(--blue-900)" }}>New Sprint</h3>
          <form onSubmit={handleCreateSprint} className="grid-2">
            <div className="form-group">
              <label>Sprint Name</label>
              <input className="form-control" value={sprintForm.name} onChange={(e) => setSprintForm({ ...sprintForm, name: e.target.value })} placeholder="e.g. Sprint 1" required />
            </div>
            <div className="form-group">
              <label>Sprint Goal</label>
              <input className="form-control" value={sprintForm.goal} onChange={(e) => setSprintForm({ ...sprintForm, goal: e.target.value })} />
            </div>
            <div className="form-group">
              <label>Start Date</label>
              <input type="date" className="form-control" value={sprintForm.start_date} onChange={(e) => setSprintForm({ ...sprintForm, start_date: e.target.value })} />
            </div>
            <div className="form-group">
              <label>End Date</label>
              <input type="date" className="form-control" value={sprintForm.end_date} onChange={(e) => setSprintForm({ ...sprintForm, end_date: e.target.value })} />
            </div>
            <div style={{ gridColumn: "1 / -1", display: "flex", gap: "0.5rem" }}>
              <button type="submit" className="btn btn-primary">Create Sprint</button>
              <button type="button" className="btn btn-secondary" onClick={() => setShowSprintForm(false)}>Cancel</button>
            </div>
          </form>
        </div>
      )}

      {sprints.map((s) => {
        const sprintTasks = tasks.filter((t) => !t.parent && t.sprint === s.id);
        return (
          <div key={s.id} className="card" style={{ borderLeft: s.status === "active" ? "4px solid #2563eb" : "4px solid #cbd5e1" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem", marginBottom: "0.75rem" }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.55rem" }}>
                  <strong style={{ fontSize: "1.05rem" }}>{s.name}</strong>
                  <span className="badge" style={{ background: s.status === "active" ? "#dcfce7" : s.status === "completed" ? "#e2e8f0" : "#dbeafe", color: s.status === "active" ? "#166534" : "#1e40af", textTransform: "uppercase" }}>
                    {s.status}
                  </span>
                  <span style={{ fontSize: "0.82rem", color: "#64748b" }}>
                    {sprintTasks.length} issues · {s.total_story_points} pts
                  </span>
                </div>
                {(s.goal || s.start_date) && (
                  <div style={{ fontSize: "0.82rem", color: "#64748b", marginTop: "0.2rem" }}>
                    {s.goal && <span>Goal: {s.goal} · </span>}
                    {s.start_date && <span>{s.start_date} → {s.end_date || "TBD"}</span>}
                  </div>
                )}
              </div>

              {!isViewer && s.status !== "completed" && (
                <div style={{ display: "flex", gap: "0.5rem" }}>
                  {s.status === "planned" && (
                    <button className="btn btn-primary" onClick={() => handleSprintAction(s.id, "start")}>
                      <Play size={14} /> Start Sprint
                    </button>
                  )}
                  {s.status === "active" && (
                    <button className="btn btn-secondary" onClick={() => handleSprintAction(s.id, "complete")}>
                      <CheckCircle2 size={14} /> Complete Sprint
                    </button>
                  )}
                </div>
              )}
            </div>

            <table className="table">
              <thead>
                <tr>
                  <th>Key</th>
                  <th>Type</th>
                  <th>Title</th>
                  <th>Status</th>
                  <th>Estimate</th>
                  <th>Assignee</th>
                  {!isViewer && <th>Sprint</th>}
                </tr>
              </thead>
              <tbody>
                {sprintTasks.map(renderIssueRow)}
                {sprintTasks.length === 0 && (
                  <tr><td colSpan={isViewer ? 6 : 7} style={{ color: "var(--slate-500)" }}>No issues in this sprint.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        );
      })}

      {selectedProjectId && (
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem", flexWrap: "wrap", gap: "0.5rem" }}>
            <h3 style={{ color: "var(--blue-900)" }}>Backlog ({backlogTasks.length})</h3>
            {!isViewer && (
              <form onSubmit={handleQuickBacklogAdd} style={{ display: "flex", gap: "0.4rem" }}>
                <input
                  className="form-control"
                  style={{ width: "260px", padding: "0.4rem 0.65rem" }}
                  value={quickTitle}
                  onChange={(e) => setQuickTitle(e.target.value)}
                  placeholder="Quick add issue to backlog..."
                />
                <button type="submit" className="btn btn-primary">
                  <Plus size={15} /> Add
                </button>
              </form>
            )}
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>Key</th>
                <th>Type</th>
                <th>Title</th>
                <th>Status</th>
                <th>Estimate</th>
                <th>Assignee</th>
                {!isViewer && <th>Move to Sprint</th>}
              </tr>
            </thead>
            <tbody>
              {backlogTasks.map(renderIssueRow)}
              {backlogTasks.length === 0 && (
                <tr><td colSpan={isViewer ? 6 : 7} style={{ color: "var(--slate-500)" }}>Backlog is empty.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {selectedTask && (
        <TaskDetailModal
          task={selectedTask}
          allTasks={tasks}
          goals={goals}
          members={members}
          projects={projects}
          sprints={sprints}
          activeOrg={activeOrg}
          user={user}
          isViewer={isViewer}
          onClose={() => setSelectedTaskId(null)}
          onUpdated={() => fetchAll()}
          onDeleted={handleDeleteTask}
        />
      )}
    </div>
  );
}
