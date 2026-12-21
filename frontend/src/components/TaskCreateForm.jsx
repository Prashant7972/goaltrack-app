import { Link } from "react-router-dom";
import { COLUMNS } from "./TaskBoardView";

export default function TaskCreateForm({
  form,
  setForm,
  projects,
  sprints,
  goals,
  subgoals,
  members,
  user,
  activeOrg,
  onSubmit,
  onCancel,
}) {
  const availableSubgoals = subgoals.filter((sg) => {
    if (!form.project) return true;
    const g = goals.find((x) => x.id === sg.goal);
    return g && String(g.project) === String(form.project);
  });
  const selectedSubgoalObj = subgoals.find((sg) => String(sg.id) === String(form.subgoal));
  const selectedGoalObj = goals.find((g) => g.id === selectedSubgoalObj?.goal);
  const canAssignOthers = !selectedGoalObj || selectedGoalObj.owner === user?.id || activeOrg.role === "admin";
  const goalMembersList = selectedGoalObj?.members || [];

  return (
    <div className="card">
      <h3 style={{ marginBottom: "1rem", color: "var(--blue-900)" }}>Create Issue</h3>
      <form onSubmit={onSubmit} className="grid-2">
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
          <select
            className="form-control"
            value={form.project}
            onChange={(e) => setForm({ ...form, project: e.target.value, sprint: "", subgoal: "" })}
          >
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
            <option value="">
              {availableSubgoals.length === 0 ? "No sub-goals yet..." : "Select Sub-Goal..."}
            </option>
            {availableSubgoals.map((sg) => (
              <option key={sg.id} value={sg.id}>{sg.goal_title} → {sg.title}</option>
            ))}
          </select>
          {availableSubgoals.length === 0 && (
            <small style={{ color: "#b45309", display: "block", marginTop: "0.25rem" }}>
              Every issue needs a Goal and Sub-Goal first.{" "}
              <Link to="/goals" style={{ color: "#1d4ed8", textDecoration: "underline" }}>
                Create one in Goals (Epics)
              </Link>.
            </small>
          )}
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
          <button type="button" className="btn btn-secondary" onClick={onCancel}>Cancel</button>
        </div>
      </form>
    </div>
  );
}
