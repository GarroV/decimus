import { checksInZone, focusKey } from "../../domain/focus";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Button, Card, Note } from "../../shared/ui";
import { FocusCheckCard } from "./FocusCheckCard";

export function FocusChecks({zone}: {zone?: string}) {
  const {t} = useI18n();
  const {focus, focusLoading, focusError, refreshFocus} = useSession();
  if (focusLoading) return <p role="status" className="text-meta text-ink-2">{t("focus.loading")}</p>;
  if (focusError) return <Note tone="error"><p>{t("focus.loadFailed")}</p><p>{focusError}</p><Button small onClick={() => { void refreshFocus().catch(() => undefined); }}>{t("app.retry")}</Button></Note>;
  const checks = zone ? checksInZone(focus, zone) : focus?.enabled ? focus.checks : [];
  if (!checks.length) return zone ? null : <p className="text-ink-2">{t("key.empty")}</p>;
  return <section className="space-y-s4" aria-label={t("focus.title")}>
    {zone ? <h2 className="text-title font-semibold">{t("focus.title")}</h2> : null}
    <Card>{checks.map(check => <FocusCheckCard key={focusKey(check)} check={check} />)}</Card>
  </section>;
}
