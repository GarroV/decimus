import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Button } from "../../shared/ui";
import { useNav } from "../../shared/useNav";

export function FocusProgress() {
  const {t, lang} = useI18n();
  const {focus, focusLoading, focusError} = useSession();
  const nav = useNav();
  if (focus && !focus.enabled) return null;
  const number = new Intl.NumberFormat(lang);
  const required = focus?.checks.filter(check => check.required).length ?? 0;
  const pending = focus?.required_pending ?? 0;
  return <div className="flex flex-wrap items-center justify-between gap-s3 rounded-control border border-line p-s4">
    <p className="text-meta" role="status">{focusLoading ? t("focus.loading") : focusError || !focus ? t("focus.loadFailed") : t("focus.progress", {done: number.format(required - pending), total: number.format(required)})}</p>
    <Button small onClick={() => { nav.openTab("important"); }}>{t("focus.open")}</Button>
  </div>;
}
