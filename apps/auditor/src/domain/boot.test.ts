import { describe, expect, it } from "vitest";
import type { ServerRun } from "../api/stand";
import { reconcileBoot } from "./boot";
import { blankState } from "./run";
import type { SessionState } from "./schemas";

const run = (id: string) => ({
  id,
  mode: "normal" as const,
  screen: "walk" as const,
  tab: "walk" as const,
  zone: null,
  answers: {},
  records: [],
  saved: false,
  meta: { unit: "U", date: "2026-12-11", auditor: "A" },
});

const serverRun = (over: Partial<ServerRun> = {}): ServerRun => ({
  runId: "r1",
  revision: 3,
  digest: "d3",
  finished: false,
  score: null,
  state: { ...blankState(), run: run("r1"), _mutation: "m-server" },
  ...over,
});

const pendingLocal = (over: Partial<SessionState> = {}): SessionState => ({
  ...blankState(),
  run: run("r1"),
  _pending: true,
  _baseRevision: 3,
  _baseDigest: "d3",
  _mutation: "m-local",
  ...over,
});

describe("reconcileBoot", () => {
  it("starts blank when the server has no inspection", () => {
    const out = reconcileBoot(null, null);
    expect(out.state.run).toBeNull();
    expect(out.server).toBeNull();
  });

  it("takes the server copy when nothing local is pending", () => {
    const out = reconcileBoot(null, serverRun());
    expect(out.state.run?.id).toBe("r1");
    expect(out.conflict).toBe(false);
  });

  it("keeps unsent local input and re-sends it when the base matches", () => {
    const out = reconcileBoot(pendingLocal(), serverRun());
    expect(out.state._mutation).toBe("m-local");
    expect(out.conflict).toBe(false);
    expect(out.flushPending).toBe(true);
  });

  it("asks the human to choose when the server moved on (409 situation)", () => {
    const out = reconcileBoot(pendingLocal({ _baseRevision: 2 }), serverRun());
    expect(out.conflict).toBe(true);
    expect(out.flushPending).toBe(false);
    expect(out.state._mutation).toBe("m-local");
  });

  it("detects a changed digest as a conflict even with the same revision", () => {
    const out = reconcileBoot(pendingLocal({ _baseDigest: "other" }), serverRun());
    expect(out.conflict).toBe(true);
  });

  it("ignores local input that already reached the server", () => {
    const out = reconcileBoot(
      pendingLocal({ _mutation: "m-server" }),
      serverRun(),
    );
    expect(out.state.run?.id).toBe("r1");
    expect(out.conflict).toBe(false);
  });

  it("never overrides a finished inspection but preserves the stray local input", () => {
    const out = reconcileBoot(pendingLocal(), serverRun({ finished: true }));
    expect(out.state._mutation).toBe("m-server");
    expect(out.recovery?._mutation).toBe("m-local");
  });

  it("does not treat input of another inspection as this one's", () => {
    const local = pendingLocal({ run: run("other") });
    const out = reconcileBoot(local, serverRun());
    expect(out.state.run?.id).toBe("r1");
    expect(out.recovery).toBeNull();
  });
});
