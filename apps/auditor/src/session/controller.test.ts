import { describe, expect, it } from "vitest";
import type { ServerSnapshot } from "../api/stand";
import { blankState } from "../domain/run";
import type { HistoryEntry } from "../domain/schemas";
import { createController, type StandApi } from "./controller";

const entry: HistoryEntry = { method: "current", unit: "U", run_id: "r1", finished: true };

describe("history refresh", () => {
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
