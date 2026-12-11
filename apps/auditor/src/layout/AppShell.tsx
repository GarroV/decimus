import type { ReactNode } from "react";
import { NavLink, useNavigate } from "react-router";
import { LANGS, useI18n } from "../i18n";
import { useSession } from "../session/SessionProvider";
import { Button, cx } from "../shared/ui";
import { PhoneFrame } from "./PhoneFrame";
import { InfoPanel, ScoringPanel } from "./SidePanels";
import markUrl from "../../../../src/web/static/mark-small.svg?url";

const METHOD_LINKS = [
  { to: "/current", label: "nav.current" },
  { to: "/processes", label: "nav.processes" },
] as const;

export function AppShell({ children }: { children: ReactNode }) {
  const { t, lang, setLang } = useI18n();
  const { state, ctrl, notify } = useSession();
  const navigate = useNavigate();

  const reset = () => {
    if (!state.run) return;
    if (!window.confirm(t("head.resetConfirm"))) return;
    ctrl.newInspection();
    void navigate(".", { replace: true });
  };

  return (
    <div className="min-h-svh bg-canvas">
      <header className="flex h-[53px] items-center justify-between gap-s8 border-b border-line bg-surface px-s7 min-[741px]:h-[66px] min-[741px]:px-s10">
        <div className="flex items-center gap-s5">
          <img src={markUrl} alt="" width={28} height={28} className="rounded-mark" />
          <span className="text-lead font-bold">{t("app.title")}</span>
          <span className="hidden text-meta text-ink-2 min-[741px]:inline">{t("app.subtitle")}</span>
        </div>
        <div className="flex items-center gap-s5">
          <div className="seg" role="group" aria-label={t("app.lang")}>
            {LANGS.map((code) => (
              <button
                key={code}
                type="button"
                className={code === lang ? "seg__current" : "seg__item"}
                aria-pressed={code === lang}
                onClick={() => {
                  setLang(code);
                }}
              >
                {code.toUpperCase()}
              </button>
            ))}
          </div>
          {state.run ? (
            <Button small variant="ghost" onClick={reset} data-testid="reset">
              {t("head.reset")}
            </Button>
          ) : null}
        </div>
      </header>

      <nav
        aria-label={t("nav.methods")}
        className="flex justify-center gap-s4 border-b border-line bg-surface p-s6"
      >
        {METHOD_LINKS.map(({ to, label }) => (
          <NavLink
            key={to}
            to={to}
            onClick={(event) => {
              event.preventDefault();
              ctrl
                .flush()
                .then(() => navigate(to))
                .catch((error: unknown) => {
                  notify(error instanceof Error ? error.message : t("error.generic"));
                });
            }}
            className={({ isActive }) =>
              cx(
                "rounded-control border border-line-control px-s7 py-s5 text-dense no-underline hover:no-underline",
                isActive && "bg-accent-soft font-semibold",
              )
            }
          >
            {t(label)}
          </NavLink>
        ))}
      </nav>

      <div className="mx-auto grid max-w-[1310px] grid-cols-[minmax(0,1fr)] justify-center gap-s10 min-[741px]:my-s9 min-[741px]:grid-cols-[240px_430px] min-[741px]:px-s8 min-[1151px]:grid-cols-[240px_430px_270px]">
        <InfoPanel />
        <PhoneFrame>{children}</PhoneFrame>
        <ScoringPanel />
      </div>
    </div>
  );
}
