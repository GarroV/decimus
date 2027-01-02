import { inMiniApp, miniPrefix, requestHeaders, requestPath } from "../shared/miniHost";
// Единственный модуль, который ходит в API стенда `/api/<method>/…`.
// Каждый ответ проверяется схемой Zod; всё, что не прошло, — ApiError.
import type { z } from "zod";
import {
  catalogueSchema, optionsSchema, reportLanguagesSchema, zUnknownState,
  focusSchema, type Focus, type FocusAnswer,
  draftAckSchema,
  errorBodySchema,
  photoUploadSchema,
  scoreResponseSchema,
  startResponseSchema,
  stateResponseSchema,
  type Catalogue,
  type HistoryEntry,
  type Method,
  type Mode,
  type Photo,
  type Score,
  type SessionState,
} from "../domain/schemas";

export class ApiError extends Error {
  readonly status: number;
  readonly need?: string;
  constructor(message: string, status: number, need?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.need = need;
  }
}

/** Идентичность черновика: по ней сервер отличает свою вкладку от чужой (409). */
export type Identity = { run_id: string; revision: number; digest: string };
export type VisitNoteInput = {text: string; number?: number | null; expected?: string | null};

export type ServerRun = {
  runId: string;
  revision: number;
  digest: string;
  finished: boolean;
  score: Score | null;
  state: SessionState;
};
export type ServerSnapshot = { active: ServerRun | null; history: readonly HistoryEntry[] };

export type StartInput = { unit: string; date: string; auditor: string; mode: Mode;
  checklist?: string; kind?: string; speech_lang?: string; report_lang?: string; auto_accept?: boolean; replace?: boolean; add_unit?: boolean };
export type StartedRun = { runId: string; revision: number; digest: string; state: SessionState };
export type CalculatedRun = { score: Score; revision: number; digest: string; finished: boolean };

const ROOT = "/api/";
const base = (method: Method): string => ROOT + method;

async function send<S extends z.ZodType>(
  url: string,
  schema: S,
  init: RequestInit = {},
  fallbackError = "Unable to save the change.",
): Promise<z.output<S>> {
  const headers = requestHeaders(init.headers);
  headers.set("X-Stand-Request", "1");
  const response = await fetch(requestPath(url), { credentials: inMiniApp ? "omit" : "same-origin", ...init, headers, signal:init.signal?AbortSignal.any([init.signal,AbortSignal.timeout(20000)]):AbortSignal.timeout(20000) });
  const raw: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const body = errorBodySchema.safeParse(raw);
    const text = body.success ? (body.data.message ?? body.data.error) : undefined;
    throw new ApiError(text ?? fallbackError, response.status, body.success ? body.data.need as string | undefined : undefined);
  }
  const parsed = schema.safeParse(raw);
  if (!parsed.success) throw new ApiError(fallbackError, response.status);
  return parsed.data;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const standApi = {
  focus: (method: Method, lang: string): Promise<Focus> =>
    send(base(method) + "/focus?lang=" + encodeURIComponent(lang), focusSchema),

  saveFocus: (method: Method, lang: string, identity: {run_id: string; revision: string}, answer: FocusAnswer): Promise<Focus> =>
    send(base(method) + "/focus?lang=" + encodeURIComponent(lang), focusSchema, json({...identity, ...answer})),
  catalogue: (method: Method, lang?: string): Promise<Catalogue> =>
    send(base(method) + "/catalogue?lang=" + encodeURIComponent(lang ?? document.documentElement.lang), catalogueSchema),

  async state(method: Method): Promise<ServerSnapshot> {
    const reply = await send(base(method) + "/state", stateResponseSchema);
    if (!reply.draft || !reply.run_id) return { active: null, history: reply.history };
    return {
      history: reply.history,
      active: {
        runId: reply.run_id,
        revision: reply.revision ?? 0,
        digest: reply.actual_digest ?? "",
        finished: reply.finished ?? false,
        score: reply.score ?? null,
        state: reply.draft,
      },
    };
  },

  async start(method: Method, input: StartInput): Promise<StartedRun> {
    const reply = await send(base(method) + "/start", startResponseSchema, json(input));
    return {
      runId: reply.run_id,
      revision: reply.revision,
      digest: reply.digest,
      state: reply.draft,
    };
  },

  saveDraft: (method: Method, identity: Identity, state: SessionState) =>
    send(base(method) + "/draft", draftAckSchema, json({ ...identity, state })),

  async saveNote(method: Method, identity: Identity, input: VisitNoteInput): Promise<StartedRun> {
    const reply=await send(base(method) + "/notes", startResponseSchema, json({...identity, ...input}));
    return {runId:reply.run_id,revision:reply.revision,digest:reply.digest,state:reply.draft};
  },

  async transcribe(audio: Blob, signal: AbortSignal): Promise<string> {
    const url = miniPrefix.replace(/\/visual$/, "") + "/transcribe";
    const response = await fetch(url, {method:"POST", headers:requestHeaders({"Content-Type":audio.type}),
      body:audio, signal, credentials:"omit"});
    const raw:unknown = await response.json().catch(()=>null);
    if (!response.ok || !raw || typeof raw !== "object" || !("text" in raw) || typeof raw.text !== "string") {
      const failure=errorBodySchema.safeParse(raw);
      throw new ApiError(failure.success ? failure.data.message ?? failure.data.error ?? "" : "", response.status);
    }
    return raw.text;
  },

  async calculate(method: Method, identity: Identity, finish: boolean): Promise<CalculatedRun> {
    const reply = await send(
      base(method) + (finish ? "/finish" : "/score"),
      scoreResponseSchema,
      json(identity),
    );
    return { score: reply.score, revision: reply.revision, digest: reply.digest, finished: reply.finished };
  },

  legacySync: (method: Method, identity: Identity) =>
    send(base(method) + "/legacy-sync", draftAckSchema, json(identity)),

  reportLanguages: (method: Method, unit: string) => send(base(method) + "/report-langs?unit=" + encodeURIComponent(unit), reportLanguagesSchema),

  options: (method: Method) => send(base(method) + "/options", optionsSchema),

  drop: (method: Method, runId: string) => send(base(method) + "/drop", zUnknownState, json({run_id: runId})),

  uploadPhoto: (method: Method, file: File): Promise<Photo> =>
    send(base(method) + "/photo", photoUploadSchema, {
      method: "POST",
      headers: { "Content-Type": file.type },
      body: file,
    }),
};

export const reportUrl = (method: Method, kind: "pdf" | "html"): string =>
  `${base(method)}/report.${kind}`;
export const historyReportUrl = (method: Method, runId: string): string =>
  `${base(method)}/history/${runId}/report.pdf`;
export const legacyUrl = (method: Method): string => `/legacy/${method}/tg/walk`;
