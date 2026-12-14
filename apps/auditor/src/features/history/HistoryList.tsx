import { useMiniDownload } from "../../shared/useMiniDownload";
import { historyReportUrl } from "../../api/stand";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Card } from "../../shared/ui";

/** Ссылки на PDF ранее завершённых проверок этой методологии, новые сверху. */
export function HistoryList() {
  const { t } = useI18n();
  const download = useMiniDownload();
  const { method, history } = useSession();
  const finished = history.filter((h) => h.finished && h.method === method).toReversed();
  return (
    <Card className="p-s7">
      <details>
        <summary className="cursor-pointer font-semibold">{t("history.title")}</summary>
        {finished.length === 0 ? (
          <p className="mt-s5 text-meta text-ink-2">{t("history.empty")}</p>
        ) : (
          finished.map((h) => (
            <p key={h.run_id} className="mt-s5">
              <a onClick={download} href={historyReportUrl(method, h.run_id)}>{t("history.pdf", { unit: h.unit })}</a>
            </p>
          ))
        )}
      </details>
    </Card>
  );
}
