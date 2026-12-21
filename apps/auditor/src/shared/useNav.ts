import { useLocation, useNavigate } from "react-router";
import { z } from "zod";
import { openEditor, openMissing, openScreen, openTab, openZone } from "../domain/run";
import { useSession } from "../session/SessionProvider";
import { paths, type WalkTab } from "./paths";

const fromSchema = z.object({ from: z.string().startsWith("/") });

/**
 * Переходы между экранами. Позиция дублируется в серверный черновик
 * (screen/tab/zone), чтобы прежний интерфейс и обновление страницы возвращали на то же место.
 */
export function useNav() {
  const { method, index, ctrl, focus, notify } = useSession();
  const navigate = useNavigate();
  const location = useLocation();
  const go = (to: string, replace = false, state?: unknown) => {
    void navigate(to, { replace, state });
  };
  const here = location.pathname + location.search;

  const parsedFrom = fromSchema.safeParse(location.state);
  /** Куда вернуться из редактора или просмотра фото. */
  const returnTo = parsedFrom.success ? parsedFrom.data.from : paths.walk(method);

  return {
    returnTo,
    openTab: (tab: WalkTab) => {
      ctrl.update((s) => openTab(s, tab));
      go(paths.walk(method, { tab }));
    },
    openZone: (zone: string) => {
      ctrl.update((s) => openZone(s, zone));
      go(paths.walk(method, { zone }));
    },
    closeZone: () => {
      ctrl.update((s) => openZone(s, null));
      go(paths.walk(method));
    },
    toReview: () => {
      ctrl.update((s) => openScreen(s, "review"));
      go(paths.review(method));
    },
    backToWalk: () => {
      ctrl.update((s) => openScreen(s, "walk"));
      go(paths.walk(method));
    },
    openMissing: () => {
      ctrl.update((s) => openMissing(s, index, focus));
      const run = ctrl.getSnapshot().state.run;
      go(paths.walk(method, { zone: run?.zone, tab: run?.tab }));
    },
    openCapture: (context?: string) => {
      void ctrl.flush().then(() => { go(ctrl.getSnapshot().state.draft ? paths.edit(method) : paths.capture(method, context), false, { from: here }); })
        .catch((error:unknown) => { notify(error instanceof Error ? error.message : ""); });
    },
    openEditor: (options: { context?: string | undefined; recordId?: string | undefined }) => {
      ctrl.update((s) => openEditor(s, index, options));
      go(paths.edit(method), false, { from: here });
    },
    back: () => {
      go(returnTo, true);
    },
    openPhoto: (recordId: string, photoId: string) => {
      go(paths.photo(method, recordId, photoId), false, { from: here });
    },
  };
}
