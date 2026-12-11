// Согласование локальной копии с серверной при открытии экрана.
// Чистая функция: решает, чью версию взять и нужна ли явная развилка для человека.
import type { ServerRun } from "../api/stand";
import { blankState } from "./run";
import type { SessionState } from "./schemas";

export type BootOutcome = {
  state: SessionState;
  /** Серверный след: по нему сверяются дальнейшие записи. Пусто, пока проверки нет. */
  server: { runId: string; revision: number; digest: string } | null;
  conflict: boolean;
  /** true — локальный непереданный ввод надо дослать на сервер после загрузки. */
  flushPending: boolean;
  /** Локальный ввод, который не попал в уже завершённую проверку: сохранить отдельно. */
  recovery: SessionState | null;
};

export function reconcileBoot(local: SessionState | null, active: ServerRun | null): BootOutcome {
  if (!active) {
    return {
      state: blankState(local?.preferred ?? "normal"),
      server: null,
      conflict: false,
      flushPending: false,
      recovery: null,
    };
  }
  const server = { runId: active.runId, revision: active.revision, digest: active.digest };
  const sameRun = local?.run?.id === active.runId;
  const localIsNewer =
    !active.finished && !!local?._pending && sameRun && local._mutation !== active.state._mutation;
  if (local && localIsNewer) {
    const conflict = local._baseRevision !== active.revision || local._baseDigest !== active.digest;
    return { state: local, server, conflict, flushPending: !conflict, recovery: null };
  }
  const recovery = active.finished && !!local?._pending && sameRun ? local : null;
  return {
    state: active.state,
    server,
    conflict: false,
    flushPending: !!active.state._pending && !active.state.run?.saved,
    recovery,
  };
}
