import { useEffect, useRef, useState } from "react";
import { Hash, Plus, Send, Trash2 } from "lucide-react";
import api, { WS_ORIGIN, getErrorMessage } from "../api";
import { useAuth } from "../context/AuthContext";

export default function Messages() {
  const { activeOrg, user } = useAuth();
  const [groups, setGroups] = useState([]);
  const [selectedGroup, setSelectedGroup] = useState("general");
  const [newGroupName, setNewGroupName] = useState("");
  const [messages, setMessages] = useState([]);
  const [content, setContent] = useState("");
  const [wsConnected, setWsConnected] = useState(false);
  const [error, setError] = useState("");
  const wsRef = useRef(null);
  const messagesEndRef = useRef(null);
  const isViewer = activeOrg?.role === "viewer";

  const fetchGroups = async (orgId) => {
    try {
      const res = await api.get(`/workspace/chat-groups/?organization=${orgId}`);
      setGroups(res.data);
    } catch (err) {
      setError(getErrorMessage(err, "Failed to load groups."));
    }
  };

  useEffect(() => {
    if (!activeOrg) return;
    setSelectedGroup("general");
    fetchGroups(activeOrg.id);
  }, [activeOrg?.id]);

  useEffect(() => {
    if (!activeOrg) return;
    let active = true;

    const loadMessages = async () => {
      try {
        const res = await api.get(`/workspace/messages/?organization=${activeOrg.id}&group=${selectedGroup}`);
        if (active) setMessages(res.data);
      } catch (err) {
        if (active) setError(getErrorMessage(err, "Failed to load messages."));
      }
    };
    loadMessages();

    const token = localStorage.getItem("access_token");
    if (!token) return () => { active = false; };

    const ws = new WebSocket(
      `${WS_ORIGIN}/ws/chat/${activeOrg.id}/?token=${encodeURIComponent(token)}&group=${selectedGroup}`
    );
    wsRef.current = ws;

    ws.onopen = () => setWsConnected(true);
    ws.onclose = () => setWsConnected(false);
    ws.onmessage = (event) => {
      const data = JSON.parse(event.data);
      if (data.error) {
        setError(data.error);
        return;
      }
      if (data.deleted_id) {
        setMessages((prev) => prev.filter((m) => m.id !== data.deleted_id));
        return;
      }
      setMessages((prev) => (prev.some((m) => m.id === data.id) ? prev : [...prev, data]));
    };

    return () => {
      active = false;
      ws.close();
      wsRef.current = null;
    };
  }, [activeOrg?.id, selectedGroup]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleCreateGroup = async (e) => {
    e.preventDefault();
    if (!newGroupName.trim() || !activeOrg) return;
    setError("");
    try {
      const res = await api.post("/workspace/chat-groups/", {
        organization: activeOrg.id,
        name: newGroupName.trim(),
      });
      setNewGroupName("");
      await fetchGroups(activeOrg.id);
      setSelectedGroup(String(res.data.id));
    } catch (err) {
      setError(getErrorMessage(err, "Could not create group."));
    }
  };

  const handleDeleteGroup = async (groupId) => {
    setError("");
    try {
      await api.delete(`/workspace/chat-groups/${groupId}/`);
      if (String(selectedGroup) === String(groupId)) setSelectedGroup("general");
      await fetchGroups(activeOrg.id);
    } catch (err) {
      setError(getErrorMessage(err, "Could not delete group."));
    }
  };

  const handleSend = async (e) => {
    e.preventDefault();
    if (!content.trim() || !activeOrg) return;
    setError("");
    const text = content.trim();
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ content: text }));
      setContent("");
      return;
    }
    try {
      const res = await api.post("/workspace/messages/", {
        organization: activeOrg.id,
        group: selectedGroup === "general" ? null : Number(selectedGroup),
        content: text,
      });
      setContent("");
      setMessages((prev) => (prev.some((m) => m.id === res.data.id) ? prev : [...prev, res.data]));
    } catch (err) {
      setError(getErrorMessage(err, "Failed to send message."));
    }
  };

  const handleDelete = async (id) => {
    setError("");
    try {
      await api.delete(`/workspace/messages/${id}/`);
      setMessages((prev) => prev.filter((m) => m.id !== id));
    } catch (err) {
      setError(getErrorMessage(err, "Failed to delete message."));
    }
  };

  if (!activeOrg) return <div className="card">Please select or create an organization first.</div>;

  const activeGroupObj = groups.find((g) => String(g.id) === String(selectedGroup));

  return (
    <div>
      <div className="page-header">
        <h2>Messages — {activeOrg.name}</h2>
        <span className="badge" style={{ background: wsConnected ? "#dcfce7" : "#fee2e2", color: wsConnected ? "#166534" : "#dc2626" }}>
          {wsConnected ? "• WebSocket Live" : "• Reconnecting..."}
        </span>
      </div>
      {error && <div className="alert alert-error">{error}</div>}

      <div style={{ display: "grid", gridTemplateColumns: "240px 1fr", gap: "1rem", alignItems: "stretch" }}>
        <div className="card" style={{ marginBottom: 0, display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
          <div>
            <h4 style={{ color: "var(--blue-900)", marginBottom: "0.75rem" }}>Org Groups</h4>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.35rem" }}>
              <button
                type="button"
                onClick={() => setSelectedGroup("general")}
                className={selectedGroup === "general" ? "btn btn-primary" : "btn btn-secondary"}
                style={{ justifyContent: "flex-start", padding: "0.5rem 0.7rem" }}
              >
                <Hash size={15} /> General
              </button>
              {groups.map((g) => {
                const canDeleteGroup = !isViewer && (g.created_by === user?.id || activeOrg.role === "admin");
                return (
                  <div key={g.id} style={{ display: "flex", gap: "0.25rem", alignItems: "center" }}>
                    <button
                      type="button"
                      onClick={() => setSelectedGroup(String(g.id))}
                      className={String(selectedGroup) === String(g.id) ? "btn btn-primary" : "btn btn-secondary"}
                      style={{ flex: 1, justifyContent: "flex-start", padding: "0.5rem 0.7rem" }}
                    >
                      <Hash size={15} /> {g.name}
                    </button>
                    {canDeleteGroup && (
                      <button
                        type="button"
                        className="btn btn-danger"
                        style={{ padding: "0.5rem" }}
                        onClick={() => handleDeleteGroup(g.id)}
                        title="Delete group"
                      >
                        <Trash2 size={13} />
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {!isViewer && (
            <form onSubmit={handleCreateGroup} style={{ marginTop: "1rem", paddingTop: "0.75rem", borderTop: "1px solid var(--slate-200)" }}>
              <label style={{ fontSize: "0.78rem", fontWeight: 600, color: "var(--blue-900)" }}>Create Group</label>
              <div style={{ display: "flex", gap: "0.35rem", marginTop: "0.35rem" }}>
                <input
                  className="form-control"
                  style={{ padding: "0.4rem 0.55rem", fontSize: "0.82rem" }}
                  value={newGroupName}
                  onChange={(e) => setNewGroupName(e.target.value)}
                  placeholder="Group name"
                  required
                />
                <button type="submit" className="btn btn-primary" style={{ padding: "0.4rem 0.6rem" }} title="Create Group">
                  <Plus size={15} />
                </button>
              </div>
            </form>
          )}
        </div>

        <div className="card" style={{ marginBottom: 0, display: "flex", flexDirection: "column", height: "65vh" }}>
          <div style={{ paddingBottom: "0.65rem", marginBottom: "0.75rem", borderBottom: "1px solid var(--slate-200)", fontWeight: 600, color: "var(--blue-900)" }}>
            # {activeGroupObj ? activeGroupObj.name : "General"}
          </div>

          <div style={{ flex: 1, overflowY: "auto", marginBottom: "1rem", display: "flex", flexDirection: "column", gap: "0.75rem" }}>
            {messages.map((m) => {
              const isMe = m.sender === user?.id;
              const canDelete = !isViewer && (isMe || activeOrg.role === "admin");
              return (
                <div
                  key={m.id}
                  style={{
                    alignSelf: isMe ? "flex-end" : "flex-start",
                    maxWidth: "70%",
                    background: isMe ? "var(--blue-600)" : "var(--blue-50)",
                    color: isMe ? "var(--white)" : "var(--slate-900)",
                    padding: "0.65rem 0.9rem",
                    borderRadius: "12px",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "0.75rem", fontSize: "0.75rem", opacity: 0.8, marginBottom: "0.2rem" }}>
                    <span>{m.sender_name}</span>
                    {canDelete && (
                      <button
                        type="button"
                        onClick={() => handleDelete(m.id)}
                        style={{ background: "none", border: "none", color: "inherit", cursor: "pointer", padding: 0 }}
                        title="Delete message"
                      >
                        <Trash2 size={13} />
                      </button>
                    )}
                  </div>
                  <div>{m.content}</div>
                </div>
              );
            })}
            {messages.length === 0 && (
              <div style={{ color: "var(--slate-500)", textAlign: "center", marginTop: "2rem" }}>
                No messages in #{activeGroupObj ? activeGroupObj.name : "General"} yet.
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {!isViewer && (
            <form onSubmit={handleSend} style={{ display: "flex", gap: "0.5rem" }}>
              <input
                className="form-control"
                value={content}
                onChange={(e) => setContent(e.target.value)}
                placeholder={`Message #${activeGroupObj ? activeGroupObj.name : "General"}...`}
              />
              <button type="submit" className="btn btn-primary">
                <Send size={16} /> Send
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
