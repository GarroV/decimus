import type { ReactNode } from "react";
import { useNavigate } from "react-router";
import { LANGS, useI18n } from "../i18n";
import { useSession } from "../session/SessionProvider";
import { standApi } from "../api/stand";
import { nativeAction, saveWorkingLanguage, technicalChecksAvailable } from "../shared/miniHost";
import { Button } from "../shared/ui";
import { PhoneFrame } from "./PhoneFrame";
import markUrl from "../../../../src/web/static/mark-small.svg?url";

export function AppShell({ children }: { children: ReactNode }) {
  const { t, lang, setLang } = useI18n();
  const { method, state, ctrl, notify } = useSession();
  const navigate = useNavigate();
  const error = (reason: unknown) => { notify(reason instanceof Error ? reason.message : t("error.generic")); };
  const open = (action: string) => { void ctrl.flush().then(() => nativeAction(action)).catch(error); };
  const cancel = () => {
    const run = state.run;
    if (!run || !window.confirm(t("head.cancelConfirm", {unit: run.meta.unit}))) return;
    void ctrl.flush().then(() => standApi.drop(method, run.id)).then(() => {
      ctrl.newInspection(); void navigate(".", {replace:true});
    }).catch(error);
  };
  return (
    <div className="flex h-dvh min-h-0 flex-col bg-surface">
      <header className="flex h-[46px] shrink-0 items-center justify-between gap-s3 border-b border-line pl-s4 pr-[146px]">
        <div className="flex min-w-0 items-center gap-s4">
          <img src={markUrl} alt="" width={24} height={24} className="rounded-mark" />
          <span className="hidden text-body font-bold min-[420px]:inline">{t("app.title")}</span>
        </div>
        <div className="flex items-center gap-s3">
          <select className="rounded-control border border-line bg-surface p-s3 text-meta" value={lang} aria-label={t("app.lang")}
            onChange={event => { const code = event.target.value; void ctrl.flush().then(() => saveWorkingLanguage(code)).then(() => { setLang(code); }).catch(error); }}>
            {LANGS.map(code => <option key={code} value={code}>{code.toUpperCase()}</option>)}
          </select>
          <details className="relative">
            <summary className="flex min-h-tap min-w-tap cursor-pointer items-center justify-center rounded-control border border-line-control bg-surface px-s3 text-body" aria-label={t("head.more")}>⋮</summary>
            <nav onClick={event => { if ((event.target as HTMLElement).closest("button")) event.currentTarget.parentElement?.removeAttribute("open"); }} className="fixed right-s4 top-[46px] z-50 flex w-[240px] max-w-[calc(100vw-24px)] flex-col gap-s3 rounded-control border border-line bg-surface p-s4 shadow-pop">
              {state.run && !state.run.saved ? <>
                <Button small onClick={() => { open("information"); }}>{t("head.information")}</Button>
                {technicalChecksAvailable() ? <Button small onClick={() => { open("technical"); }}>{t("head.technical")}</Button> : null}
                <Button small onClick={() => { open("measurements"); }}>{t("walk.measurements")}</Button>
                <Button small onClick={() => { open("extras"); }}>{t("head.extras")}</Button>
                <Button small variant="danger" onClick={cancel}>{t("head.cancel")}</Button>
              </> : null}
              <Button small onClick={() => { open("settings"); }}>{t("head.settings")}</Button>
            </nav>
          </details>
        </div>
      </header>
      <PhoneFrame>{children}</PhoneFrame>
    </div>
  );
}
