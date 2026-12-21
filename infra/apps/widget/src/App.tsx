import { useState } from "react";
import { Chat } from "./Chat";
import { type Session, loadSession, saveSession, startSession } from "./session";

type StartFormData = { name: string; email: string; phone: string; external_id: string };

const FULL_PAGE = new URLSearchParams(location.search).get("mode") === "full";

export default function App() {
  const [open, setOpen] = useState(FULL_PAGE);
  const [session, setSession] = useState<Session | null>(loadSession);

  const panel = (
    <div className={`ws-panel ${FULL_PAGE ? "ws-full" : ""}`} role="dialog" aria-label="Chat de soporte Wuala">
      <header className="ws-header">
        <div className="ws-avatar">W</div>
        <div>
          <strong>Soporte Wuala</strong>
          <span>Respondemos en minutos</span>
        </div>
        {!FULL_PAGE && (
          <button className="ws-icon" onClick={() => setOpen(false)} aria-label="Cerrar">
            ✕
          </button>
        )}
      </header>
      {session ? (
        <Chat
          key={session.token}
          session={session}
          onNewConversation={() => {
            saveSession(null);
            setSession(null);
          }}
        />
      ) : (
        <StartForm
          onStarted={(s) => {
            saveSession(s);
            setSession(s);
          }}
        />
      )}
    </div>
  );

  if (FULL_PAGE) return <div className="ws-page">{panel}</div>;
  return (
    <>
      <DemoHost />
      {open && panel}
      <button className="ws-launcher" onClick={() => setOpen((o) => !o)} aria-label="Abrir soporte">
        {open ? "✕" : "💬"}
      </button>
    </>
  );
}

export function StartForm({
  onStarted,
  start = (form) => startSession(form),
  initial,
}: {
  onStarted: (s: Session) => void;
  start?: (form: StartFormData) => Promise<Session>;
  initial?: Partial<StartFormData>;
}) {
  const [form, setForm] = useState<StartFormData>({ name: "", email: "", phone: "", external_id: "", ...initial });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onStarted(await start(form));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const field = (key: keyof typeof form, label: string, type = "text", required = false) => (
    <label className="ws-field">
      <span>{label}</span>
      <input
        type={type}
        required={required}
        value={form[key]}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
      />
    </label>
  );

  return (
    <form className="ws-start" onSubmit={submit}>
      <h2>¡Hola! 👋</h2>
      <p>Cuéntanos quién eres para ayudarte mejor.</p>
      {field("name", "Nombre completo", "text", true)}
      {field("email", "Correo", "email")}
      {field("phone", "Celular", "tel")}
      {field("external_id", "ID de wualer (opcional)")}
      {error && <div className="ws-error">{error}</div>}
      <button className="ws-primary" disabled={busy || !form.name.trim()}>
        {busy ? "Conectando…" : "Iniciar chat"}
      </button>
    </form>
  );
}

function DemoHost() {
  return (
    <main className="demo-host">
      <h1>Sitio de ejemplo</h1>
      <p>
        Este es el widget de soporte embebido. Usa el botón de la esquina inferior derecha, o abre{" "}
        <a href="?mode=full">la versión de página completa</a>.
      </p>
      <p className="demo-hint">
        Pedidos de prueba (API simulada): <code>WU-1235</code> cancelación automática · <code>WU-1234</code> requiere
        aprobación del agente · <code>WT-5557</code> novedad técnica · <code>X-1000</code> no existe ·{" "}
        <code>ERR-1001</code> API caída.
      </p>
    </main>
  );
}
