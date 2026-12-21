export function Spinner() {
  return (
    <div
      style={{
        width: 20,
        height: 20,
        border: "2px solid var(--border)",
        borderTop: "2px solid var(--accent)",
        borderRadius: "50%",
        animation: "spin 0.8s linear infinite",
        margin: "40px auto",
      }}
    />
  );
}
