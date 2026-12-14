import type { MouseEventHandler } from "react";
import { useSession } from "../session/SessionProvider";
import { useI18n } from "../i18n";
import { inMiniApp, privateFile } from "./miniHost";

/** Keep explicit report downloads in the mini app's authenticated transport. */
export function useMiniDownload(): MouseEventHandler<HTMLAnchorElement> {
  const { notify } = useSession();
  const { t } = useI18n();
  return event => {
    if (!inMiniApp) return;
    event.preventDefault();
    const href = event.currentTarget.href;
    void privateFile(href).then(async response => {
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = new URL(href).pathname.split("/").at(-1) || "report.pdf";
      link.click();
      setTimeout(() => { URL.revokeObjectURL(url); }, 1000);
    }).catch((error: unknown) => { notify(error instanceof Error ? error.message : t("error.generic")); });
  };
}
