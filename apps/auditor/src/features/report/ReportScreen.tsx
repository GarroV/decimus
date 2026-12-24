import { inMiniApp } from "../../shared/miniHost";
import { useMiniDownload } from "../../shared/useMiniDownload";
import { useNavigate } from "react-router";
import { reportUrl } from "../../api/stand";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { downloadJson } from "../../shared/download";
import { Screen } from "../../shared/Screen";
import { paths } from "../../shared/paths";
import { Button, ExternalButtonLink, H1, Note, Sub } from "../../shared/ui";
import { ScoreCard } from "./ScoreCard";

/** Завершённая проверка: результат, PDF и HTML. Правки заморожены на сервере. */
export function ReportScreen() {
  const { t } = useI18n();
  const { method, state, index, score, recovery, ctrl } = useSession();
  const navigate = useNavigate();
  const download = useMiniDownload();
  const run = state.run;
  if (!run) return null;

  const another = () => {
    ctrl.newInspection();
    void navigate(paths.start(method));
  };

  return (
    <Screen
      footer={
        <Button wide onClick={another} data-testid="new-inspection">
          {t("report.another")}
        </Button>
      }
    >
      <div>
        <H1>{t("report.title")}</H1>
        <Sub>
          {run.meta.unit} · {index.catalogue.name}
        </Sub>
      </div>
      {score ? <ScoreCard score={score} /> : null}
      <ExternalButtonLink onClick={download} variant="primary" wide href={reportUrl(method, "pdf")} data-report-pdf>
        {t("report.pdf")}
      </ExternalButtonLink>
      {inMiniApp ? null : <ExternalButtonLink onClick={download} wide href={reportUrl(method, "html")}>{t("report.html")}</ExternalButtonLink>}
      {recovery ? (
        <Note tone="warn">
          {t("report.recovery")}
          <div>
            <Button
              small
              className="mt-s4"
              onClick={() => {
                downloadJson("DECIMUS pending input.json", recovery);
              }}
            >
              {t("report.recoveryDownload")}
            </Button>
          </div>
        </Note>
      ) : null}
      <p className="text-meta text-ink-3">{t("report.footnote")}</p>
    </Screen>
  );
}
