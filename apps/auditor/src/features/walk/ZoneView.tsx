import { useState } from "react";
import { matchesQuery, pointsInZone } from "../../domain/catalogue";
import { checklistAnswer } from "../../domain/focus";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Button, Card, H1, Sub } from "../../shared/ui";
import { useNav } from "../../shared/useNav";
import { PointRow } from "./PointRow";
import { RecordCard } from "./RecordCard";
import { FocusChecks } from "./FocusChecks";
import { nativeAction } from "../../shared/miniHost";

/** Зона: в чек-листе — её пункты с поиском, в свободном режиме — наблюдения этой зоны. */
export function ZoneView({ zone }: { zone: string }) {
  const { t, lang } = useI18n();
  const { state, index, focus, ctrl, notify } = useSession();
  const nav = useNav();
  const [query, setQuery] = useState("");
  const [unansweredOnly, setUnansweredOnly] = useState(true);
  const run = state.run;
  if (!run) return null;
  const title = index.catalogue.zones[zone] ?? zone;
  const position = index.zoneIds.indexOf(zone);
  const previous = index.zoneIds[position - 1];
  const next = index.zoneIds[position + 1];
  const measurements = () => { void ctrl.flush().then(() => nativeAction("measurements:" + encodeURIComponent(zone))).catch((error: unknown) => { notify(error instanceof Error ? error.message : t("error.generic")); }); };
  const back = (
    <div className="flex items-center justify-between gap-s3"><Button small onClick={nav.closeZone} data-testid="zone-back">
      {t("zone.back")}
    </Button><div className="flex gap-s3"><Button small disabled={!previous} aria-label={t("zone.previous")} onClick={() => { if (previous) nav.openZone(previous); }}>‹</Button><Button small disabled={!next} aria-label={t("zone.next")} onClick={() => { if (next) nav.openZone(next); }}>›</Button></div></div>
  );

  if (run.mode === "normal") {
    const notes = run.records.filter((r) => r.zone === zone);
    return (
      <>
        {back}
        <div>
          <H1>{title}</H1>
          <Sub>{t("zone.subNormal")}</Sub>
        </div>
        <div className="flex flex-wrap gap-s3"><Button
          variant="primary"
          className="flex-1"
          data-testid="add-record"
          onClick={() => {
            nav.openEditor({});
          }}
        >
          {t("walk.add")}
        </Button><Button onClick={measurements}>{t("walk.measurements")}</Button></div>
        <FocusChecks zone={zone} compact />
        <Card>
          {notes.length ? (
            notes.map((r) => <RecordCard key={r.id} record={r} />)
          ) : (
            <p className="p-s7 text-ink-2">{t("zone.empty")}</p>
          )}
        </Card>
      </>
    );
  }

  const rows = pointsInZone(index, zone);
  const unanswered = rows.filter((p) => !checklistAnswer(run, p, focus));
  const visible = (unansweredOnly ? unanswered : rows).filter((p) => matchesQuery(p, query));
  const number = new Intl.NumberFormat(lang);
  return (
    <>
      {back}
      <div>
        <H1>{title}</H1>
        <Sub>{t("zone.subTrue")}</Sub>
      </div>
      <div className="flex flex-wrap gap-s3" role="group" aria-label={t("zone.filter")}>
        <Button small aria-pressed={unansweredOnly} variant={unansweredOnly ? "primary" : "default"} onClick={() => { setUnansweredOnly(true); }}>
          {t("zone.unanswered", { n: number.format(unanswered.length) })}
        </Button>
        <Button small aria-pressed={!unansweredOnly} variant={unansweredOnly ? "default" : "primary"} onClick={() => { setUnansweredOnly(false); }}>
          {t("zone.all", { n: number.format(rows.length) })}
        </Button>
      </div>
      <div>
        <label className="field-label" htmlFor="zone-search">
          {t("zone.search")}
        </label>
        <input
          id="zone-search"
          className="input"
          type="search"
          placeholder={t("zone.searchPlaceholder")}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
          }}
        />
      </div>
      <Button className="self-start" onClick={measurements}>{t("walk.measurements")}</Button>
      <FocusChecks zone={zone} compact />
      <Card>
        {visible.length ? (
          visible.map((p) => <PointRow key={p.id} point={p} />)
        ) : (
          <p className="p-s7 text-ink-2" role="status">{t(unansweredOnly && !unanswered.length && !query.trim() ? "zone.complete" : "zone.noMatch")}</p>
        )}
      </Card>
    </>
  );
}
