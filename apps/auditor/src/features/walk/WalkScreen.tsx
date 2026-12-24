import { useParams, useSearchParams } from "react-router";
import { pendingPointIds } from "../../domain/run";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { FooterHint, Screen } from "../../shared/Screen";
import type { WalkTab } from "../../shared/paths";
import { Button } from "../../shared/ui";
import { useNav } from "../../shared/useNav";
import { technicalChecksAvailable } from "../../shared/miniHost";
import { KeyPoints } from "./KeyPoints";
import { RecordsTab } from "./RecordsTab";
import { Tabs } from "./Tabs";
import { WalkHome } from "./WalkHome";
import { ZoneView } from "./ZoneView";

const tabOf = (value: string | null): WalkTab =>
  value === "records" || value === "important" ? value : "walk";

export function WalkScreen() {
  const { t } = useI18n();
  const { state, index, focus } = useSession();
  const nav = useNav();
  const zone = useParams().zone;
  const tab = tabOf(useSearchParams()[0].get("tab"));
  const run = state.run;
  if (!run) return null;
  const pending = pendingPointIds(index, run, focus).length;
  const position = zone ? index.zoneIds.indexOf(zone) : -1;
  const previousZone = position > 0 ? index.zoneIds[position - 1] : undefined;
  const nextZone = position >= 0 ? index.zoneIds[position + 1] : undefined;

  let body;
  if (zone) body = <ZoneView key={zone} zone={zone} />;
  else if (tab === "records") body = <RecordsTab />;
  else if (tab === "important") body = <KeyPoints />;
  else body = <WalkHome />;

  return (
    <>
      <Tabs active={zone ? "walk" : tab} />
      <Screen
        footer={
          <>
            {zone ? <div className="mb-s3 grid grid-cols-2 gap-s3">
              <Button small disabled={!previousZone} onClick={() => { if (previousZone) nav.openZone(previousZone); }}>{t("zone.previous")}</Button>
              <Button small disabled={!nextZone} onClick={() => { if (nextZone) nav.openZone(nextZone); }}>{t("zone.next")}</Button>
            </div> : null}
            <Button variant="primary" wide onClick={nav.toReview} data-testid="to-review">
              {t("footer.toReview")}
            </Button>
            <FooterHint>
              {pending ? t("footer.pending", { n: pending }) : t(technicalChecksAvailable() ? "footer.checkTechnical" : "footer.allAnswered")}
            </FooterHint>
          </>
        }
      >
        {body}
      </Screen>
    </>
  );
}
