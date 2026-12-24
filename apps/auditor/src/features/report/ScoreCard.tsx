import type { Score } from "../../domain/schemas";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Card, cx } from "../../shared/ui";

const GRADE_CLASS: Record<string, string> = {
  A: "bg-grade-a-soft text-grade-a",
  B: "bg-grade-b-soft text-grade-b",
  C: "bg-grade-c-soft text-grade-c",
  D: "bg-grade-d-soft text-grade-d",
};

/** Результат расчёта штатного движка: процент, буква и вклад зон или процессов. Клиент ничего не считает. */
export function ScoreCard({ score }: { score: Score }) {
  const { t,lang } = useI18n();
  const { index } = useSession();
  const byProcess = score.breakdown_dimension === "process";
  const rows = Object.entries((byProcess ? score.by_process : score.zones) ?? {}).filter(
    ([, row]) => row.scored !== false,
  );
  return (
    <Card className="p-s7" data-stand-score>
      <h2 className="flex items-center gap-s5 text-title font-semibold">
        <span data-testid="score-pct">{score.pct == null ? "—" : new Intl.NumberFormat(lang,{maximumFractionDigits:2}).format(score.pct) + "%"}</span>
        <span
          className={cx("rounded-control px-s5 py-s2", GRADE_CLASS[(score.grade ?? "").toUpperCase()] ?? "bg-surface-3 text-ink")}
          data-testid="score-grade"
        >
          {score.grade ?? "—"}
        </span>
      </h2>
      <p className="mt-s4 text-meta text-ink-2">{t("report.result", { name: index.catalogue.name })}</p>
      <details className="mt-s5">
        <summary className="cursor-pointer py-s4">
          {t(byProcess ? "report.breakdownProcess" : "report.breakdownZone")}
        </summary>
        {rows.map(([code, row]) => (
          <div key={code} className="my-s5 flex items-center justify-between text-meta">
            <span>{typeof row["name_"+lang] === "string" ? String(row["name_"+lang]) : typeof row["name_en"] === "string" ? row["name_en"] : row.name_ru}</span>
            <strong className="font-num">{row.loss ? `−${row.loss}` : "0"}</strong>
          </div>
        ))}
        <p className="text-micro text-ink-3">{t(byProcess ? "report.noteProcess" : "report.noteZone")}</p>
      </details>
    </Card>
  );
}
