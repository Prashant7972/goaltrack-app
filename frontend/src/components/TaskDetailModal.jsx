import { useEffect, useState } from "react";
import { CheckSquare, History, MessageSquare, Plus, Send, Trash2, X } from "lucide-react";
import api, { runApi } from "../api";

export default function TaskDetailModal({
  task,
  allTasks,
  subgoals = [],
  goals = [],
  members = [],
  projects = [],
  sprints = [],
  activeOrg,
  user,
  isViewer,
  onClose,
  onUpdated,
  onDeleted,
}) {
  const [form, setForm] = useState({
    title: task.title,
    description: task.description || "",
    issue_type: task.issue_type || "task",
    status: task.status,
    priority: task.priority,
    project: task.project || "",
    sprint: task.sprint || "",
    subgoal: task.subgoal || "",
    assignee: task.assignee || "",
    duration_hours: task.duration_hours || "1.0",
    story_points: task.story_points ?? "",
    labels: task.labels || "",
    due_date: task.due_date || "",
  });
  const [comments, setComments] = useState([]);
  const [activities, setActivities] = useState([]);
  const [commentText, setCommentText] = useState("");
  const [subtaskTitle, setSubtaskTitle] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const subtasks = allTasks.filter((t) => t.parent === task.id);

  const loadDetails = () =>
    runApi(setError, "Failed to load issue details.", async () => {
      const [cRes, aRes] = await Promise.all([
        api.get(`/workspace/task-comments/?task=${task.id}`),
        api.get(`/workspace/task-activities/?task=${task.id}`),
      ]);
      setComments(cRes.data);
      setActivities(aRes.data);
    });

  useEffect(() => {
    loadDetails();
  }, [task.id]);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    await runApi(setError, "Failed to update issue.", async () => {
      await api.patch(`/workspace/tasks/${task.id}/`, {
        ...form,
        project: Number(form.project),
        sprint: form.sprint || null,
        subgoal: Number(form.subgoal),
        assignee: Number(form.assignee),
        story_points: form.story_points === "" ? null : Number(form.story_points),
        due_date: form.due_date || null,
      });
      await onUpdated();
      await loadDetails();
    });
    setSaving(false);
  };

  const handleAddSubtask = (e) => {
    e.preventDefault();
    if (!subtaskTitle.trim()) return;
    runApi(setError, "Failed to add subtask.", async () => {
      await api.post("/workspace/tasks/", {
        organization: activeOrg.id,
        project: task.project,
        sprint: task.sprint || null,
        subgoal: task.subgoal,
        parent: task.id,
        assignee: task.assignee,
        title: subtaskTitle.trim(),
        issue_type: "subtask",
        status: "todo",
        priority: task.priority,
        duration_hours: "1.0",
      });
      setSubtaskTitle("");
      await onUpdated();
      await loadDetails();
    });
  };

  const toggleSubtaskDone = (sub) => {
    if (isViewer) return;
    runApi(setError, "Failed to update subtask.", async () => {
      await api.patch(`/workspace/tasks/${sub.id}/`, {
        status: sub.status === "done" ? "todo" : "done",
      });
      await onUpdated();
      await loadDetails();
    });
  };

  const handleAddComment = (e) => {
    e.preventDefault();
    if (!commentText.trim()) return;
    runApi(setError, "Failed to add comment.", async () => {
      await api.post("/workspace/task-comments/", {
        task: task.id,
        content: commentText.trim(),
      });
      setCommentText("");
      loadDetails();
      onUpdated();
    });
  };

  const handleDeleteComment = (commentId) =>
    runApi(setError, "Failed to delete comment.", async () => {
      await api.delete(`/workspace/task-comments/${commentId}/`);
      loadDetails();
      onUpdated();
    });

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(15, 23, 42, 0.45)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 1000,
        padding: "1.25rem",
      }}
      onClick={onClose}
    >
      <div
        className="card"
        style={{
          width: "100%",
          maxWidth: "920px",
          maxHeight: "90vh",
          overflowY: "auto",
          marginBottom: 0,
          padding: "1.5rem",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem", borderBottom: "1px solid var(--slate-200)", paddingBottom: "0.75rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <span className="badge" style={{ textTransform: "uppercase" }}>{form.issue_type}</span>
            <span style={{ color: "#64748b", fontSize: "0.85rem", fontWeight: 600 }}>{task.display_key || `ISSUE-${task.id}`}</span>
            {task.parent_title && (
              <span className="badge" style={{ background: "#f1f5f9", color: "#475569" }}>
                Parent: {task.parent_title}
              </span>
            )}
          </div>
          <div style={{ display: "flex", gap: "0.5rem" }}>
            {!isViewer && (
              <button
                type="button"
                className="btn btn-danger"
                onClick={() => onDeleted(task.id)}
                title="Delete Issue"
              >
                <Trash2 size={15} /> Delete
              </button>
            )}
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              <X size={16} />
            </button>
          </div>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSave} style={{ display: "grid", gridTemplateColumns: "1.5fr 1fr", gap: "1.5rem" }}>
          <div>
            <div className="form-group">
              <label>Title</label>
              <input
                className="form-control"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                disabled={isViewer}
                required
              />
            </div>

            <div className="form-group">
              <label>Description</label>
              <textarea
                rows={4}
                className="form-control"
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                placeholder="Add acceptance criteria or details..."
                disabled={isViewer}
              />
            </div>

            {!isViewer && (
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving ? "Saving..." : "Save Changes"}
              </button>
            )}

            <div style={{ marginTop: "1.5rem", paddingTop: "1rem", borderTop: "1px solid var(--slate-200)" }}>
              <h4 style={{ display: "flex", alignItems: "center", gap: "0.4rem", color: "var(--blue-900)", marginBottom: "0.65rem" }}>
                <CheckSquare size={16} /> Subtasks ({subtasks.filter((s) => s.status === "done").length}/{subtasks.length})
              </h4>
              <div style={{ display: "flex", flexDirection: "column", gap: "0.4rem", marginBottom: "0.65rem" }}>
                {subtasks.map((s) => (
                  <div
                    key={s.id}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      padding: "0.45rem 0.65rem",
                      background: "#f8fafc",
                      borderRadius: "6px",
                      border: "1px solid #e2e8f0",
                    }}
                  >
                    <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", cursor: isViewer ? "default" : "pointer", textDecoration: s.status === "done" ? "line-through" : "none" }}>
                      <input
                        type="checkbox"
                        checked={s.status === "done"}
                        onChange={() => toggleSubtaskDone(s)}
                        disabled={isViewer}
                      />
                      {s.title}
                    </label>
                    <span className="badge">{s.status}</span>
                  </div>
                ))}
                {subtasks.length === 0 && (
                  <div style={{ fontSize: "0.84rem", color: "#64748b" }}>No subtasks yet.</div>
                )}
              </div>

              {!isViewer && form.issue_type !== "subtask" && (
                <div style={{ display: "flex", gap: "0.4rem" }}>
                  <input
                    className="form-control"
                    style={{ padding: "0.4rem 0.65rem", fontSize: "0.85rem" }}
                    value={subtaskTitle}
                    onChange={(e) => setSubtaskTitle(e.target.value)}
                    placeholder="Add a subtask..."
                  />
                  <button type="button" className="btn btn-secondary" onClick={handleAddSubtask}>
                    <Plus size={15} /> Add
                  </button>
                </div>
              )}
            </div>

            <div style={{ marginTop: "1.5rem", paddingTop: "1rem", borderTop: "1px solid var(--slate-200)" }}>
              <h4 style={{ display: "flex", alignItems: "center", gap: "0.4rem", color: "var(--blue-900)", marginBottom: "0.65rem" }}>
                <MessageSquare size={16} /> Comments ({comments.length})
              </h4>
              <div style={{ display: "flex", flexDirection: "column", gap: "0.55rem", marginBottom: "0.75rem", maxHeight: "200px", overflowY: "auto" }}>
                {comments.map((c) => (
                  <div key={c.id} style={{ background: "#f8fafc", padding: "0.6rem 0.75rem", borderRadius: "8px", border: "1px solid #e2e8f0" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.76rem", color: "#64748b", marginBottom: "0.2rem" }}>
                      <strong>{c.author_name}</strong>
                      {!isViewer && (c.author === user?.id || activeOrg?.role === "admin") && (
                        <button
                          type="button"
                          onClick={() => handleDeleteComment(c.id)}
                          style={{ background: "none", border: "none", color: "#dc2626", cursor: "pointer" }}
                        >
                          <Trash2 size={12} />
                        </button>
                      )}
                    </div>
                    <div style={{ fontSize: "0.88rem" }}>{c.content}</div>
                  </div>
                ))}
                {comments.length === 0 && (
                  <div style={{ fontSize: "0.84rem", color: "#64748b" }}>No comments yet.</div>
                )}
              </div>

              {!isViewer && (
                <div style={{ display: "flex", gap: "0.4rem" }}>
                  <input
                    className="form-control"
                    style={{ padding: "0.45rem 0.65rem", fontSize: "0.85rem" }}
                    value={commentText}
                    onChange={(e) => setCommentText(e.target.value)}
                    placeholder="Write a comment..."
                  />
                  <button type="button" className="btn btn-primary" onClick={handleAddComment}>
                    <Send size={14} /> Post
                  </button>
                </div>
              )}
            </div>
            <div style={{ marginTop: "1.5rem", paddingTop: "1rem", borderTop: "1px solid var(--slate-200)" }}>
              <h4 style={{ display: "flex", alignItems: "center", gap: "0.4rem", color: "var(--blue-900)", marginBottom: "0.65rem" }}>
                <History size={16} /> Activity ({activities.length})
              </h4>
              <div style={{ display: "flex", flexDirection: "column", gap: "0.4rem", maxHeight: "150px", overflowY: "auto", fontSize: "0.82rem", color: "#475569" }}>
                {activities.map((a) => (
                  <div key={a.id} style={{ padding: "0.35rem 0.5rem", background: "#f8fafc", borderRadius: "6px" }}>
                    <strong>{a.actor_name}</strong> {a.description}
                  </div>
                ))}
                {activities.length === 0 && <div style={{ color: "#64748b" }}>No activity recorded yet.</div>}
              </div>
            </div>
          </div>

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
              <label>Assignee</label>
              <select className="form-control" value={form.assignee} onChange={(e) => setForm({ ...form, assignee: e.target.value })} disabled={isViewer}>
                {(goals.find((g) => g.id === task.goal_id)?.members || members).map((m) => (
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
              <label>Due Date</label>
              <input type="date" className="form-control" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} disabled={isViewer} />
            </div>
            <div style={{ fontSize: "0.78rem", color: "#64748b", borderTop: "1px solid #e2e8f0", paddingTop: "0.65rem" }}>
              <div>Owner: <strong>{task.created_by_name}</strong></div>
              <div>Logged: <strong>{(task.logged_hours ?? 0).toFixed(1)}h</strong></div>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
