// Контроллер одной проверки: локальное хранение, отправка черновика на сервер,
// обработка 409. Экземпляр создаётся на экран методологии и живёт в его провайдере;
// глобального состояния нет. Побочные эффекты приходят снаружи (api, storage).
import { ApiError, type CalculatedRun, type Identity, type ServerSnapshot, type StartInput } from "../api/stand";
import { reconcileBoot } from "../domain/boot";
import {
  MAX_PHOTO_BYTES,
  MAX_PHOTOS,
  addEditorPhoto,
  blankState,
} from "../domain/run";
import {
  sessionStateSchema,
  type HistoryEntry,
  type Method,
  type Photo,
  type Score,
  type SessionState,
} from "../domain/schemas";

export const SAVE_DELAY_MS = 250;

export type Snapshot = {
  readonly state: SessionState;
  readonly score: Score | null;
  readonly history: readonly HistoryEntry[];
  readonly hasServerRun: boolean;
  readonly saving: boolean;
  /** Текст отказа сервера; при `conflict` показывается своя подпись. */
  readonly failure: string | null;
  readonly conflict: boolean;
  readonly storageIssue: boolean;
  readonly busy: boolean;
  readonly recovery: SessionState | null;
};

export type StandApi = {
  saveNote?: (method: Method, identity: Identity, input: import("../api/stand").VisitNoteInput) => Promise<import("../api/stand").StartedRun>;
  state: (method: Method) => Promise<ServerSnapshot>;
  start: (
    method: Method,
    input: StartInput,
  ) => Promise<{ runId: string; revision: number; digest: string; state: SessionState }>;
  saveDraft: (
    method: Method,
    identity: Identity,
    state: SessionState,
  ) => Promise<{ revision: number; digest: string }>;
  calculate: (method: Method, identity: Identity, finish: boolean) => Promise<CalculatedRun>;
  legacySync: (method: Method, identity: Identity) => Promise<{ revision: number; digest: string }>;
  uploadPhoto: (method: Method, file: File) => Promise<Photo>;
};

export type KeyValueStorage = {
  getItem: (key: string) => string | null;
  setItem: (key: string, value: string) => void;
};

export type PhotoUploadError = "limit" | "size" | { message: string };

export type Controller = {
  saveNote: (input: import("../api/stand").VisitNoteInput) => Promise<void>;
  subscribe: (listener: () => void) => () => void;
  getSnapshot: () => Snapshot;
  update: (change: (state: SessionState) => SessionState) => void;
  flush: () => Promise<void>;
  start: (input: StartInput) => Promise<void>;
  calculate: (finish: boolean) => Promise<void>;
  prepareLegacy: (input: StartInput) => Promise<void>;
  resolveConflict: (keep: "local" | "server") => Promise<void>;
  refreshOnFocus: () => Promise<void>;
  newInspection: () => void;
  uploadPhotos: (files: readonly File[]) => Promise<PhotoUploadError | null>;
  dispose: () => void;
};

type Deps = {
  method: Method;
  api: StandApi;
  storage: KeyValueStorage;
  boot: ServerSnapshot;
  newId: () => string;
};

/** Тот же ключ, что у прежнего интерфейса: оба читают одну локальную копию. */
export const storageKey = (method: Method): string => `decimus-functional-${method}-v1`;

export function readLocalState(storage: KeyValueStorage, method: Method): SessionState | null {
  try {
    const raw = storage.getItem(storageKey(method));
    if (!raw) return null;
    const parsed = sessionStateSchema.safeParse(JSON.parse(raw));
    return parsed.success ? parsed.data : null;
  } catch {
    return null;
  }
}

const messageOf = (error: unknown): string => (error instanceof Error ? error.message : String(error));

export function createController(deps: Deps): Controller {
  const { method, api, storage, newId } = deps;
  const key = storageKey(method);
  const outcome = reconcileBoot(readLocalState(storage, method), deps.boot.active);

  let server = outcome.server;
  let pending: SessionState | null = outcome.flushPending ? outcome.state : null;
  let sending: Promise<void> | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const listeners = new Set<() => void>();

  const recoveryKey = (runId: string) => `${key}-recovery-${runId}`;
  const initialRecovery = (() => {
    const active = deps.boot.active;
    if (!active) return null;
    if (outcome.recovery) {
      try {
        storage.setItem(recoveryKey(active.runId), JSON.stringify(outcome.recovery));
      } catch {
        // хранилище переполнено: копия остаётся только в памяти этой вкладки
      }
      return outcome.recovery;
    }
    if (!active.finished) return null;
    try {
      const raw = storage.getItem(recoveryKey(active.runId));
      return raw ? sessionStateSchema.parse(JSON.parse(raw)) : null;
    } catch {
      return null;
    }
  })();

  let snapshot: Snapshot = {
    state: outcome.state,
    score: deps.boot.active?.score ?? null,
    history: deps.boot.history,
    hasServerRun: server !== null,
    saving: pending !== null,
    failure: outcome.conflict ? "conflict" : null,
    conflict: outcome.conflict,
    storageIssue: false,
    busy: false,
    recovery: initialRecovery,
  };

  const set = (patch: Partial<Snapshot>): void => {
    snapshot = { ...snapshot, ...patch };
    listeners.forEach((listener) => {
      listener();
    });
  };

  const writeLocal = (state: SessionState): void => {
    try {
      storage.setItem(key, JSON.stringify(state));
      if (snapshot.storageIssue) set({ storageIssue: false });
    } catch {
      set({ storageIssue: true });
    }
  };

  const identity = (): Identity => {
    if (!server) throw new Error("no-run");
    return { run_id: server.runId, revision: server.revision, digest: server.digest };
  };

  /** Есть ли непереданная копия (читается заново: за время запроса она могла появиться). */
  const isQueued = (): boolean => pending !== null;

  const schedule = (): void => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      flush().catch(() => undefined);
    }, SAVE_DELAY_MS);
  };

  /** Принимает новое состояние: помечает непереданным, пишет локально, ставит отправку. */
  const commit = (next: SessionState): void => {
    let stored = next;
    if (server && next.run && !next.run.saved) {
      stored = {
        ...next,
        _pending: true,
        _baseRevision: server.revision,
        _baseDigest: server.digest,
        _mutation: newId(),
      };
      pending = stored;
      schedule();
    }
    writeLocal(stored);
    set({ state: stored, saving: pending !== null });
  };

  async function flush(): Promise<void> {
    if (snapshot.conflict) throw new Error("conflict");
    clearTimeout(timer);
    if (sending) {
      await sending;
      if (snapshot.failure) throw new Error(snapshot.failure);
      if (pending) return flush();
      return;
    }
    if (!pending || !server) return;
    const payload = pending;
    const sent = identity();
    pending = null;
    set({ saving: true });
    sending = (async () => {
      try {
        const ack = await api.saveDraft(method, sent, payload);
        server = { runId: sent.run_id, revision: ack.revision, digest: ack.digest };
        set({ failure: null });
        if (!isQueued()) {
          const clean = { ...snapshot.state, _pending: false };
          writeLocal(clean);
          set({ state: clean });
        }
      } catch (error) {
        pending ??= payload;
        set({
          failure: messageOf(error),
          conflict: error instanceof ApiError && error.status === 409,
        });
        throw error;
      } finally {
        sending = null;
        set({ saving: isQueued() });
      }
    })();
    return sending;
  }

  // Ответы приходят в любом порядке: поздний ответ на ранний запрос не должен
  // затирать более свежую историю (на стенде за Worker это воспроизводилось).
  let historyRequest = 0;
  const refreshHistory = (): void => {
    const ticket = ++historyRequest;
    api
      .state(method)
      .then((reply) => {
        if (ticket === historyRequest) set({ history: reply.history });
      })
      .catch(() => undefined);
  };

  /** Взять с сервера актуальную ревизию и (по желанию) его копию черновика. */
  async function adoptServer(takeState: boolean): Promise<void> {
    const reply = await api.state(method);
    const active = reply.active;
    if (!active) return;
    server = { runId: active.runId, revision: active.revision, digest: active.digest };
    if (takeState) {
      pending = null;
      clearTimeout(timer);
      writeLocal(active.state);
      set({ state: active.state, score: active.score, saving: sending !== null });
    }
    historyRequest += 1;
    set({ history: reply.history });
  }

  const start = async (input: StartInput): Promise<void> => {
    if (snapshot.busy) return;
    set({ busy: true });
    try {
      const started = await api.start(method, input);
      server = { runId: started.runId, revision: started.revision, digest: started.digest };
      pending = null;
      writeLocal(started.state);
      set({ state: started.state, score: null, failure: null, conflict: false, hasServerRun: true });
      refreshHistory();
    } finally {
      set({ busy: false });
    }
  };

  const calculate = async (finish: boolean): Promise<void> => {
    set({ busy: true });
    try {
      await flush();
      const sent = identity();
      const reply = await api.calculate(method, sent, finish);
      server = { runId: sent.run_id, revision: reply.revision, digest: reply.digest };
      if (finish) {
        const done = snapshot.state.run
          ? { ...snapshot.state, _pending: false, run: { ...snapshot.state.run, saved: true } }
          : snapshot.state;
        writeLocal(done);
        set({ state: done, score: reply.score, failure: null });
        refreshHistory();
      } else {
        set({ score: reply.score, failure: null });
      }
    } catch (error) {
      set({ failure: messageOf(error), conflict: error instanceof ApiError && error.status === 409 });
      throw error;
    } finally {
      set({ busy: false });
    }
  };

  return {
    subscribe(listener) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    getSnapshot: () => snapshot,

    update(change) {
      const next = change(snapshot.state);
      if (next !== snapshot.state) commit(next);
    },

    flush,
    start,
    calculate,

    async saveNote(input) {
      await flush();
      if (!server || !api.saveNote || snapshot.conflict || snapshot.state.run?.saved) throw new Error("note-unavailable");
      set({busy:true});
      try {
        const ack=await api.saveNote(method,identity(),input);
        server={runId:ack.runId,revision:ack.revision,digest:ack.digest};
        writeLocal(ack.state);
        set({state:ack.state,failure:null});
      } catch(error) {
        set({failure:messageOf(error),conflict:error instanceof ApiError && error.status===409});
        throw error;
      } finally { set({busy:false}); }
    },

    async prepareLegacy(input) {
      if (!snapshot.state.run) await start(input);
      await flush();
      if (!server) throw new Error("no-run");
      if (!snapshot.state.run?.saved) {
        const synced = await api.legacySync(method, identity());
        server = { ...server, revision: synced.revision, digest: synced.digest };
      }
    },

    async resolveConflict(keep) {
      await adoptServer(keep === "server");
      set({ conflict: false, failure: null });
      if (keep === "local") {
        commit({ ...snapshot.state });
        await flush();
      }
    },

    async refreshOnFocus() {
      const { state } = snapshot;
      if (!server || pending || sending || state.draft || state.run?.saved || snapshot.conflict) return;
      try {
        const reply = await api.state(method);
        const active = reply.active;
        if (active && active.runId === server.runId && (active.revision !== server.revision || active.digest !== server.digest)) {
          server = { runId: active.runId, revision: active.revision, digest: active.digest };
          writeLocal(active.state);
          set({ state: active.state, score: active.score, failure: null });
        }
      } catch (error) {
        set({ failure: messageOf(error) });
      }
    },

    newInspection() {
      pending = null;
      clearTimeout(timer);
      const next = blankState(snapshot.state.preferred);
      writeLocal(next);
      set({ state: next, score: null, failure: null, saving: false });
      refreshHistory();
    },

    async uploadPhotos(files) {
      const draft = snapshot.state.draft;
      if (!draft) return null;
      if (draft.photos.length + files.length > MAX_PHOTOS) return "limit";
      if (files.some((f) => f.size > MAX_PHOTO_BYTES)) return "size";
      set({ busy: true });
      try {
        for (const file of files) {
          const photo = await api.uploadPhoto(method, file);
          commit(addEditorPhoto(snapshot.state, photo));
        }
        return null;
      } catch (error) {
        return { message: messageOf(error) };
      } finally {
        set({ busy: false });
      }
    },

    dispose() {
      clearTimeout(timer);
    },
  };
}
