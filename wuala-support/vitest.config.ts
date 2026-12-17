import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "jsdom",
    include: ["packages/*/src/**/*.test.ts", "apps/*/src/**/*.test.ts"],
    restoreMocks: true,
    coverage: {
      provider: "v8",
      include: [
        "packages/support-sdk/src/**/*.ts",
        "apps/agent-desk/src/store.ts",
        "apps/agent-desk/src/api.ts",
        "apps/widget/src/theme.ts",
        "apps/widget/src/embedBridge.ts",
      ],
      exclude: ["**/*.test.ts", "**/*.d.ts", "**/types.ts", "**/index.ts"],
      reporter: ["text", "json-summary"],
      // FE-QA-01/06 (adaptado): 100 % de ramas en la lógica pura crítica.
      thresholds: {
        "packages/support-sdk/src/messages.ts": { branches: 100, lines: 100, functions: 100, statements: 100 },
        "apps/agent-desk/src/store.ts": { branches: 100, lines: 100, functions: 100, statements: 100 },
        // U2: tema y puente postMessage del widget instalable (seguridad del iframe).
        "apps/widget/src/theme.ts": { branches: 100, lines: 100, functions: 100, statements: 100 },
        "apps/widget/src/embedBridge.ts": { branches: 100, lines: 100, functions: 100, statements: 100 },
      },
    },
  },
});
