import { CheckSquare, History, MessageSquare, Plus, Send, Trash2 } from "lucide-react";

export default function TaskActivityPanels({
  issueType,
  subtasks,
  subtaskTitle,
  setSubtaskTitle,
  onAddSubtask,
  onToggleSubtask,
  comments,
  commentText,
  setCommentText,
  onAddComment,
  onDeleteComment,
  activities,
  user,
  activeOrg,
  isViewer,
}) {
  return (
    <>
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
                  onChange={() => onToggleSubtask(s)}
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

        {!isViewer && issueType !== "subtask" && (
          <div style={{ display: "flex", gap: "0.4rem" }}>
            <input
              className="form-control"
              style={{ padding: "0.4rem 0.65rem", fontSize: "0.85rem" }}
              value={subtaskTitle}
              onChange={(e) => setSubtaskTitle(e.target.value)}
              placeholder="Add a subtask..."
            />
            <button type="button" className="btn btn-secondary" onClick={onAddSubtask}>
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
                    onClick={() => onDeleteComment(c.id)}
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
            <button type="button" className="btn btn-primary" onClick={onAddComment}>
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
    </>
  );
}
