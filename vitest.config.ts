import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "jsdom",
    include: ["infra/packages/*/src/**/*.test.ts", "infra/apps/*/src/**/*.test.ts"],
    restoreMocks: true,
    coverage: {
      provider: "v8",
      include: [
        "infra/packages/support-sdk/src/**/*.ts",
        "infra/apps/agent-desk/src/store.ts",
        "infra/apps/agent-desk/src/api.ts",
        "infra/apps/widget/src/theme.ts",
        "infra/apps/widget/src/embedBridge.ts",
      ],
      exclude: ["**/*.test.ts", "**/*.d.ts", "**/types.ts", "**/index.ts"],
      reporter: ["text", "json-summary"],
      // FE-QA-01/06 (adaptado): 100 % de ramas en la lógica pura crítica.
      thresholds: {
        "infra/packages/support-sdk/src/messages.ts": { branches: 100, lines: 100, functions: 100, statements: 100 },
        "infra/apps/agent-desk/src/store.ts": { branches: 100, lines: 100, functions: 100, statements: 100 },
        // U2: tema y puente postMessage del widget instalable (seguridad del iframe).
        "infra/apps/widget/src/theme.ts": { branches: 100, lines: 100, functions: 100, statements: 100 },
        "infra/apps/widget/src/embedBridge.ts": { branches: 100, lines: 100, functions: 100, statements: 100 },
      },
    },
  },
});
