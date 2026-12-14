import { inMiniApp, returnToMiniApp } from "../shared/miniHost";
import type { MouseEvent } from "react";
import { legacyUrl } from "../api/stand";
import { useI18n } from "../i18n";
import { today } from "../shared/dates";
import { useSession } from "./SessionProvider";

/**
 * Переход в прежний интерфейс той же проверки. Вкладка открывается сразу (иначе её
 * заблокирует браузер), затем подтверждённое передаётся общему слою (legacy-sync).
 */
export function useLegacyLauncher(): (event: MouseEvent) => void {
  const { t } = useI18n();
  const { method, state, ctrl, notify } = useSession();
  return (event) => {
    event.preventDefault();
    if (inMiniApp) {
      void ctrl.flush().then(() => { returnToMiniApp(); }).catch((error: unknown) => {
        notify(error instanceof Error ? error.message : t("error.generic"));
      });
      return;
    }
    const popup = window.open("about:blank", "_blank");
    ctrl
      .prepareLegacy({
        unit: t("start.unitDefault"),
        date: today(),
        auditor: t("start.auditorDefault"),
        mode: state.preferred,
      })
      .then(() => {
        if (popup) popup.location.href = legacyUrl(method);
      })
      .catch((error: unknown) => {
        popup?.close();
        notify(error instanceof Error ? error.message : t("error.generic"));
      });
  };
}
