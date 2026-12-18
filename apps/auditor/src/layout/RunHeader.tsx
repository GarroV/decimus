import { useI18n } from "../i18n";
import { useSession } from "../session/SessionProvider";
import { Button, Note } from "../shared/ui";

export function RunHeader() {
  const { t } = useI18n();
  const { state, saving, failure, conflict, storageIssue, ctrl, notify } = useSession();
  const run = state.run;
  if (!run) return null;
  const choose = (keep:"local"|"server") => { void ctrl.resolveConflict(keep).catch((error:unknown) => { notify(error instanceof Error ? error.message : t("error.generic")); }); };
  return <header className="shrink-0 border-b border-line px-s5 py-s2">
    <div className="flex flex-wrap items-center justify-between gap-s3">
      <strong className="min-w-0 truncate text-body">{run.meta.unit}</strong>
      <select className="rounded-control border border-line bg-surface p-s3 text-meta" value={run.mode} disabled={run.saved}
        aria-label={t("head.mode")} onChange={event => { const mode=event.target.value === "true" ? "true" : "normal"; ctrl.update(s => s.run ? {...s, preferred:mode, run:{...s.run,mode}} : s); }}>
        <option value="normal">{t("mode.normal")}</option><option value="true">{t("mode.true")}</option>
      </select>
    </div>
    {saving ? <p role="status" className="text-micro text-ink-3">{t("status.saving")}</p> : null}
    {failure ? <Note tone="error" className="mt-s3">{failure}</Note> : null}
    {storageIssue ? <Note tone="warn">{t("status.storage")}</Note> : null}
    {conflict ? <Note tone="warn"><p>{t("conflict.text")}</p><div className="mt-s3 flex gap-s3">
      <Button small onClick={() => { choose("server"); }}>{t("conflict.server")}</Button>
      <Button small onClick={() => { choose("local"); }}>{t("conflict.local")}</Button>
    </div></Note> : null}
  </header>;
}
