import { describe, expect, it } from "vitest";
import type { ServerSnapshot } from "../api/stand";
import { blankState } from "../domain/run";
import type { HistoryEntry } from "../domain/schemas";
import { sessionStateSchema } from "../domain/schemas";
import { createController, type StandApi } from "./controller";

const entry: HistoryEntry = { method: "current", unit: "U", run_id: "r1", finished: true };

describe("history refresh", () => {
  it("clears the pending save indicator after adopting the acknowledged whole-walk state", async () => {
    const state = sessionStateSchema.parse({ ...blankState(), run: {
      id: "r1", mode: "normal", meta: { unit: "U" }, records: [], saved: false,
    } });
    const active = { runId: "r1", revision: 1, digest: "d", state, finished: false, score: null };
    const controller = createController({
      method: "current",
      api: { state: () => Promise.resolve({ active, history: [] }) } as unknown as StandApi,
      storage: { getItem: () => null, setItem: () => undefined },
      boot: { active, history: [] },
      newId: () => "mutation",
    });
    controller.update(s => ({ ...s }));
    expect(controller.getSnapshot().saving).toBe(true);
    await controller.resolveConflict("server");
    expect(controller.getSnapshot().saving).toBe(false);
    expect(controller.getSnapshot().state).toEqual(state);
    controller.dispose();
  });

  it("keeps the newest history when an older request answers last", async () => {
    // Arrange: первый запрос (до старта) отвечает позже второго (после старта)
    const replies: Array<(value: ServerSnapshot) => void> = [];
    const api = {
      state: () => new Promise<ServerSnapshot>((resolve) => replies.push(resolve)),
      start: () =>
        Promise.resolve({ runId: "r2", revision: 1, digest: "d", state: blankState() }),
    } as unknown as StandApi;
    const store = new Map<string, string>();
    const controller = createController({
      method: "current",
      api,
      storage: { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => void store.set(k, v) },
      boot: { active: null, history: [] },
      newId: () => "id",
    });

    // Act
    controller.newInspection();
    await controller.start({ unit: "U", date: "2026-12-13", auditor: "A", mode: "normal" });
    replies[1]?.({ active: null, history: [entry] });
    await Promise.resolve();
    replies[0]?.({ active: null, history: [] });
    await Promise.resolve();

    // Assert
    expect(controller.getSnapshot().history).toEqual([entry]);
  });
});
