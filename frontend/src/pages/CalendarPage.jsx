import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, Trash2 } from "lucide-react";
import api, { runApi } from "../api";
import { useAuth } from "../context/AuthContext";
import { toLocalDateKey } from "../components/SectionMetrics";

export default function CalendarPage() {
  const { activeOrg, user } = useAuth();
  const [events, setEvents] = useState([]);
  const [goals, setGoals] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [form, setForm] = useState({ title: "", event_date: "", start_time: "", description: "" });
  const [error, setError] = useState("");
  const [currentMonth, setCurrentMonth] = useState(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });
  const isViewer = activeOrg?.role === "viewer";

  const fetchCalendarData = () => {
    if (!activeOrg) return;
    runApi(setError, "Failed to load calendar.", async () => {
      const q = `?organization=${activeOrg.id}`;
      const [evRes, gRes, tRes] = await Promise.all([
        api.get(`/workspace/events/${q}`),
        api.get(`/workspace/goals/${q}`),
        api.get(`/workspace/tasks/${q}`),
      ]);
      setEvents(evRes.data);
      setGoals(gRes.data);
      setTasks(tRes.data);
    });
  };

  useEffect(() => {
    fetchCalendarData();
  }, [activeOrg]);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!activeOrg) return;
    runApi(setError, "Failed to add event.", async () => {
      await api.post("/workspace/events/", {
        ...form,
        organization: activeOrg.id,
        start_time: form.start_time || null,
      });
      setForm({ title: "", event_date: "", start_time: "", description: "" });
      fetchCalendarData();
    });
  };

  const handleDelete = (id) =>
    runApi(setError, "Failed to delete event.", async () => {
      await api.delete(`/workspace/events/${id}/`);
      fetchCalendarData();
    });

  if (!activeOrg) return <div className="card">Please select or create an organization first.</div>;

  const year = currentMonth.getFullYear();
  const month = currentMonth.getMonth();
  const firstWeekday = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const cells = [];
  for (let i = 0; i < firstWeekday; i++) cells.push(null);
  for (let d = 1; d <= daysInMonth; d++) cells.push(d);

  const itemsForDate = (dateStr) => {
    const list = [];
    events.filter((e) => e.event_date === dateStr).forEach((e) => list.push({ label: e.title, type: "event" }));
    goals.filter((g) => g.target_date === dateStr).forEach((g) => list.push({ label: `Goal: ${g.title}`, type: "goal" }));
    tasks.filter((t) => toLocalDateKey(t.due_date) === dateStr).forEach((t) => list.push({ label: `Task: ${t.title}`, type: "task" }));
    return list;
  };

  const monthLabel = currentMonth.toLocaleString("default", { month: "long", year: "numeric" });

  return (
    <div>
      <div className="page-header">
        <h2>Calendar</h2>
      </div>
      {error && <div className="alert alert-error">{error}</div>}

      <div className="card">
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "1rem" }}>
          <button
            className="btn btn-secondary"
            onClick={() => setCurrentMonth(new Date(year, month - 1, 1))}
          >
            <ChevronLeft size={16} />
          </button>
          <h3 style={{ color: "var(--blue-900)" }}>{monthLabel}</h3>
          <button
            className="btn btn-secondary"
            onClick={() => setCurrentMonth(new Date(year, month + 1, 1))}
          >
            <ChevronRight size={16} />
          </button>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", gap: "0.4rem" }}>
          {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((day) => (
            <div key={day} style={{ textAlign: "center", fontWeight: 600, fontSize: "0.8rem", color: "var(--blue-900)" }}>
              {day}
            </div>
          ))}
          {cells.map((day, idx) => {
            if (!day) return <div key={`empty-${idx}`} />;
            const dateStr = `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
            const dayItems = itemsForDate(dateStr);
            return (
              <div
                key={dateStr}
                style={{
                  minHeight: "76px",
                  border: "1px solid var(--blue-100)",
                  borderRadius: "8px",
                  padding: "0.35rem",
                  background: dayItems.length ? "var(--blue-50)" : "var(--white)",
                }}
              >
                <div style={{ fontSize: "0.78rem", fontWeight: 700, color: "var(--blue-900)" }}>{day}</div>
                {dayItems.slice(0, 3).map((item, i) => (
                  <div
                    key={i}
                    style={{
                      fontSize: "0.7rem",
                      marginTop: "0.2rem",
                      padding: "0.1rem 0.3rem",
                      borderRadius: "4px",
                      background: item.type === "event" ? "var(--blue-600)" : item.type === "goal" ? "var(--blue-800)" : "var(--blue-200)",
                      color: item.type === "task" ? "var(--blue-900)" : "#fff",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                    }}
                    title={item.label}
                  >
                    {item.label}
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      </div>

      {!isViewer && (
        <div className="card">
          <h3 style={{ marginBottom: "1rem", color: "var(--blue-900)" }}>Add Event</h3>
          <form onSubmit={handleSubmit} className="grid-2">
            <div className="form-group">
              <label>Event Title</label>
              <input
                className="form-control"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label>Date</label>
              <input
                type="date"
                className="form-control"
                value={form.event_date}
                onChange={(e) => setForm({ ...form, event_date: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label>Time (Optional)</label>
              <input
                type="time"
                className="form-control"
                value={form.start_time}
                onChange={(e) => setForm({ ...form, start_time: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label>Description</label>
              <input
                className="form-control"
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
              />
            </div>
            <div>
              <button type="submit" className="btn btn-primary">Add to Calendar</button>
            </div>
          </form>
        </div>
      )}

      <div className="card">
        <table className="table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Time</th>
              <th>Title</th>
              <th>Description</th>
              {!isViewer && <th>Action</th>}
            </tr>
          </thead>
          <tbody>
            {events.map((ev) => (
              <tr key={ev.id}>
                <td><strong>{ev.event_date}</strong></td>
                <td>{ev.start_time || "All day"}</td>
                <td>{ev.title}</td>
                <td>{ev.description || "—"}</td>
                {!isViewer && (
                  <td>
                    {(ev.created_by === user?.id || activeOrg.role === "admin") && (
                      <button className="btn btn-danger" onClick={() => handleDelete(ev.id)}>
                        <Trash2 size={15} />
                      </button>
                    )}
                  </td>
                )}
              </tr>
            ))}
            {events.length === 0 && (
              <tr><td colSpan={isViewer ? 4 : 5} style={{ color: "var(--slate-500)" }}>No events scheduled.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
