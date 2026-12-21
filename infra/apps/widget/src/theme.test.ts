import { describe, expect, it } from "vitest";
import { DEFAULT_THEME, applyTheme, themeVars } from "./theme";

describe("themeVars", () => {
  it("traduce el tema publicado a variables CSS", () => {
    const vars = themeVars({
      primary: "#112233",
      background: "#fafafa",
      text: "#101010",
      radius: 8,
      font: "serif",
      font_stack: "Georgia, serif",
      on_primary: "#ffffff",
    });
    expect(vars).toEqual({
      "--brand": "#112233",
      "--brand-dark": "#112233",
      "--ws-on-primary": "#ffffff",
      "--ws-bg": "#fafafa",
      "--ink": "#101010",
      "--radius": "8px",
      "--ws-font": "Georgia, serif",
    });
  });

  it("valores inválidos o ausentes vuelven al tema por defecto", () => {
    const vars = themeVars({ primary: "red", background: "url(x)", text: "#12", radius: 99 });
    expect(vars["--brand"]).toBe(DEFAULT_THEME.primary);
    expect(vars["--ws-bg"]).toBe(DEFAULT_THEME.background);
    expect(vars["--ink"]).toBe(DEFAULT_THEME.text);
    expect(vars["--radius"]).toBe("16px");
    expect(vars["--ws-on-primary"]).toBe("#ffffff");
    expect(themeVars(undefined)["--ws-font"]).toBe(DEFAULT_THEME.font_stack);
    expect(themeVars({ radius: 2.5 })["--radius"]).toBe("16px");
    expect(themeVars({ radius: -1 })["--radius"]).toBe("16px");
    expect(themeVars({ on_primary: "", font_stack: "" })["--ws-font"]).toBe(DEFAULT_THEME.font_stack);
  });

  it("applyTheme fija las variables en el elemento", () => {
    const el = document.createElement("div");
    applyTheme(el, { primary: "#000000" });
    expect(el.style.getPropertyValue("--brand")).toBe("#000000");
  });
});
