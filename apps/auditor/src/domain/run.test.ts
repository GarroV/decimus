import { describe, expect, it } from "vitest";
import { indexCatalogue } from "./catalogue";
import { setReviewItem, setReviewLevel, startClassification, finishBlock } from "./review";
import {
  answerGood,
  blankState,
  deleteRecord,
  openEditor,
  patchEditor,
  pendingPointIds,
  saveEditor,
  addEditorPhoto,
} from "./run";
import type { Catalogue, SessionState } from "./schemas";

const point = (code: string, zone: string, over = {}) => ({
  id: `${code}__${zone}`,
  code,
  zone,
  title: `Title ${code}`,
  process: "P",
  process_code: "PC",
  levels: ["D1", "D2"],
  criteria: "c",
  criteria_hash: `h-${code}`,
  guidance: "",
  required: false,
  ...over,
});

const catalogue: Catalogue = {
  points: [point("A", "z1"), point("A", "z2"), point("B", "z1", { levels: ["D1"], required: true })],
  zones: { z1: "Zone 1", z2: "Zone 2" },
  information: [],
  requirements: 2,
  rows: 2,
  scoring: { penalty: { D1: 0.5, D2: 2 }, repeat_multiplier: 2 },
  method: "current",
  name: "Test",
};
const index = indexCatalogue(catalogue);

const runOf = (state: SessionState) => {
  if (!state.run) throw new Error("run expected");
  return state.run;
};

const started = (mode: "normal" | "true"): SessionState => ({
  ...blankState(mode),
  run: {
    id: "r",
    mode,
    screen: "walk",
    tab: "walk",
    zone: null,
    answers: {},
    records: [],
    saved: false,
    meta: { unit: "U", date: "", auditor: "" },
  },
});

const withRecord = (mode: "normal" | "true", context = ""): SessionState => {
  let state = openEditor(started(mode), index, { context });
  state = patchEditor(state, { text: " Факт ", zone: "z1" });
  state = addEditorPhoto(state, { id: "p1", data: "/x" });
  const saved = saveEditor(state, "rec1");
  if (!saved.ok) throw new Error(saved.error);
  return saved.value;
};

describe("checklist answers", () => {
  it("requires an answer for every placement in checklist mode only", () => {
    expect(pendingPointIds(index, runOf(started("true")))).toHaveLength(3);
    expect(pendingPointIds(index, runOf(started("normal")))).toHaveLength(0);
  });

  it("refuses to overwrite an issue with 'all good'", () => {
    const state = withRecord("true", "A__z1");
    const result = answerGood(state, "A__z1");
    expect(result).toEqual({ ok: false, error: "hasRecord" });
  });
});

describe("saving an observation", () => {
  it("rejects a fact without description or photo", () => {
    const empty = openEditor(started("normal"), index, {});
    expect(saveEditor(empty, "x")).toEqual({ ok: false, error: "describe" });
    const noPhoto = patchEditor(empty, { text: "t" });
    expect(saveEditor(noPhoto, "x")).toEqual({ ok: false, error: "photo" });
  });

  it("links the checklist answer to the new record and trims the text", () => {
    const state = withRecord("true", "A__z1");
    expect(state.run?.records[0]?.text).toBe("Факт");
    expect(state.run?.answers["A__z1"]).toEqual({ type: "issue", recordId: "rec1" });
  });

  it("keeps the review when an edit changes nothing but drops it when the fact changes", () => {
    let state = withRecord("normal");
    state = startClassification(state, index);
    state = setReviewItem(state, index, "rec1", "B__z1");
    const confirmed = {
      ...state,
      run: {
        ...runOf(state),
        records: runOf(state).records.map((r) =>
          r.analysis ? { ...r, analysis: { ...r.analysis, confirmed: true } } : r,
        ),
      },
    };
    const same = saveEditor(openEditor(confirmed, index, { recordId: "rec1" }), "n");
    expect(same.ok && same.value.run?.records[0]?.analysis?.confirmed).toBe(true);
    const edited = patchEditor(openEditor(confirmed, index, { recordId: "rec1" }), { text: "Другой факт" });
    const changed = saveEditor(edited, "n");
    expect(changed.ok && changed.value.run?.records[0]?.analysis).toBeNull();
    expect(changed.ok && changed.value.run?.records[0]?.revision).toBe(2);
  });

  it("reopens the point when its only record is deleted", () => {
    const state = deleteRecord(withRecord("true", "A__z1"), "rec1");
    expect(state.run?.answers["A__z1"]).toBeUndefined();
  });
});

describe("review", () => {
  it("auto-picks the only class and resets confirmation on item change", () => {
    let state = startClassification(withRecord("normal"), index);
    state = setReviewItem(state, index, "rec1", "B__z1");
    expect(state.run?.records[0]?.analysis).toMatchObject({ item: "B__z1", level: "D1", confirmed: false });
  });

  it("applies one class to all placements of an item under the process methodology", () => {
    let state = withRecord("normal", "A__z1");
    const second = saveEditor(
      addEditorPhoto(patchEditor(openEditor(state, index, { context: "A__z2" }), { text: "t2" }), {
        id: "p2",
        data: "/y",
      }),
      "rec2",
    );
    if (!second.ok) throw new Error(second.error);
    state = startClassification(second.value, index);
    state = setReviewItem(state, index, "rec1", "A__z1");
    state = setReviewItem(state, index, "rec2", "A__z2");
    const processes = setReviewLevel(state, index, "processes", "rec1", "D2");
    expect(processes.run?.records.map((r) => r.analysis?.level)).toEqual(["D2", "D2"]);
    const current = setReviewLevel(state, index, "current", "rec1", "D2");
    expect(current.run?.records.map((r) => r.analysis?.level)).toEqual(["D2", ""]);
  });

  it("blocks finishing until every observation is confirmed", () => {
    const state = startClassification(withRecord("normal"), index);
    expect(finishBlock(state, index, false)).toBe("unconfirmed");
    expect(finishBlock(withRecord("true", "A__z1"), index, false)).toBe("unanswered");
  });
});
