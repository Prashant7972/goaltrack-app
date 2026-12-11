export default function UserAvatar({ user, size = "34px", fontSize = "0.8rem" }) {
  const initials = (user?.full_name || user?.email || "U")
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
      <div
        style={{
          width: size,
          height: size,
          borderRadius: "50%",
          background: "#dbeafe",
          color: "#1e40af",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          fontWeight: 700,
          fontSize,
        }}
      >
        {initials}
      </div>
      <div style={{ lineHeight: 1.2 }}>
        <div style={{ fontSize: "0.84rem", fontWeight: 600, color: "#0f172a" }}>{user?.full_name}</div>
        <div style={{ fontSize: "0.74rem", color: "#64748b" }}>{user?.email}</div>
      </div>
    </div>
  );
}
