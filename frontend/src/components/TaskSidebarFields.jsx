import { DEADLINE_BADGES } from "./TaskBoardView";

export default function TaskSidebarFields({
  form,
  setForm,
  task,
  goals,
  members,
  projects,
  sprints,
  subgoals,
  user,
  isViewer,
}) {
  const goalObj = goals.find((g) => g.id === task.goal_id);
  const canReassign = !isViewer && goalObj?.owner === user?.id;
  return (
    <div style={{ background: "#f8fafc", padding: "1rem", borderRadius: "10px", border: "1px solid #e2e8f0", height: "fit-content" }}>
      <div className="form-group">
        <label>Status</label>
        <select className="form-control" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })} disabled={isViewer}>
          <option value="todo">To Do</option>
          <option value="in_progress">In Progress</option>
          <option value="in_review">In Review</option>
          <option value="done">Done</option>
        </select>
      </div>
      <div className="form-group">
        <label>Issue Type</label>
        <select className="form-control" value={form.issue_type} onChange={(e) => setForm({ ...form, issue_type: e.target.value })} disabled={isViewer}>
          <option value="story">Story</option>
          <option value="task">Task</option>
          <option value="bug">Bug</option>
          <option value="subtask">Subtask</option>
        </select>
      </div>
      <div className="form-group">
        <label>Priority</label>
        <select className="form-control" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })} disabled={isViewer}>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
        </select>
      </div>
      <div className="form-group">
        <label>Assignee {canReassign ? "" : "(Goal Owner Only)"}</label>
        <select className="form-control" value={form.assignee} onChange={(e) => setForm({ ...form, assignee: e.target.value })} disabled={!canReassign}>
          {(goalObj?.members || members).map((m) => (
            <option key={m.user} value={m.user}>{m.user_name}</option>
          ))}
        </select>
      </div>
      <div className="form-group">
        <label>Project</label>
        <select
          className="form-control"
          value={form.project}
          onChange={(e) => setForm({ ...form, project: e.target.value, sprint: "" })}
          disabled={isViewer}
        >
          {projects.map((p) => (
            <option key={p.id} value={p.id}>{p.key} — {p.name}</option>
          ))}
        </select>
      </div>
      <div className="form-group">
        <label>Sprint</label>
        <select
          className="form-control"
          value={form.sprint}
          onChange={(e) => setForm({ ...form, sprint: e.target.value })}
          disabled={isViewer}
        >
          <option value="">Backlog</option>
          {sprints
            .filter((s) => !form.project || String(s.project) === String(form.project))
            .map((s) => (
              <option key={s.id} value={s.id}>{s.name} ({s.status})</option>
            ))}
        </select>
      </div>
      <div className="form-group">
        <label>Sub-Goal (under Goal)</label>
        <select className="form-control" value={form.subgoal} onChange={(e) => setForm({ ...form, subgoal: e.target.value })} disabled={isViewer}>
          {subgoals.map((sg) => (
            <option key={sg.id} value={sg.id}>{sg.goal_title} → {sg.title}</option>
          ))}
        </select>
      </div>
      <div className="grid-2" style={{ gap: "0.5rem" }}>
        <div className="form-group">
          <label>Duration (h)</label>
          <input type="number" step="0.5" min="0.5" className="form-control" value={form.duration_hours} onChange={(e) => setForm({ ...form, duration_hours: e.target.value })} disabled={isViewer} />
        </div>
        <div className="form-group">
          <label>Story Pts</label>
          <input type="number" min="0" className="form-control" value={form.story_points} onChange={(e) => setForm({ ...form, story_points: e.target.value })} disabled={isViewer} />
        </div>
      </div>
      <div className="form-group">
        <label>Labels (comma-separated)</label>
        <input
          className="form-control"
          value={form.labels}
          onChange={(e) => setForm({ ...form, labels: e.target.value })}
          placeholder="frontend, urgent"
          disabled={isViewer}
        />
      </div>
      <div className="form-group">
        <label>Scheduled Due Date & Time</label>
        <input type="datetime-local" className="form-control" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} disabled={isViewer} />
      </div>
      <div style={{ fontSize: "0.78rem", color: "#64748b", borderTop: "1px solid #e2e8f0", paddingTop: "0.65rem", display: "flex", flexDirection: "column", gap: "0.25rem" }}>
        <div>Owner: <strong>{task.created_by_name}</strong></div>
        <div>Logged: <strong>{(task.logged_hours ?? 0).toFixed(1)}h</strong></div>
        <div>
          Completeness: <strong>{task.completion_percent ?? 0}%</strong>{" "}
          {task.deadline_status && DEADLINE_BADGES[task.deadline_status] && (
            <span
              className="badge"
              style={{
                background: DEADLINE_BADGES[task.deadline_status].bg,
                color: DEADLINE_BADGES[task.deadline_status].color,
                fontSize: "0.68rem",
                marginLeft: "0.25rem",
              }}
            >
              {DEADLINE_BADGES[task.deadline_status].label}
            </span>
          )}
        </div>
        {task.completed_at && (
          <div>Completed: <strong>{new Date(task.completed_at).toLocaleString()}</strong></div>
        )}
      </div>
    </div>
  );
}
