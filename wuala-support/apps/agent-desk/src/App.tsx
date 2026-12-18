import { useState } from "react";
import { getTokens, login } from "./api";
import { ContextPanel } from "./components/ContextPanel";
import { ConversationView } from "./components/ConversationView";
import { Sidebar } from "./components/Sidebar";
import { StatsBar } from "./components/StatsBar";
import { DeskContext, useDeskController } from "./useDesk";

export default function App() {
  const [authed, setAuthed] = useState(() => !!getTokens());
  return authed ? <Desk /> : <Login onLogin={() => setAuthed(true)} />;
}

function Desk() {
  const desk = useDeskController();
  return (
    <DeskContext.Provider value={desk}>
      <div className="desk">
        <StatsBar />
        <div className="desk-body">
          <Sidebar />
          <ConversationView />
          <ContextPanel />
        </div>
      </div>
    </DeskContext.Provider>
  );
}

function Login({ onLogin }: { onLogin: () => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <div className="login">
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            await login(username, password);
            onLogin();
          } catch (err) {
            setError((err as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="brand">
          <span>
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <path d="M2 10 Q5 4 8 8 Q11 12 14 6" stroke="#fff" strokeWidth="2" strokeLinecap="round" fill="none"/>
              <circle cx="14" cy="6" r="2" fill="#22d3ee"/>
            </svg>
          </span>
          ihungo channel
        </div>
        <h1>Panel de agentes</h1>
        <label>
          Usuario
          <input value={username} onChange={(e) => setUsername(e.target.value)} autoFocus required />
        </label>
        <label>
          Contraseña
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        {error && <div className="error">{error}</div>}
        <button className="btn primary" disabled={busy}>
          {busy ? "Ingresando…" : "Ingresar"}
        </button>
      </form>
    </div>
  );
}
