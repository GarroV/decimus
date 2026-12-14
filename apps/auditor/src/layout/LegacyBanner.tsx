import { inMiniApp } from "../shared/miniHost";
import { legacyUrl } from "../api/stand";
import { useI18n } from "../i18n";
import { useSession } from "../session/SessionProvider";
import { useLegacyLauncher } from "../session/useLegacy";

/** «Запустить старую версию»: перед переходом подтверждённое передаётся общему слою (legacy-sync). */
export function LegacyBanner() {
  const { t } = useI18n();
  const { method } = useSession();
  const open = useLegacyLauncher();
  if (inMiniApp) return null;
  return (
    <nav
      className="shrink-0 border-b border-line bg-accent-soft text-center"
      aria-label={t("banner.label")}
    >
      <a
        href={legacyUrl(method)}
        target="_blank"
        rel="noopener"
        title={t("banner.legacyTitle")}
        data-legacy
        onClick={open}
        className="flex min-h-tap items-center justify-center px-s7 py-s5 text-dense font-semibold underline underline-offset-4"
      >
        {t("banner.legacy")}
      </a>
    </nav>
  );
}
