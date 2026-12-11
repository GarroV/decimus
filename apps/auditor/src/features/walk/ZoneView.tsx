import { useState } from "react";
import { matchesQuery, pointsInZone } from "../../domain/catalogue";
import { useI18n } from "../../i18n";
import { useSession } from "../../session/SessionProvider";
import { Button, Card, H1, Sub } from "../../shared/ui";
import { useNav } from "../../shared/useNav";
import { PointRow } from "./PointRow";
import { RecordCard } from "./RecordCard";

/** Зона: в чек-листе — её пункты с поиском, в свободном режиме — наблюдения этой зоны. */
export function ZoneView({ zone }: { zone: string }) {
  const { t } = useI18n();
  const { state, index } = useSession();
  const nav = useNav();
  const [query, setQuery] = useState("");
  const run = state.run;
  if (!run) return null;
  const title = index.catalogue.zones[zone] ?? zone;
  const back = (
    <Button small variant="ghost" onClick={nav.closeZone} data-testid="zone-back">
      {t("zone.back")}
    </Button>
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
        <Button
          variant="primary"
          wide
          data-testid="add-record"
          onClick={() => {
            nav.openEditor({});
          }}
        >
          {t("walk.add")}
        </Button>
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
  const visible = rows.filter((p) => matchesQuery(p, query));
  return (
    <>
      {back}
      <div>
        <H1>{title}</H1>
        <Sub>{t("zone.subTrue")}</Sub>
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
      <Card>
        {visible.length ? (
          visible.map((p) => <PointRow key={p.id} point={p} />)
        ) : (
          <p className="p-s7 text-ink-2">{t("zone.noMatch")}</p>
        )}
      </Card>
    </>
  );
}
