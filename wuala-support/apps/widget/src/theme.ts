/**
 * Tema del widget instalable → variables CSS (BR-WG-01). El backend ya validó colores (AA),
 * radio, fuente y posición; aquí solo se traducen a las variables que usa styles.css.
 */

export interface Theme {
  primary: string;
  background: string;
  text: string;
  radius: number;
  font: string;
  font_stack?: string;
  on_primary?: string;
  position?: string;
  launcher_icon?: string;
}

export interface Texts {
  title: string;
  greeting: string;
  launcher_label: string;
}

export interface PublicConfig {
  theme: Theme;
  texts: Texts;
  avatar_url: string;
}

export const DEFAULT_THEME: Theme = {
  primary: "#0d7a43",
  background: "#ffffff",
  text: "#17212b",
  radius: 16,
  font: "system",
  font_stack: "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif",
  on_primary: "#ffffff",
};

export const DEFAULT_TEXTS: Texts = {
  title: "Soporte Wuala",
  greeting: "Respondemos en minutos",
  launcher_label: "Abrir soporte",
};

const HEX = /^#[0-9a-fA-F]{6}$/;

export function themeVars(theme: Partial<Theme> | undefined): Record<string, string> {
  const t = { ...DEFAULT_THEME, ...(theme || {}) };
  const color = (value: string, fallback: string) => (HEX.test(value) ? value : fallback);
  const radius = Number.isInteger(t.radius) && t.radius >= 0 && t.radius <= 24 ? t.radius : DEFAULT_THEME.radius;
  return {
    "--brand": color(t.primary, DEFAULT_THEME.primary),
    "--brand-dark": color(t.primary, DEFAULT_THEME.primary),
    "--ws-on-primary": color(t.on_primary || "", DEFAULT_THEME.on_primary!),
    "--ws-bg": color(t.background, DEFAULT_THEME.background),
    "--ink": color(t.text, DEFAULT_THEME.text),
    "--radius": `${radius}px`,
    "--ws-font": t.font_stack || DEFAULT_THEME.font_stack!,
  };
}

export function applyTheme(el: HTMLElement, theme: Partial<Theme> | undefined): void {
  for (const [name, value] of Object.entries(themeVars(theme))) el.style.setProperty(name, value);
}
