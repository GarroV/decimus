import { useI18n } from "../i18n";
import { useSession } from "../session/SessionProvider";
import { Button, Note, cx } from "../shared/ui";

/** Шапка приложения: проверка, методология, состояние сохранения, развилка при конфликте. */
export function RunHeader() {
  const { t } = useI18n();
  const { state, index, saving, failure, conflict, storageIssue, ctrl, notify } = useSession();
  const run = state.run;
  const message = conflict ? t("conflict.failure") : failure;
  const status = run?.saved
    ? t("status.saved")
    : (message ?? (saving ? t("status.saving") : t("status.draftSaved")));

  const choose = (keep: "local" | "server") => {
    ctrl.resolveConflict(keep).catch((error: unknown) => {
      notify(error instanceof Error ? error.message : t("error.generic"));
    });
  };

  return (
    <header className="shrink-0 border-b border-line bg-surface px-s8 pb-s6 pt-s7">
      <div className="text-lead font-semibold">{run?.meta.unit ?? t("head.newInspection")}</div>
      <div className="mt-s2 text-meta text-ink-2">
        {index.catalogue.name}
        {run ? ` · ${t(run.mode === "true" ? "mode.true" : "mode.normal")}` : ""}
      </div>
      <div
        className={cx("mt-s3 min-h-[17px] text-micro", message && !run?.saved ? "text-err" : "text-ink-3")}
        role="status"
        data-testid="stand-status"
      >
        {status}
      </div>
      {storageIssue ? (
        <Note tone="error" role="alert" className="mt-s5">
          {t("status.storage")}
        </Note>
      ) : null}
      {conflict ? (
        <Note tone="warn" className="mt-s5">
          <p>{t("conflict.text")}</p>
          <div className="mt-s4 flex gap-s4">
            <Button small onClick={() => { choose("local"); }} data-testid="conflict-local">
              {t("conflict.local")}
            </Button>
            <Button small onClick={() => { choose("server"); }} data-testid="conflict-server">
              {t("conflict.server")}
            </Button>
          </div>
        </Note>
      ) : null}
    </header>
  );
}
