export function toLocalDateTimeInput(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function toIsoDateTime(localVal) {
  if (!localVal) return null;
  const d = new Date(localVal);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

export function toLocalDateKey(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function formatSuccessRatio(val) {
  return val === null || val === undefined ? "—" : `${Number(val).toFixed(1)}%`;
}

export default function SectionMetrics({ item, compact = false }) {
  const completeness = item?.completeness_percent ?? 0;
  const ratio = item?.success_ratio;
  const good = item?.good_count ?? 0;
  const avg = item?.avg_count ?? 0;
  const low = item?.low_count ?? 0;
  const pillStyle = { fontSize: compact ? "0.66rem" : "0.7rem", padding: "0.1rem 0.38rem" };

  return (
    <div
      style={{
        display: "flex",
        gap: compact ? "0.45rem" : "0.65rem",
        flexWrap: "wrap",
        alignItems: "center",
        fontSize: compact ? "0.74rem" : "0.8rem",
        color: "#475569",
        marginTop: compact ? "0.2rem" : "0.4rem",
      }}
    >
      <span>
        Completeness: <strong>{Number(completeness).toFixed(1)}%</strong>
      </span>
      <span>
        Success Ratio: <strong>{formatSuccessRatio(ratio)}</strong>
      </span>
      <span className="badge" style={{ ...pillStyle, background: "#dcfce7", color: "#166534" }} title="Completed on or before scheduled time (100%)">
        Good {good}
      </span>
      <span className="badge" style={{ ...pillStyle, background: "#fef9c3", color: "#854d0e" }} title="Delayed up to 2 hours (50%)">
        Avg {avg}
      </span>
      <span className="badge" style={{ ...pillStyle, background: "#fee2e2", color: "#dc2626" }} title="Delayed more than 2 hours (0%)">
        Low {low}
      </span>
    </div>
  );
}
