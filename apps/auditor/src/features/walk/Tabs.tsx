import { unansweredKeyCodes } from "../../domain/run";
import { useI18n, type Key } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import type { WalkTab } from "../../shared/paths";
import { cx } from "../../shared/ui";
import { useNav } from "../../shared/useNav";

/** Три раздела обхода: зоны, внесённое, ключевые пункты (в свободном режиме — памятка). */
export function Tabs({ active }: { active: WalkTab }) {
  const { t } = useI18n();
  const { state, index } = useSession();
  const nav = useNav();
  const run = state.run;
  if (!run) return null;
  const isTrue = run.mode === "true";
  const keyCount = unansweredKeyCodes(index, run);

  const tabs: { id: WalkTab; label: string; badge?: number }[] = [
    { id: "walk", label: t(isTrue ? "tabs.walkTrue" : "tabs.walkNormal") },
    { id: "records", label: `${t("tabs.records")} ${run.records.length || ""}`.trim() },
  ];
  if (index.important.length > 0) tabs.push(isTrue
    ? { id: "important", label: t("tabs.keyTrue"), badge: keyCount }
    : { id: "important", label: t("tabs.keyNormal") });

  return (
    <nav aria-label={t("tabs.label")} className="flex shrink-0 gap-s3 border-b border-line px-s6 py-s4">
      {tabs.map((tab) => (
        <button
          key={tab.id}
          type="button"
          data-tab={tab.id}
          aria-current={tab.id === active ? "page" : undefined}
          onClick={() => {
            nav.openTab(tab.id);
          }}
          className={cx(
            "flex min-w-0 flex-1 items-center justify-center gap-s3 rounded-control px-s3 py-s5 text-dense font-medium",
            tab.id === active ? "bg-accent-soft text-accent" : "text-ink-2",
            tab.id === "important" && isTrue && keyCount > 0 && "text-err",
            tab.id === "important" && isTrue && keyCount > 0 && tab.id === active && "bg-err-soft",
          )}
        >
          {tab.label}
          {tab.badge !== undefined && tab.badge > 0 ? (
            <span
              className="inline-flex h-[19px] min-w-[19px] items-center justify-center rounded-full bg-err px-s3 text-micro text-surface"
              data-testid="key-badge"
            >
              {tab.badge}
            </span>
          ) : null}
        </button>
      ))}
    </nav>
  );
}

export type { Key };
