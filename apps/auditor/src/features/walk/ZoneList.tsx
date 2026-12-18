import { pointsInZone } from "../../domain/catalogue";
import { checklistAnswer } from "../../domain/focus";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { useNav } from "../../shared/useNav";

/** Список зон: в чек-листе — «отвечено / всего», в свободном режиме — число наблюдений. */
export function ZoneList() {
  const { t, lang } = useI18n();
  const { state, index, focus } = useSession();
  const nav = useNav();
  const run = state.run;
  if (!run) return null;
  const isTrue = run.mode === "true";
  return (
    <div className="grid grid-cols-2 gap-s3 lg:grid-cols-3">
      {index.zoneIds.map(id => {
        const title = index.catalogue.zones[id];
        const rows = pointsInZone(index, id);
        const done = rows.filter((p) => checklistAnswer(run, p, focus)).length;
        const notes = run.records.filter((r) => (r.analysis?.zone ?? r.zone) === id).length;
        return (
          <button
            key={id}
            type="button"
            data-zone={id}
            onClick={() => {
              nav.openZone(id);
            }}
            className="flex w-full items-center justify-between gap-s3 rounded-control border border-line bg-surface px-s4 py-s5 text-left hover:bg-surface-2"
          >
            <span>
              <strong className="text-body font-semibold">{title}</strong>
              <small className="mt-s2 block text-meta text-ink-2">
                {t(isTrue ? "walk.zonePointsTrue" : "walk.zonePointsNormal", { n: isTrue ? rows.length : notes })}
              </small>
            </span>
            <span className="text-dense text-ink-2">
              {isTrue ? `${new Intl.NumberFormat(lang).format(done)}/${new Intl.NumberFormat(lang).format(rows.length)} ` : ""}›
            </span>
          </button>
        );
      })}
    </div>
  );
}
