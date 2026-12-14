// Вычитка: человек выбирает пункт и класс и подтверждает каждое наблюдение.
// Модель ничего не подтверждает за аудитора.
import type { CatalogueIndex } from "./catalogue";
import { hasValidAnalysis, mapRun, pendingPointIds, unconfirmedRecords } from "./run";
import type { Analysis, Method, ObservationRecord, SessionState } from "./schemas";

const changeRecord = (
  state: SessionState,
  recordId: string,
  change: (record: ObservationRecord, analysis: Analysis) => ObservationRecord,
): SessionState =>
  mapRun(state, (run) => ({
    ...run,
    records: run.records.map((r) => (r.id === recordId && r.analysis ? change(r, r.analysis) : r)),
  }));

/** «Перейти к классификации»: заводит пустую вычитку для наблюдений без актуальной. */
export function startClassification(state: SessionState, index: CatalogueIndex): SessionState {
  return mapRun(state, (run) => ({
    ...run,
    records: run.records.map((r) => {
      if (hasValidAnalysis(r)) return r;
      const point = index.byId.get(r.context);
      const analysis: Analysis = {
        item: point?.id ?? "",
        zone: r.zone,
        level: point?.levels.length === 1 ? (point.levels[0] ?? "") : "",
        revision: r.revision,
        confirmed: false,
        criteria_hash: point?.criteria_hash ?? "",
      };
      return { ...r, analysis };
    }),
  }));
}

export function setReviewItem(
  state: SessionState,
  index: CatalogueIndex,
  recordId: string,
  itemId: string,
): SessionState {
  const point = index.byId.get(itemId);
  const changed = changeRecord(state, recordId, (r, a) => ({
    ...r,
    analysis: {
      ...a,
      item: itemId,
      zone: point?.zone ?? r.zone,
      level: point?.levels.length === 1 ? (point.levels[0] ?? "") : "",
      criteria_hash: point?.criteria_hash ?? "",
      confirmed: false,
    },
  }));
  if (!point || changed.run?.mode !== "true") return changed;
  // В чек-листе ответ следует за пунктом: прежний ответ снимается, новый привязывается.
  return mapRun(changed, (run) => {
    const record = run.records.find((r) => r.id === recordId);
    if (!record) return run;
    const previous = run.answers[record.context];
    const released =
      previous?.type === "issue" && previous.recordId === recordId && record.context !== point.id
        ? Object.fromEntries(Object.entries(run.answers).filter(([id]) => id !== record.context))
        : run.answers;
    const answers = { ...released, [point.id]: { type: "issue" as const, recordId } };
    return {
      ...run,
      answers,
      records: run.records.map((r) =>
        r.id === recordId ? { ...r, context: point.id, zone: point.zone } : r,
      ),
    };
  });
}

/** В процессной методике класс один на пункт: смена применяется ко всем его наблюдениям. */
export function setReviewLevel(
  state: SessionState,
  index: CatalogueIndex,
  method: Method,
  recordId: string,
  level: string,
): SessionState {
  const record = state.run?.records.find((r) => r.id === recordId);
  const code = record?.analysis ? index.byId.get(record.analysis.item)?.code : undefined;
  return mapRun(state, (run) => ({
    ...run,
    records: run.records.map((r) => {
      if (!r.analysis) return r;
      const sameScope =
        r.id === recordId ||
        (method === "processes" && code !== undefined && index.byId.get(r.analysis.item)?.code === code);
      return sameScope ? { ...r, analysis: { ...r.analysis, level, confirmed: false } } : r;
    }),
  }));
}

export const setReviewConfirmed = (
  state: SessionState,
  recordId: string,
  confirmed: boolean,
): SessionState => changeRecord(state, recordId, (r, a) => ({ ...r, analysis: { ...a, confirmed } }));

export const setReviewRepeat = (
  state: SessionState,
  recordId: string,
  repeat: boolean,
): SessionState =>
  changeRecord(state, recordId, (r, a) => ({ ...r, analysis: { ...a, repeat, confirmed: false } }));

export type FinishBlock = "unanswered" | "unconfirmed" | "busy";

/** Почему нельзя сохранить проверку; null — можно. */
export function finishBlock(
  state: SessionState,
  index: CatalogueIndex,
  busy: boolean,
  focus?: import("./schemas").Focus | null,
): FinishBlock | null {
  const run = state.run;
  if (!run) return "unanswered";
  if (pendingPointIds(index, run, focus).length > 0) return "unanswered";
  if (busy) return "busy";
  if (unconfirmedRecords(run).length > 0) return "unconfirmed";
  return null;
}

/** Расчёт предлагается, когда всё вычитано и ответы по чек-листу полны. */
export const canCalculate = (state: SessionState, index: CatalogueIndex, focus?: import("./schemas").Focus | null): boolean =>
  !!state.run &&
  unconfirmedRecords(state.run).length === 0 &&
  pendingPointIds(index, state.run, focus).length === 0;
