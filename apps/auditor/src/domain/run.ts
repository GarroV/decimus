// Чистые переходы состояния проверки. Каждая функция возвращает новое состояние,
// входное не изменяется; побочных эффектов (сеть, хранилище, DOM) здесь нет.
import type { CatalogueIndex } from "./catalogue";
import { checklistAnswer } from "./focus";
import type {
  Answer,
  EditorDraft,
  Focus,
  Mode,
  ObservationRecord,
  Photo,
  Run,
  SessionState,
} from "./schemas";

export type Result<T, E extends string> = { ok: true; value: T } | { ok: false; error: E };

export const MAX_PHOTOS = 6;
export const MAX_PHOTO_BYTES = 25 * 1024 * 1024;

export const blankState = (preferred: Mode = "normal"): SessionState => ({
  version: 1,
  preferred,
  run: null,
  draft: null,
});

export function mapRun(state: SessionState, change: (run: Run) => Run): SessionState {
  return state.run ? { ...state, run: change(state.run) } : state;
}

// ── Выборки ────────────────────────────────────────────────────────────────

export const answerOf = (run: Run, pointId: string): Answer | null => run.answers[pointId] ?? null;

/** В режиме чек-листа ответ нужен по каждому пункту, в свободном — ни по одному. */
export function pendingPointIds(index: CatalogueIndex, run: Run, focus?: Focus | null): readonly string[] {
  if (run.mode !== "true") return [];
  return index.items.filter((p) => !checklistAnswer(run, p, focus)).map((p) => p.id);
}

export const requiredCount = (index: CatalogueIndex, run: Run): number =>
  run.mode === "true" ? index.items.length : 0;

export const hasValidAnalysis = (r: ObservationRecord): boolean =>
  !!r.analysis && r.analysis.revision === r.revision;

export const needsAnalysis = (run: Run): readonly ObservationRecord[] =>
  run.records.filter((r) => !hasValidAnalysis(r));

export const unconfirmedRecords = (run: Run): readonly ObservationRecord[] =>
  run.records.filter((r) => !hasValidAnalysis(r) || !r.analysis?.confirmed);

/** Ключевые пункты без ответа, сведённые по коду (один пункт стоит в нескольких зонах). */
export function unansweredKeyCodes(index: CatalogueIndex, run: Run): number {
  return new Set(index.important.filter((p) => !answerOf(run, p.id)).map((p) => p.code)).size;
}

// ── Навигация ──────────────────────────────────────────────────────────────

export const openTab = (state: SessionState, tab: Run["tab"]): SessionState =>
  mapRun(state, (run) => ({ ...run, tab, screen: "walk", zone: null }));

export const openZone = (state: SessionState, zone: string | null): SessionState =>
  mapRun(state, (run) => ({ ...run, zone, tab: "walk" }));

export const openScreen = (state: SessionState, screen: Run["screen"]): SessionState =>
  mapRun(state, (run) => ({ ...run, screen }));

/** «Перейти к пунктам без ответа»: в чек-листе — в зону первого, иначе — на вкладку ключевых. */
export function openMissing(state: SessionState, index: CatalogueIndex, focus?: Focus | null): SessionState {
  return mapRun(state, (run) => {
    if (run.mode !== "true") return { ...run, screen: "walk", zone: null, tab: "important" };
    const firstId = pendingPointIds(index, run, focus)[0];
    const zone = firstId ? (index.byId.get(firstId)?.zone ?? null) : null;
    return { ...run, screen: "walk", tab: "walk", zone };
  });
}

// ── Ответы по пунктам ──────────────────────────────────────────────────────

export function answerGood(state: SessionState, pointId: string): Result<SessionState, "hasRecord"> {
  const previous = state.run?.answers[pointId];
  if (previous?.type === "issue") return { ok: false, error: "hasRecord" };
  return {
    ok: true,
    value: mapRun(state, (run) => ({
      ...run,
      answers: { ...run.answers, [pointId]: { type: "good" } },
    })),
  };
}

/** После удаления или смены пункта ответ либо перепривязывается к другой записи, либо снимается. */
function reconcileAnswer(
  answers: Run["answers"],
  records: readonly ObservationRecord[],
  pointId: string,
): Run["answers"] {
  const other = records.find((r) => r.context === pointId);
  if (other) return { ...answers, [pointId]: { type: "issue", recordId: other.id } };
  if (answers[pointId]?.type === "issue") {
    return Object.fromEntries(Object.entries(answers).filter(([id]) => id !== pointId));
  }
  return answers;
}

// ── Редактор наблюдения ────────────────────────────────────────────────────

export function openEditor(
  state: SessionState,
  index: CatalogueIndex,
  options: { context?: string | undefined; recordId?: string | undefined },
): SessionState {
  const run = state.run;
  if (!run) return state;
  const existing = options.recordId ? run.records.find((r) => r.id === options.recordId) : undefined;
  const fallbackZone = index.zoneIds[0] ?? "";
  let draft: EditorDraft = existing
    ? { ...existing, analysis: existing.analysis ?? null }
    : {
        id: null,
        text: "",
        zone: index.byId.get(options.context ?? "")?.zone ?? run.zone ?? fallbackZone,
        context: options.context ?? "",
        photos: [],
        revision: 0,
      };
  if (run.mode === "true" && !draft.context) {
    const first = index.items.find((p) => p.zone === draft.zone) ?? index.items[0];
    draft = { ...draft, context: first?.id ?? "" };
  }
  return { ...state, draft };
}

export const closeEditor = (state: SessionState): SessionState => ({ ...state, draft: null });

export function patchEditor(state: SessionState, patch: Partial<EditorDraft>): SessionState {
  return state.draft ? { ...state, draft: { ...state.draft, ...patch } } : state;
}

export const addEditorPhoto = (state: SessionState, photo: Photo): SessionState =>
  state.draft ? patchEditor(state, { photos: [...state.draft.photos, photo] }) : state;

export const dropEditorPhoto = (state: SessionState, photoId: string): SessionState =>
  state.draft
    ? patchEditor(state, { photos: state.draft.photos.filter((p) => p.id !== photoId) })
    : state;

/** Выбор пункта переносит наблюдение в зону пункта. */
export function setEditorContext(
  state: SessionState,
  index: CatalogueIndex,
  context: string,
): SessionState {
  const zone = index.byId.get(context)?.zone;
  return patchEditor(state, zone ? { context, zone } : { context });
}

/** Смена зоны сбрасывает пункт другой зоны: в чек-листе — на первый пункт новой. */
export function setEditorZone(state: SessionState, index: CatalogueIndex, zone: string): SessionState {
  const draft = state.draft;
  const run = state.run;
  if (!draft || !run) return state;
  const current = index.byId.get(draft.context);
  if (!draft.context || current?.zone === zone) return patchEditor(state, { zone });
  const context = run.mode === "true" ? (index.items.find((p) => p.zone === zone)?.id ?? "") : "";
  return patchEditor(state, { zone, context });
}

export type EditorError = "describe" | "photo" | "pickItem";

export function validateEditor(run: Run, draft: EditorDraft): EditorError | null {
  if (!draft.text.trim()) return "describe";
  if (draft.photos.length === 0) return "photo";
  if (run.mode === "true" && !draft.context) return "pickItem";
  return null;
}

/**
 * Сохраняет наблюдение. Изменение факта (текст, зона, пункт, фото) повышает ревизию
 * и сбрасывает вычитку; неизменённая правка вычитку сохраняет.
 */
export function saveEditor(state: SessionState, newId: string): Result<SessionState, EditorError> {
  const { run, draft } = state;
  if (!run || !draft) return { ok: true, value: state };
  const error = validateEditor(run, draft);
  if (error) return { ok: false, error };
  const previous = run.records.find((r) => r.id === draft.id);
  const text = draft.text.trim();
  const changed =
    !previous ||
    previous.text !== text ||
    previous.zone !== draft.zone ||
    previous.context !== draft.context ||
    JSON.stringify(previous.photos) !== JSON.stringify(draft.photos);
  const record: ObservationRecord = {
    ...draft,
    id: draft.id ?? newId,
    text,
    revision: (previous?.revision ?? 0) + (changed ? 1 : 0),
    analysis: previous && !changed ? (previous.analysis ?? null) : null,
  };
  const records = previous
    ? run.records.map((r) => (r.id === record.id ? record : r))
    : [...run.records, record];
  let answers = run.answers;
  if (previous?.context && previous.context !== record.context) {
    answers = reconcileAnswer(answers, records, previous.context);
  }
  if (record.context) answers = { ...answers, [record.context]: { type: "issue", recordId: record.id } };
  return { ok: true, value: { ...state, draft: null, run: { ...run, records, answers } } };
}

export function deleteRecord(state: SessionState, recordId: string): SessionState {
  return mapRun(state, (run) => {
    const records = run.records.filter((r) => r.id !== recordId);
    const linked = Object.entries(run.answers)
      .filter(([, a]) => a.type === "issue" && a.recordId === recordId)
      .map(([id]) => id);
    const answers = linked.reduce((acc, id) => reconcileAnswer(acc, records, id), run.answers);
    return { ...run, records, answers };
  });
}

export const setInformation = (state: SessionState, code: string, value: string): SessionState =>
  mapRun(state, (run) => ({ ...run, information: { ...run.information, [code]: value } }));

export { reconcileAnswer };
