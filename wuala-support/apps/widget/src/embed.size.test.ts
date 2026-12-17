// @vitest-environment node
import { transformSync } from "esbuild";
import { describe, expect, it } from "vitest";
import source from "../public/embed.js?raw";

// FR-08: el instalador que se carga en páginas de terceros pesa menos de 5 KB minificado.
describe("embed.js", () => {
  it("pesa menos de 5 KB minificado", () => {
    const min = transformSync(source, { minify: true }).code;
    expect(new TextEncoder().encode(min).length).toBeLessThan(5 * 1024);
  });
});
