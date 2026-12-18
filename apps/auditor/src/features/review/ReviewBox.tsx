import { useState } from "react";
import { matchesQuery } from "../../domain/catalogue";
import {
  setReviewConfirmed,
  setReviewItem,
  setReviewLevel,
  setReviewRepeat,
} from "../../domain/review";
import { hasValidAnalysis } from "../../domain/run";
import type { ObservationRecord } from "../../domain/schemas";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Label, Note } from "../../shared/ui";

/** Вычитка наблюдения: человек выбирает пункт и класс по критериям и подтверждает. */
export function ReviewBox({ record }: { record: ObservationRecord }) {
  const { t } = useI18n();
  const { method, state, index, ctrl } = useSession();
  const [query, setQuery] = useState("");
  const [zone, setZone] = useState<string | null>(null);
  const analysis = hasValidAnalysis(record) ? record.analysis : null;
  if (!analysis || !state.run) return null;
  const point = index.byId.get(analysis.item);
  const scope =
    point && method === "processes"
      ? state.run.records.filter((r) => r.analysis && index.byId.get(r.analysis.item)?.code === point.code)
      : [];
  const selectedZone = zone || point?.zone || analysis.zone || record.zone;
  const options = index.items.filter((p) => p.zone === selectedZone && (p.id === analysis.item || matchesQuery(p, query)));
  const levelOk = !!point && point.levels.includes(analysis.level);
  const id = record.id;

  return (
    <div className="mt-s6 rounded-control border border-accent-line bg-surface-2 p-s6" data-testid="review-box">
      <Label htmlFor={`review-zone-${id}`}>{t("review.zone")}</Label>
      <select id={`review-zone-${id}`} className="input" value={selectedZone} onChange={event => {
        const next = event.target.value;
        setZone(next);
        setQuery("");
        const match = index.items.find(p => p.zone === next && p.code === point?.code);
        ctrl.update(s => setReviewItem(s, index, id, match?.id ?? ""));
      }}><option value="">{t("record.noZone")}</option>{index.zoneIds.map(id => <option key={id} value={id}>{index.catalogue.zones[id]}</option>)}</select>
      <Label htmlFor={`find-${id}`}>{t("review.find")}</Label>
      <input
        id={`find-${id}`}
        className="input"
        type="search"
        placeholder={t("review.findPlaceholder")}
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
        }}
      />
      <Label htmlFor={`item-${id}`}>{t("review.item")}</Label>
      <select
        id={`item-${id}`}
        className="input"
        data-review="item"
        value={analysis.item}
        onChange={(e) => {
          const value = e.target.value;
          ctrl.update((s) => setReviewItem(s, index, id, value));
        }}
      >
        <option value="">{t("review.pickItem")}</option>
        {options.map((p) => (
          <option key={p.id} value={p.id}>
            {p.label || p.process} · {p.title}
          </option>
        ))}
      </select>
      {point ? <p className="mt-s3 text-meta text-ink-2">{point.title}</p> : null}
      {point ? (
        <details className="mt-s5 text-meta text-ink-2" open={!analysis.confirmed}>
          <summary className="cursor-pointer">{t("review.criteria")}</summary>
          <pre className="mt-s3 max-h-[220px] overflow-auto whitespace-pre-wrap rounded-control bg-surface-3 p-s5 font-sans text-meta">
            {point.criteria}
          </pre>
        </details>
      ) : null}
      {scope.length > 1 ? (
        <Note tone="warn" className="mt-s5">
          {t("review.scope", { n: scope.length })}
        </Note>
      ) : null}
      <Label htmlFor={`level-${id}`}>{t("review.level")}</Label>
      <select
        id={`level-${id}`}
        className="input"
        data-review="level"
        value={analysis.level}
        onChange={(e) => {
          const value = e.target.value;
          ctrl.update((s) => setReviewLevel(s, index, method, id, value));
        }}
      >
        <option value="">{t("review.pickLevel")}</option>
        {(point?.levels ?? []).map((level) => (
          <option key={level} value={level}>
            {level}
          </option>
        ))}
      </select>
      <label className="mt-s6 flex items-start gap-s4 text-meta">
        <input
          type="checkbox"
          className="mt-s1 accent-accent"
          data-review="confirm"
          checked={analysis.confirmed}
          disabled={!levelOk}
          onChange={(e) => {
            const checked = e.target.checked;
            ctrl.update((s) => setReviewConfirmed(s, id, checked));
          }}
        />
        {t("review.confirm")}
      </label>
      <label className="mt-s5 flex items-start gap-s4 text-meta">
        <input
          type="checkbox"
          className="mt-s1 accent-accent"
          data-review="repeat"
          checked={analysis.repeat ?? false}
          onChange={(e) => {
            const checked = e.target.checked;
            ctrl.update((s) => setReviewRepeat(s, id, checked));
          }}
        />
        {t("review.repeat")}
      </label>
    </div>
  );
}
