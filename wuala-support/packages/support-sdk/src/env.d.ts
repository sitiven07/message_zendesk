/// <reference types="vite/client" />

// Acceso estático `import.meta.env.X`: Vite lo reemplaza en build. La forma
// `(import.meta as any).env` NO se reemplaza y dejaba las variables sin efecto.
interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
  readonly VITE_WS_URL?: string;
}
