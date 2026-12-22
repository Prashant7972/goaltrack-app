import { CheckSquare, MessageSquare } from "lucide-react";

export const COLUMNS = [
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

export const DEADLINE_BADGES = {
  completed_on_time: { label: "On Time · Good", bg: "#dcfce7", color: "#166534" },
  completed_avg: { label: "≤2h Late · Avg", bg: "#fef9c3", color: "#854d0e" },
  completed_late: { label: ">2h Late · Low", bg: "#fee2e2", color: "#dc2626" },
  completed: { label: "Completed", bg: "#dcfce7", color: "#166534" },
  overdue_grace: { label: "≤2h Overdue · Avg", bg: "#fef9c3", color: "#854d0e" },
  overdue: { label: ">2h Overdue · Low", bg: "#fee2e2", color: "#dc2626" },
  in_progress: { label: "In Time", bg: "#eff6ff", color: "#1d4ed8" },
};

export default function TaskBoardView({ tasks, isViewer, onDragStart, onDropStatus, onSelectTask }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(230px, 1fr))", gap: "1rem", overflowX: "auto" }}>
      {COLUMNS.map((col) => {
        const colTasks = tasks.filter((t) => t.status === col.key);
        return (
          <div
            key={col.key}
            onDragOver={(e) => e.preventDefault()}
            onDrop={() => onDropStatus(col.key)}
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
                    onDragStart={() => onDragStart(t.id)}
                    onClick={() => onSelectTask(t.id)}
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
                      <div style={{ display: "flex", gap: "0.45rem", alignItems: "center", flexWrap: "wrap" }}>
                        <span>{t.completion_percent ?? 0}%</span>
                        {t.deadline_status && DEADLINE_BADGES[t.deadline_status] && (
                          <span
                            className="badge"
                            style={{
                              background: DEADLINE_BADGES[t.deadline_status].bg,
                              color: DEADLINE_BADGES[t.deadline_status].color,
                              fontSize: "0.66rem",
                              padding: "0.1rem 0.35rem",
                            }}
                          >
                            {DEADLINE_BADGES[t.deadline_status].label}
                          </span>
                        )}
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
  );
}
