import { useEffect, useState } from "react";
import { Trash2, X } from "lucide-react";
import api, { runApi } from "../api";
import { toIsoDateTime, toLocalDateTimeInput } from "./SectionMetrics";
import TaskActivityPanels from "./TaskActivityPanels";
import TaskSidebarFields from "./TaskSidebarFields";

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
    due_date: toLocalDateTimeInput(task.due_date),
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
        due_date: toIsoDateTime(form.due_date),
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

            <TaskActivityPanels
              issueType={form.issue_type}
              subtasks={subtasks}
              subtaskTitle={subtaskTitle}
              setSubtaskTitle={setSubtaskTitle}
              onAddSubtask={handleAddSubtask}
              onToggleSubtask={toggleSubtaskDone}
              comments={comments}
              commentText={commentText}
              setCommentText={setCommentText}
              onAddComment={handleAddComment}
              onDeleteComment={handleDeleteComment}
              activities={activities}
              user={user}
              activeOrg={activeOrg}
              isViewer={isViewer}
            />
          </div>

          <TaskSidebarFields
            form={form}
            setForm={setForm}
            task={task}
            goals={goals}
            members={members}
            projects={projects}
            sprints={sprints}
            subgoals={subgoals}
            user={user}
            isViewer={isViewer}
          />
        </form>
      </div>
    </div>
  );
}
