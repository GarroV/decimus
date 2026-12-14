import { useNavigate } from "react-router";
import { inMiniApp, nativeAction, technicalChecksAvailable } from "../../shared/miniHost";
import { canCalculate, finishBlock, startClassification } from "../../domain/review";
import { needsAnalysis, pendingPointIds, unconfirmedRecords } from "../../domain/run";
import { useI18n, type Key } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { FooterHint, Screen } from "../../shared/Screen";
import { paths } from "../../shared/paths";
import { Button, Card, H1, Note, Sub } from "../../shared/ui";
import { useNav } from "../../shared/useNav";
import { ScoreCard } from "../report/ScoreCard";
import { RecordCard } from "../walk/RecordCard";
import { ReviewBox } from "./ReviewBox";

const BLOCK_KEY: Record<NonNullable<ReturnType<typeof finishBlock>>, Key> = {
  unanswered: "footer.blockUnanswered",
  busy: "footer.blockBusy",
  unconfirmed: "footer.blockUnconfirmed",
};

/** Вычитка: пункт и класс каждого наблюдения подтверждает человек; затем расчёт и сохранение. */
export function ReviewScreen() {
  const { t } = useI18n();
  const { method, state, index, score, busy, ctrl, notify } = useSession();
  const nav = useNav();
  const navigate = useNavigate();
  const run = state.run;
  if (!run) return null;

  const pending = pendingPointIds(index, run).length;
  const block = finishBlock(state, index, busy);
  const reportError = (error: unknown) => {
    notify(error instanceof Error ? error.message : t("error.generic"));
  };

  const calculate = () => {
    ctrl.calculate(false).catch(reportError);
  };
  const technical = () => { void ctrl.flush().then(() => nativeAction("technical")).catch(reportError); };
  const finish = () => {
    if (inMiniApp) {
      void ctrl.calculate(false).then(() => nativeAction("finish")).catch(reportError);
      return;
    }
    ctrl
      .calculate(true)
      .then(() => navigate(paths.report(method)))
      .catch(reportError);
  };

  return (
    <Screen
      footer={
        <>
          <Button small variant="ghost" onClick={nav.backToWalk} data-testid="back-walk">
            {t("footer.backToWalk")}
          </Button>
          <Button variant="primary" wide disabled={block !== null} onClick={finish} data-testid="finish">
            {t(busy ? "footer.finishing" : "footer.finish")}
          </Button>
          <FooterHint>{block ? t(BLOCK_KEY[block]) : t("footer.finishReady")}</FooterHint>
        </>
      }
    >
      <div>
        <H1>{t("review.title")}</H1>
        <Sub>{t("review.sub")}</Sub>
      </div>
      <div className="flex flex-wrap gap-s4 text-dense">
        <span className="rounded-control border border-line px-s5 py-s4">
          {t("review.statRecords", { n: run.records.length })}
        </span>
        <span className="rounded-control border border-line px-s5 py-s4">
          {t("review.statConfirmed", { n: run.records.filter((r) => r.analysis?.confirmed).length })}
        </span>
      </div>
      {needsAnalysis(run).length ? (
        <Button
          variant="primary"
          wide
          data-testid="classify"
          onClick={() => {
            ctrl.update((s) => startClassification(s, index));
          }}
        >
          {t("review.classify")}
        </Button>
      ) : null}
      {run.mode === "true" && pending ? (
        <Note tone="warn">
          {t("review.missing", { n: pending })}
          <div>
            <Button small className="mt-s4" onClick={nav.openMissing}>
              {t("review.continue")}
            </Button>
          </div>
        </Note>
      ) : null}
      {run.records.length ? (
        <Card>
          {run.records.map((r) => (
            <RecordCard key={r.id} record={r} review={<ReviewBox record={r} />} />
          ))}
        </Card>
      ) : null}
      {canCalculate(state, index) ? (
        <Button wide disabled={busy} onClick={calculate} data-testid="calculate">
          {t(busy ? "review.calculating" : "review.calculate")}
        </Button>
      ) : null}
      {score && unconfirmedRecords(run).length === 0 ? <ScoreCard score={score} /> : null}
      {technicalChecksAvailable() ? <Button wide onClick={technical}>{t("head.technical")}</Button> : null}
    </Screen>
  );
}
