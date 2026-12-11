import { legacyUrl } from "../../api/stand";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { useLegacyLauncher } from "../../session/useLegacy";
import { Button, Card, ExternalButtonLink, H1, Sub } from "../../shared/ui";
import { useNav } from "../../shared/useNav";
import { Coverage } from "./Coverage";
import { Information } from "./Information";
import { ZoneList } from "./ZoneList";

/** Главная обхода: зоны, покрытие, сведения и переход к функциям прежнего интерфейса. */
export function WalkHome() {
  const { t } = useI18n();
  const { method, state } = useSession();
  const openLegacy = useLegacyLauncher();
  const nav = useNav();
  const isTrue = state.run?.mode === "true";

  return (
    <>
      <div>
        <H1>{t(isTrue ? "walk.titleTrue" : "walk.titleNormal")}</H1>
        <Sub>{t(isTrue ? "walk.subTrue" : "walk.subNormal")}</Sub>
      </div>
      {isTrue ? null : (
        <Button
          variant="primary"
          wide
          data-testid="add-record"
          onClick={() => {
            nav.openEditor({});
          }}
        >
          {t("walk.add")}
        </Button>
      )}
      <section>
        <Coverage />
      </section>
      <ZoneList />
      <Information />
      <Card className="p-s7">
        <details>
          <summary className="cursor-pointer font-semibold">{t("walk.others")}</summary>
          <p className="mt-s4 text-meta text-ink-2">{t("walk.othersText")}</p>
          <ExternalButtonLink
            small
            className="mt-s5"
            href={legacyUrl(method)}
            target="_blank"
            rel="noopener"
            onClick={openLegacy}
          >
            {t("walk.othersOpen")}
          </ExternalButtonLink>
        </details>
      </Card>
    </>
  );
}
