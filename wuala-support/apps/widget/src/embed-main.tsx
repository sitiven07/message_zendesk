import React from "react";
import ReactDOM from "react-dom/client";
import { type Boot, EmbedApp } from "./EmbedApp";
import "./styles.css";

// Configuración inyectada por el backend con json_script (página /embed/frame/<key>/).
const raw = document.getElementById("ws-embed-config")?.textContent || "null";
const boot = JSON.parse(raw) as Boot | null;

if (boot) {
  ReactDOM.createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <EmbedApp boot={boot} />
    </React.StrictMode>,
  );
}
