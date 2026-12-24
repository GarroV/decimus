import { pendingPointIds, requiredCount } from "../../domain/run";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { FocusProgress } from "./FocusProgress";

/** Сводка покрытия: в свободном режиме — счётчик, в чек-листе — полоса ответов. */
export function Coverage() {
  const { t } = useI18n();
  const { state, index, focus } = useSession();
  const run = state.run;
  if (!run) return null;
  if (run.mode === "normal") {
    return <><FocusProgress /><p className="text-meta text-ink-2">{t("walk.coverageNormal", { n: run.records.length })}</p></>;
  }
  const total = requiredCount(index, run);
  const left = pendingPointIds(index, run, focus).length;
  const done = total - left;
  return (
    <div className="space-y-s4">
      <FocusProgress />
      <div className="flex justify-between text-meta text-ink-2">
        <span>{t("walk.coverageDone", { done, total })}</span>
        <span>{left ? t("walk.coverageLeft", { n: left }) : t("walk.coverageReady")}</span>
      </div>
      <div className="progress__track mt-s5">
        <div className="progress__bar" style={{ width: `${total ? (done / total) * 100 : 0}%` }} />
      </div>
    </div>
  );
}
