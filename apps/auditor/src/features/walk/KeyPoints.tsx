import { useI18n } from "../../i18n";
import { H1, Sub } from "../../shared/ui";
import { FocusChecks } from "./FocusChecks";

/** The same mandatory selection in either recording mode. */
export function KeyPoints() {
  const {t} = useI18n();
  return <><div><H1>{t("focus.title")}</H1><Sub>{t("focus.description")}</Sub><p className="mt-s3 text-meta text-ink-2">{t("focus.autoPhotos")}</p></div><FocusChecks /></>;
}
