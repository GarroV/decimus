import type { Point } from "../../domain/schemas";
import { answerGood } from "../../domain/run";
import { checklistAnswer, violationChecksForPoint } from "../../domain/focus";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Button, cx } from "../../shared/ui";
import { useNav } from "../../shared/useNav";

/** Пункт чек-листа: критерии, ответ «Всё хорошо» или замечание с карточкой. */
export function PointRow({ point }: { point: Point }) {
  const { t } = useI18n();
  const { state, ctrl, notify, focus } = useSession();
  const nav = useNav();
  const run = state.run;
  if (!run) return null;
  const answer = checklistAnswer(run, point, focus);
  const sharedChecks = violationChecksForPoint(focus, point);
  const record = answer?.type === "issue" ? run.records.find((r) => r.id === answer.recordId) : undefined;

  const markGood = () => {
    const result = answerGood(ctrl.getSnapshot().state, point.id);
    if (result.ok) ctrl.update(() => result.value);
    else notify(t("point.hasRecord"));
  };

  return (
    <article className="border-b border-line p-s7 last:border-b-0" data-point={point.id}>
      <div className="flex items-center justify-between gap-s5">
        <h3 className="text-body font-medium">{point.title}</h3>
      </div>
      {point.guidance ? <p className="mt-s3 text-meta text-ink-2">{point.guidance}</p> : null}
      <p className="mt-s3 text-meta text-ink-2">
        {point.process}
      </p>
      <details className="mt-s3 text-meta text-ink-2">
        <summary className="cursor-pointer">{t("point.criteria", { levels: point.levels.join(" / ") })}</summary>
        <pre className="mt-s3 max-h-[220px] overflow-auto whitespace-pre-wrap rounded-control bg-surface-3 p-s5 font-sans text-meta">
          {point.criteria}
        </pre>
      </details>
      {sharedChecks.length ? <div className="mt-s6"><Button small onClick={() => { nav.openTab("important"); }}>{t(answer?.type === "good" ? "focus.goodSaved" : answer?.type === "sharedIssue" ? "focus.issueSaved" : "focus.answerShared")}</Button></div> : <div className="mt-s6 flex flex-wrap gap-s4">
        <Button
          small
          data-testid="answer-good"
          aria-pressed={answer?.type === "good"}
          className={cx(answer?.type === "good" && "border-ok-line bg-ok-soft text-ok")}
          onClick={markGood}
        >
          {t("point.good")}
        </Button>
        <Button
          small
          data-testid="answer-issue"
          aria-pressed={answer?.type === "issue"}
          className={cx(answer?.type === "issue" && "border-accent-line bg-accent-soft text-accent")}
          onClick={() => {
            if (answer?.type === "issue") nav.openEditor({context:point.id,recordId:answer.recordId});
            else nav.openCapture(point.id);
          }}
        >
          {t("point.issue")}
        </Button>
      </div>}
      {answer?.type === "na" ? (
        <p className="mt-s4 text-meta text-ink-2">{t("point.reason", { reason: answer.reason })}</p>
      ) : null}
      {record ? (
        <>
          <p className="mt-s4 text-meta text-ink-2">{record.text}</p>
          <Button
            small
            variant="ghost"
            onClick={() => {
              nav.openEditor({ recordId: record.id });
            }}
          >
            {t("point.open")}
          </Button>
        </>
      ) : null}
    </article>
  );
}
