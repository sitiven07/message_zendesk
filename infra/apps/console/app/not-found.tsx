export default function NotFound() {
  return (
    <html lang="es">
      <body style={{ margin: 0, background: "#F3F7FB", fontFamily: "system-ui, sans-serif", display: "flex", alignItems: "center", justifyContent: "center", height: "100vh" }}>
        <div style={{ textAlign: "center" }}>
          <div style={{ fontSize: 48, fontWeight: 800, color: "#0E7490" }}>404</div>
          <div style={{ fontSize: 16, color: "#64748B", marginTop: 8 }}>Página no encontrada</div>
          <a href="/dashboard" style={{ display: "inline-block", marginTop: 20, padding: "10px 24px", borderRadius: 8, background: "#0E7490", color: "#fff", textDecoration: "none", fontSize: 14, fontWeight: 600 }}>
            Ir al panel
          </a>
        </div>
      </body>
    </html>
  );
}
