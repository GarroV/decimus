import type { Mode } from "../../domain/schemas";
import { useI18n } from "../../i18n";
import { cx } from "../../shared/ui";

/** Карточка способа обхода: радио-кнопка в виде крупной плитки. */
export function ModeCard({
  mode,
  selected,
  onSelect,
}: {
  mode: Mode;
  selected: boolean;
  onSelect: (mode: Mode) => void;
}) {
  const { t } = useI18n();
  return (
    <button
      type="button"
      aria-pressed={selected}
      data-mode={mode}
      onClick={() => {
        onSelect(mode);
      }}
      className={cx(
        "relative w-full rounded-block border p-s8 text-left",
        selected ? "border-accent bg-accent-soft" : "border-line-control bg-surface",
      )}
    >
      <span
        aria-hidden
        className={cx(
          "absolute right-s7 top-s8 size-[19px] rounded-full border",
          selected ? "border-[6px] border-accent" : "border-line-control",
        )}
      />
      <h2 className="text-title font-semibold">{t(mode === "true" ? "mode.true" : "mode.normal")}</h2>
      <p className="mt-s4 text-meta text-ink-2">
        {t(mode === "true" ? "mode.trueHint" : "mode.normalHint")}
      </p>
    </button>
  );
}
