import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { lastMessageId, mergeMessages } from "./messages";
import type { Message } from "./types";

fc.configureGlobal({ seed: 20261216, numRuns: 200 });

const arbMessage: fc.Arbitrary<Message> = fc.record({
  id: fc.integer({ min: 1, max: 50 }),
  conversation_id: fc.constant(1),
  sender_type: fc.constantFrom("customer", "bot", "agent", "system"),
  agent_name: fc.constant(null),
  body: fc.string({ maxLength: 5 }),
  payload: fc.constant({}),
  visibility: fc.constant("public" as const),
  client_msg_id: fc.option(fc.constantFrom("a", "b", "c"), { nil: null }),
  created_at: fc.constant("2026-01-01T00:00:00Z"),
});
const arbList = fc.array(arbMessage, { maxLength: 12 });
const confirmed = (l: Message[]) => l.filter((m) => !m.pending && !m.failed);

describe("mergeMessages (propiedades)", () => {
  it("los confirmados quedan ordenados por id y sin duplicados", () => {
    fc.assert(
      fc.property(arbList, arbList, (a, b) => {
        const state = mergeMessages([], a); // estado válido de partida
        const ids = confirmed(mergeMessages(state, b)).map((m) => m.id);
        expect(ids).toEqual([...new Set(ids)].sort((x, y) => x - y));
      }),
    );
  });

  it("es idempotente: fusionar dos veces lo mismo no cambia el resultado", () => {
    fc.assert(
      fc.property(arbList, arbList, (a, b) => {
        const once = mergeMessages(a, b);
        expect(mergeMessages(once, b)).toEqual(once);
      }),
    );
  });

  it("no pierde ningún id confirmado de ninguna de las dos listas", () => {
    fc.assert(
      fc.property(arbList, arbList, (a, b) => {
        const out = new Set(mergeMessages(a, b).map((m) => m.id));
        for (const m of [...a, ...b]) expect(out.has(m.id)).toBe(true);
      }),
    );
  });

  it("lastMessageId es el máximo id confirmado", () => {
    fc.assert(
      fc.property(arbList, (a) => {
        expect(lastMessageId(a)).toBe(Math.max(0, ...a.map((m) => m.id)));
      }),
    );
  });
});
