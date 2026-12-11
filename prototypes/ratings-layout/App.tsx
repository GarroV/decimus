import { useEffect, useState, type ReactNode } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import brandMark from "../../src/web/static/mark-small.svg";
import {
  countrySeries,
  scopedCounts,
  countries,
  countryName,
  countryRows,
  issues,
  number,
  periods,
  previous,
  rsDates,
  rsScores,
  sampleSummary,
  scopeUnits,
  sections,
  units,
  weekDates,
  weekScores,
  type Metric,
  type Period,
  type Role,
  type Section,
  type Unit,
  type Variant,
} from "./data";
import {
  Delta,
  Empty,
  Icon,
  Modal,
  Panel,
  PrototypeSwitcher,
  Score,
  Sparkline,
} from "./components";

// Three structurally different layouts for the existing ratings pages. Synthetic,
// in-memory view data; no production API, scoring, permissions or persistence.
export function App() {
  const { section: rawSection } = useParams();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const section: Section = sections.some((s) => s.key === rawSection)
    ? (rawSection as Section)
    : "overview";
  const variant: Variant = ["A", "B", "C"].includes(params.get("variant") ?? "")
    ? (params.get("variant") as Variant)
    : "A";
  const role: Role = ["hq", "partner", "control"].includes(
    params.get("role") ?? "",
  )
    ? (params.get("role") as Role)
    : "hq";
  const period: Period = ["q4", "nov", "oct"].includes(
    params.get("period") ?? "",
  )
    ? (params.get("period") as Period)
    : "q4";
  const country =
    role === "partner"
      ? "RS"
      : countries.some((c) => c.code === params.get("country"))
        ? params.get("country")!
        : "all";
  const group = role === "partner" ? "all" : (params.get("group") ?? "all");
  const metric: Metric = params.get("kind") === "rs" ? "rs" : "rko";
  const query = params.get("q") ?? "";
  const week = params.get("week");
  const [mobileFilters, setMobileFilters] = useState(false);
  const [sourceOpen, setSourceOpen] = useState(false);
  const [evidence, setEvidence] = useState<Unit | null>(null);
  const [helpOpen, setHelpOpen] = useState(false);
  const [sort, setSort] = useState("asc");
  const [matrixMode, setMatrixMode] = useState("score");
  const [expand, setExpand] = useState<string | null>(null);
  const [tableView, setTableView] = useState("countries");
  const [onlyRisk, setOnlyRisk] = useState(false);
  const [platform, setPlatform] = useState("all");
  const allowedSections = sections.filter(
    (s) =>
      (role !== "partner" || s.key !== "compare") &&
      (role !== "control" || s.key !== "inspections"),
  );
  const allowed = allowedSections.some((s) => s.key === section);
  const visibleCountries = countries.filter(
    (c) =>
      (role !== "partner" || c.code === "RS") &&
      (group === "all" || c.cluster === group || c.developer === group),
  );
  const scoped = scopeUnits(
    country,
    role,
    group === "CEE" || group === "CAUCASUS" ? group : "",
    group.startsWith("Девелопер") ? group : "",
  );
  const scopeRows = countryRows
    .filter(
      (r) =>
        visibleCountries.some((c) => c.code === r.code) &&
        (country === "all" || r.code === country),
    )
    .map((r) =>
      r.code === "MD" ? r : { ...r, ...sampleSummary[r.code][period] },
    );
  const countryTitle =
    country === "all"
      ? group === "all"
        ? "Все страны"
        : group
      : countryName(country);
  const base =
    country === "MD"
      ? null
      : sampleSummary[
          (country in sampleSummary
            ? country
            : "all") as keyof typeof sampleSummary
        ][period];
  const summary =
    country === "all" && (group === "CAUCASUS" || group === "Девелопер 2")
      ? { rs: 90.2, rko: 90, rsDelta: 0.4, rkoDelta: 0.8 }
      : country === "all" && (group === "CEE" || group === "Девелопер 1")
        ? sampleSummary.RS[period]
        : base;
  const counts =
    scopedCounts[
      country === "all"
        ? group === "Девелопер 1"
          ? "RS"
          : group === "Девелопер 2"
            ? "CAUCASUS"
            : group
        : country
    ] ?? scopedCounts.all;
  const title = sections.find((s) => s.key === section)!.title;
  const activeUnit = units.find(
    (u) => u.id === params.get("unit") && scoped.some((row) => row.id === u.id),
  );
  const deniedUnit = params.has("unit") && !activeUnit;
  const visibleUnits = scoped.filter(
    (u) =>
      (!query ||
        `${u.name} ${countryName(u.country)}`
          .toLowerCase()
          .includes(query.toLowerCase())) &&
      (!onlyRisk || ["n2", "l1"].includes(u.id)),
  );
  const riskUnits = scoped.filter((u) => ["n2", "l1"].includes(u.id));
  const currentMetric: Metric = section === "rs" ? "rs" : "rko";
  const selectedWeek =
    week !== null &&
    /^\d+$/.test(week) &&
    Number(week) < (section === "rs" ? rsDates.length : weekDates.length)
      ? Number(week)
      : null;
  const periodTitle =
    selectedWeek === null
      ? periods[period]
      : (section === "rs" ? rsDates : weekDates)[selectedWeek] + " · 2026";
  function patch(changes: Record<string, string | null>, replace = false) {
    setParams(
      (p) => {
        const n = new URLSearchParams(p);
        Object.entries(changes).forEach(([k, v]) =>
          v === null ? n.delete(k) : n.set(k, v),
        );
        return n;
      },
      { replace },
    );
  }
  function href(key: Section, changes: Record<string, string | null> = {}) {
    const n = new URLSearchParams(params);
    n.delete("unit");
    n.delete("week");
    n.delete("q");
    Object.entries(changes).forEach(([k, v]) =>
      v === null ? n.delete(k) : n.set(k, v),
    );
    return `/ratings/${key}?${n.toString()}`;
  }
  function goCountry(code: string) {
    patch({ country: code, unit: null, q: null });
    setOnlyRisk(false);
  }
  function unitButton(u: Unit) {
    return (
      <button
        className="text-link unit-link"
        onClick={() => patch({ unit: u.id })}
      >
        {u.name}
        <Icon name="chevron" size={13} />
      </button>
    );
  }
  useEffect(() => {
    document.title = `${title} · Decimus · Макет ${variant}`;
    setExpand(null);
  }, [section, variant]);
  useEffect(() => {
    function close(e: KeyboardEvent) {
      if (e.key === "Escape") setMobileFilters(false);
    }
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, []);

  function filters() {
    return (
      <div className="filters-inner">
        <label>
          <span>Период</span>
          <select
            aria-label="Период"
            value={period}
            onChange={(e) => patch({ period: e.target.value, week: null })}
          >
            {Object.entries(periods).map(([k, v]) => (
              <option value={k} key={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        {role !== "partner" && (
          <label>
            <span>Срез</span>
            <select
              aria-label="Срез"
              value={group}
              onChange={(e) =>
                patch({ group: e.target.value, country: null, unit: null })
              }
            >
              <option value="all">Весь IMF</option>
              <optgroup label="Кластеры">
                <option value="CEE">CEE</option>
                <option value="CAUCASUS">Кавказ</option>
              </optgroup>
              <optgroup label="Девелоперы">
                <option>Девелопер 1</option>
                <option>Девелопер 2</option>
              </optgroup>
            </select>
          </label>
        )}
        {variant !== "C" && (
          <label>
            <span>Страна</span>
            <select
              aria-label="Страна"
              value={country}
              onChange={(e) => goCountry(e.target.value)}
            >
              {role !== "partner" && <option value="all">Все страны</option>}
              {visibleCountries.map((c) => (
                <option key={c.code} value={c.code}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="filter-context">
          <span>{scoped.length} пиццерий в макете</span>
          <button className="text-link" onClick={() => setSourceOpen(true)}>
            Источники <Icon name="info" size={14} />
          </button>
        </div>
        <button
          className="filter-done button"
          onClick={() => setMobileFilters(false)}
        >
          Показать
        </button>
      </div>
    );
  }
  function subnav() {
    return (
      <select
        className="section-select"
        aria-label="Раздел аналитики"
        value={section}
        onChange={(e) => navigate(href(e.target.value as Section))}
      >
        {["Главное", "Контроль качества", "Обратная связь", "Подробности"].map(
          (g) => (
            <optgroup key={g} label={g}>
              {allowedSections
                .filter((s) => s.group === g)
                .map((s) => (
                  <option value={s.key} key={s.key}>
                    {s.title}
                  </option>
                ))}
            </optgroup>
          ),
        )}
      </select>
    );
  }
  function ratingSummary(kind: Metric) {
    const isSingle = section === kind;
    const value =
      selectedWeek !== null && isSingle
        ? (kind === "rs" ? rsScores : (countrySeries[country] ?? weekScores))[
            selectedWeek
          ]
        : (summary?.[kind] ?? null);
    return (
      <div
        className={"rating-summary " + (isSingle ? "rating-summary-main" : "")}
      >
        {isSingle ? (
          <span className="summary-label muted">Средний результат</span>
        ) : (
          <Link className="summary-label" to={href(kind)}>
            {kind === "rs" ? "Стандарты · РС" : "Клиентский опыт · РКО"}
            <Icon name="chevron" size={15} />
          </Link>
        )}
        <div className="summary-value">
          <Score value={value} />
          {selectedWeek === null && (
            <Delta
              value={summary?.[kind === "rs" ? "rsDelta" : "rkoDelta"] ?? null}
            />
          )}
          <span className="muted">из 100</span>
        </div>
        <p>
          {selectedWeek === null
            ? `Изменение к ${previous[period]}`
            : "Выбрано окно источника. Сводка по странам ниже."}
        </p>
      </div>
    );
  }
  function countryTable() {
    return (
      <div className="table-scroll">
        <table>
          <caption className="sr-only">
            Оценки стран за выбранный период
          </caption>
          <thead>
            <tr>
              <th>Страна</th>
              <th>РС</th>
              <th>Изменение</th>
              <th>РКО</th>
              <th>Изменение</th>
              <th>С оценкой</th>
            </tr>
          </thead>
          <tbody>
            {scopeRows.map((r) => (
              <tr key={r.code}>
                <th>
                  <button
                    className="text-link"
                    onClick={() => goCountry(r.code)}
                  >
                    {countryName(r.code)}
                  </button>
                </th>
                <td>
                  <Score value={r.rs} />
                </td>
                <td>
                  <Delta value={r.rsDelta} />
                </td>
                <td>
                  <Score value={r.rko} />
                </td>
                <td>
                  <Delta value={r.rkoDelta} />
                </td>
                <td>{r.count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  function searchBox() {
    return (
      <label className="search-field">
        <Icon name="search" size={16} />
        <input
          aria-label="Найти пиццерию"
          placeholder="Найти пиццерию"
          value={query}
          onChange={(e) => patch({ q: e.target.value || null }, true)}
        />
      </label>
    );
  }
  function unitTable(full = false, rows = visibleUnits) {
    const sorted = [...rows].sort((a, b) =>
      sort === "name"
        ? a.name.localeCompare(b.name)
        : sort === "desc"
          ? b[currentMetric] - a[currentMetric]
          : a[currentMetric] - b[currentMetric],
    );
    return (
      <>
        {rows.length === 0 ? (
          <Empty title="Пиццерии не найдены">
            <button
              className="text-link"
              onClick={() => {
                patch({ q: null });
                setOnlyRisk(false);
              }}
            >
              Сбросить поиск
            </button>
          </Empty>
        ) : (
          <div className="table-scroll">
            <table className={full ? "wide-table" : ""}>
              <thead>
                <tr>
                  <th>Пиццерия</th>
                  {country === "all" && <th>Страна</th>}
                  {(full || section !== "rko") && <th>РС</th>}
                  {(full || section !== "rs") && <th>РКО</th>}
                  <th>
                    Изменение {currentMetric === "rs" ? "РС" : "РКО"}
                    <small>к {previous[period]}</small>
                  </th>
                  {full && (
                    <>
                      <th>
                        Google<small>из 5</small>
                      </th>
                      <th>
                        Wolt<small>из 10</small>
                      </th>
                      <th>
                        Glovo<small>%</small>
                      </th>
                    </>
                  )}
                  <th>Критические</th>
                  <th>
                    <span className="sr-only">Подробности</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {sorted.map((u) => (
                  <tr key={u.id}>
                    <th>
                      {unitButton(u)}
                      {["n2", "l1"].includes(u.id) && (
                        <small className="negative">В зоне риска</small>
                      )}
                    </th>
                    {country === "all" && (
                      <td className="muted">{countryName(u.country)}</td>
                    )}
                    {(full || section !== "rko") && (
                      <td>
                        <Score value={u.rs} />
                      </td>
                    )}
                    {(full || section !== "rs") && (
                      <td>
                        <Score value={u.rko} />
                      </td>
                    )}
                    <td>
                      <Delta
                        value={
                          u[currentMetric === "rs" ? "rsDelta" : "rkoDelta"]
                        }
                      />
                    </td>
                    {full && (
                      <>
                        <td>{number(u.google)}</td>
                        <td>{number(u.wolt)}</td>
                        <td>{number(u.glovo, 0)}%</td>
                      </>
                    )}
                    <td>
                      {u.hard > 0 ? (
                        <Link
                          className="critical-link"
                          to={href("violations", {
                            unit: null,
                            kind: currentMetric,
                            country: u.country,
                            criterion: "hard",
                          })}
                        >
                          {u.hard} случай
                        </Link>
                      ) : (
                        <span className="muted">0</span>
                      )}
                    </td>
                    <td>
                      <button
                        className="icon-button"
                        aria-label={`Открыть ${u.name}`}
                        onClick={() => patch({ unit: u.id })}
                      >
                        <Icon name="chevron" size={15} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </>
    );
  }
  function riskList() {
    return riskUnits.length ? (
      <div className="risk-list">
        {riskUnits.map((u) => (
          <article key={u.id}>
            <div>
              {unitButton(u)}
              <p>{countryName(u.country)}</p>
            </div>
            <div>
              <span className="risk-reason">РС и РКО ниже порога</span>
              <small>Три последовательных периода</small>
            </div>
            <div className="mini-pair">
              <span>
                РС <Score value={u.rs} />
              </span>
              <span>
                РКО <Score value={u.rko} />
              </span>
            </div>
            <Sparkline values={u.id === "n2" ? [85, 82, 83] : [77, 80, 78]} />
          </article>
        ))}
      </div>
    ) : (
      <Empty title="В этом срезе нет пиццерий в зоне риска">
        Выберите другую страну или период.
      </Empty>
    );
  }
  function overview() {
    return (
      <>
        <div className="overview-top">
          <div className="ratings-pair">
            {ratingSummary("rs")}
            {ratingSummary("rko")}
          </div>
          <div className="summary-side">
            <span>Пиццерий с оценкой</span>
            <strong>{scoped.length}</strong>
            <small>За выбранный период</small>
          </div>
        </div>
        <Panel
          title="На что обратить внимание"
          aside={
            <Link className="text-link" to={href("risk")}>
              Открыть зону риска <Icon name="chevron" size={14} />
            </Link>
          }
        >
          {riskList()}
        </Panel>
        <Panel
          title="Сравнение"
          aside={
            <div className="segmented">
              {["countries", "units"].map((k) => (
                <button
                  key={k}
                  aria-pressed={tableView === k}
                  onClick={() => setTableView(k)}
                >
                  {k === "countries" ? "Страны" : "Пиццерии"}
                </button>
              ))}
            </div>
          }
        >
          {tableView === "countries" ? countryTable() : unitTable()}
        </Panel>
      </>
    );
  }
  function source() {
    const kind = currentMetric,
      dates = kind === "rs" ? rsDates : weekDates,
      values =
        kind === "rs" ? rsScores : (countrySeries[country] ?? weekScores);
    const indices = dates
      .map((_, i) => i)
      .filter(
        (i) =>
          period === "q4" ||
          (kind === "rs"
            ? period === "nov"
              ? i === 2 || i === 3
              : i < 2
            : period === "nov"
              ? i >= 4 && i <= 9
              : i <= 4),
      );
    return (
      <>
        <div className="source-top">
          {ratingSummary(kind)}
          <div className="source-counts">
            <Link to={href("violations", { kind })}>
              <strong>{scoped.length ? counts[kind] : "—"}</strong>
              <span>Нарушений</span>
            </Link>
            <a href="#critical">
              <strong>
                {scoped.length
                  ? counts[kind === "rs" ? "rsHard" : "rkoHard"]
                  : "—"}
              </strong>
              <span>Критических</span>
            </a>
            <div>
              <strong>{scoped.length}</strong>
              <span>Пиццерий с оценкой</span>
            </div>
          </div>
        </div>
        <Panel
          title={
            kind === "rs"
              ? "Динамика по периодам РС"
              : "Динамика по неделям РКО"
          }
          aside={
            <details className="date-picker">
              <summary className="button">
                {selectedWeek !== null
                  ? dates[selectedWeek]
                  : "Выбрать " + (kind === "rs" ? "период" : "неделю")}{" "}
                <Icon name="down" size={14} />
              </summary>
              <div className="date-pop">
                <button
                  className="text-link"
                  onClick={(event) => {
                    patch({ week: null });
                    event.currentTarget.closest("details")?.removeAttribute("open");
                  }}
                >
                  Весь выбранный период
                </button>
                {indices.map((i) => (
                  <button
                    key={dates[i]}
                    aria-pressed={selectedWeek === i}
                    onClick={(event) => {
                      patch({ week: String(i) });
                      event.currentTarget.closest("details")?.removeAttribute("open");
                    }}
                  >
                    <span>{dates[i]}</span>
                    <strong>{number(values[i])}</strong>
                  </button>
                ))}
              </div>
            </details>
          }
        >
          <div className="chart-wrap">
            <Sparkline
              values={indices.map((i) => values[i])}
              large
              label={kind === "rs" ? "РС" : "РКО"}
            />
            <div className="chart-caption">
              <span>{dates[indices[0]]}</span>
              <span>2026 · шкала 0–100</span>
              <span>{dates[indices[indices.length - 1]]}</span>
            </div>
          </div>
          {selectedWeek !== null && (
            <p className="selected-period">
              Выбрано: {dates[selectedWeek]}{" "}
              <button
                className="text-link"
                onClick={() => patch({ week: null })}
              >
                Вернуться ко всему периоду
              </button>
            </p>
          )}
          <p className="section-note">
            {kind === "rs"
              ? "Даты периодов берём из источника."
              : "Неделя на стыке месяцев учитывается один раз."}{" "}
            Шкала графика 0–100.
          </p>
        </Panel>
        <Panel
          title={country === "all" ? "Страны и пиццерии" : "Пиццерии страны"}
          aside={
            <select
              aria-label="Сортировка"
              value={sort}
              onChange={(e) => setSort(e.target.value)}
            >
              <option value="asc">Сначала низкие оценки</option>
              <option value="desc">Сначала высокие оценки</option>
              <option value="name">По названию</option>
            </select>
          }
        >
          <div className="table-tools">
            {searchBox()}
            <span className="muted">{visibleUnits.length} пиццерий</span>
          </div>
          {unitTable()}
        </Panel>
        <div id="critical">
          <Panel
            title="Критические нарушения"
            aside={
              <Link
                className="text-link"
                to={href("violations", { kind, criterion: "hard" })}
              >
                Посмотреть случаи <Icon name="chevron" size={14} />
              </Link>
            }
          >
            <p className="section-note">
              Каждый случай открывается вместе с пиццерией, датой и источником.
              Отсутствие данных обозначается прочерком.
            </p>
            {riskList()}
          </Panel>
        </div>
      </>
    );
  }
  function matrix() {
    const dates =
      period === "nov"
        ? weekDates.slice(4, 9)
        : period === "oct"
          ? weekDates.slice(0, 5)
          : weekDates;
    return (
      <Panel
        title="РКО по неделям"
        aside={
          <select
            aria-label="Вид сводной таблицы"
            value={matrixMode}
            onChange={(e) => setMatrixMode(e.target.value)}
          >
            <option value="score">Качество общее</option>
            <option value="units">Качество по пиццериям</option>
            <option value="restaurant">Собираемость в ресторане</option>
            <option value="delivery">Собираемость в доставке</option>
          </select>
        }
      >
        <p className="section-note">
          {matrixMode === "restaurant" || matrixMode === "delivery"
            ? "Число отчётов за неделю. Ноль и отсутствие данных различаются."
            : "Нажмите на страну или оценку, чтобы продолжить разбор. Шкала от 0 до 100."}
        </p>
        <div className="table-scroll matrix-scroll">
          <table className="matrix-table">
            <thead>
              <tr>
                <th>{matrixMode === "units" ? "Пиццерия" : "Страна"}</th>
                {dates.map((d) => (
                  <th key={d}>{d}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(matrixMode === "units" ? visibleUnits : scopeRows).map(
                (r, i) => (
                  <tr key={"code" in r ? r.code : r.id}>
                    <th>
                      {"code" in r ? (
                        <button
                          className="text-link"
                          onClick={() => goCountry(r.code)}
                        >
                          {countryName(r.code)}
                        </button>
                      ) : (
                        unitButton(r)
                      )}
                    </th>
                    {dates.map((d, j) => {
                      const empty = "code" in r && r.code === "MD";
                      const val =
                        matrixMode === "restaurant" || matrixMode === "delivery"
                          ? j === 2
                            ? 0
                            : 7
                          : "code" in r
                            ? r.rko
                            : r.rko;
                      return (
                        <td
                          key={d}
                          className={
                            empty ? "" : val === 0 ? "heat-zero" : "heat"
                          }
                        >
                          <button
                            disabled={empty}
                            onClick={() =>
                              navigate(
                                href("rko", {
                                  country: "code" in r ? r.code : r.country,
                                  week: String(j),
                                }),
                              )
                            }
                            aria-label={`${"code" in r ? countryName(r.code) : r.name}, ${d}, ${empty ? "нет данных" : number(val)}`}
                          >
                            {empty
                              ? "—"
                              : number(
                                  val,
                                  matrixMode === "restaurant" ||
                                    matrixMode === "delivery"
                                    ? 0
                                    : 1,
                                )}
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                ),
              )}
            </tbody>
          </table>
        </div>
        <p className="section-note">
          Закреплённая первая колонка; прокручивается таблица, а не страница.
          Числа в макете иллюстративные.
        </p>
      </Panel>
    );
  }
  function violations() {
    const kind = params.get("kind") === "rko" ? "rko" : "rs";
    const criterion = params.get("criterion");
    const rows =
      criterion === "hard" ? issues.filter((i) => i.level === "D3") : issues;
    return (
      <>
        <div className="inline-toolbar">
          <div className="segmented">
            {(["rs", "rko"] as Metric[]).map((k) => (
              <button
                key={k}
                aria-pressed={kind === k}
                onClick={() => patch({ kind: k, criterion: null })}
              >
                {k === "rs" ? "Стандарты · РС" : "Клиентский опыт · РКО"}
              </button>
            ))}
          </div>
          {criterion && (
            <button
              className="text-link"
              onClick={() => patch({ criterion: null })}
            >
              Все классы
            </button>
          )}
        </div>
        <Panel
          title={criterion ? "Критические нарушения" : "Частые нарушения"}
          aside={<span className="muted">Случаи, а не число проверок</span>}
        >
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Нарушение</th>
                  <th>Случаи</th>
                  <th>Пиццерий</th>
                  <th>Изменение</th>
                  <th>Разбор</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((i) => (
                  <tr key={i.id}>
                    <th>
                      <span className={"class-label " + i.level.toLowerCase()}>
                        {i.level}
                      </span>
                      {i.title}
                    </th>
                    <td>{scoped.length ? i[kind] : "—"}</td>
                    <td>{scoped.length || "—"}</td>
                    <td>
                      <Delta value={scoped.length ? i.change : null} reverse />
                    </td>
                    <td>
                      <button
                        className="text-link"
                        onClick={() => setExpand(expand === i.id ? null : i.id)}
                        aria-expanded={expand === i.id}
                      >
                        Случаи <Icon name="down" size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {expand && (
            <div className="expanded">
              <h3>{issues.find((i) => i.id === expand)?.title}</h3>
              <p>
                Показываем страны и пиццерии в выбранном охвате, затем дату
                исходной проверки.
              </p>
              {scoped.slice(0, 3).map((u) => (
                <div className="expanded-row" key={u.id}>
                  <span>{countryName(u.country)}</span>
                  {unitButton(u)}
                  <span>25.11.2026</span>
                  <button className="text-link" onClick={() => setEvidence(u)}>
                    Исходная проверка <Icon name="book" size={14} />
                  </button>
                </div>
              ))}
              {!scoped.length && <p>Нет случаев в этом срезе макета.</p>}
            </div>
          )}
        </Panel>
        <p className="section-note">
          Рост числа нарушений обозначается как ухудшение. «—» означает
          отсутствие данных, а не отсутствие нарушений.
        </p>
      </>
    );
  }
  function feedback() {
    const isMaps = section === "maps",
      isClients = section === "clients";
    return (
      <>
        {isClients ? (
          <Panel title="Клиентские оценки за полные месяцы">
            <div className="feedback-overview">
              <div>
                <span>Средняя оценка клиентов</span>
                <strong>
                  4,61 <small>из 5</small>
                </strong>
              </div>
              <div>
                <span>Оценок</span>
                <strong>1 240</strong>
              </div>
              <div>
                <span>Последний полный месяц</span>
                <strong>Ноябрь</strong>
              </div>
            </div>
            <p className="section-note">
              Текущий неполный месяц не подменяет завершённый. Здесь показан
              пример наполненного состояния.
            </p>
          </Panel>
        ) : (
          <div className="source-strip">
            {(isMaps
              ? [
                  ["Google", "4,54", "/5"],
                  ["Яндекс", "4,46", "/5"],
                ]
              : [
                  ["Wolt", "9,3", "/10"],
                  ["Glovo", "92,2", "%"],
                ]
            ).map(([name, val, scale]) => (
              <div key={name}>
                <span>{name}</span>
                <strong>
                  {val}
                  <small>{scale}</small>
                </strong>
              </div>
            ))}
            <button className="text-link" onClick={() => setSourceOpen(true)}>
              Дата и источник <Icon name="clock" size={14} />
            </button>
          </div>
        )}
        <Panel
          title={
            isClients
              ? "Оценки по пиццериям"
              : isMaps
                ? "Пиццерии на картах"
                : "Пиццерии на площадках"
          }
          aside={
            !isClients && (
              <select
                aria-label="Площадка"
                value={platform}
                onChange={(e) => setPlatform(e.target.value)}
              >
                <option value="all">Все площадки</option>
                {(isMaps ? ["Google", "Яндекс"] : ["Wolt", "Glovo"]).map(
                  (n) => (
                    <option key={n}>{n}</option>
                  ),
                )}
              </select>
            )
          }
        >
          <div className="table-tools">
            {searchBox()}
            <span className="muted">Оценки в исходной шкале</span>
          </div>
          <div className="feedback-list">
            {visibleUnits.map((u) => (
              <article key={u.id}>
                <div>
                  {unitButton(u)}
                  <small>{countryName(u.country)}</small>
                </div>
                <div className="feedback-values">
                  {isClients ? (
                    <span>
                      <b>4,6</b>
                      <small>из 5 · 155 оценок</small>
                    </span>
                  ) : isMaps ? (
                    <>
                      {(platform === "all" || platform === "Google") && (
                        <span>
                          <small>Google</small>
                          <b>
                            {number(u.google)} <small>/5</small>
                          </b>
                          <small>196 отзывов</small>
                        </span>
                      )}
                      {(platform === "all" || platform === "Яндекс") && (
                        <span>
                          <small>Яндекс</small>
                          <b>
                            {number(u.yandex)} <small>/5</small>
                          </b>
                          <small>92 отзыва</small>
                        </span>
                      )}
                    </>
                  ) : (
                    <>
                      {(platform === "all" || platform === "Wolt") && (
                        <span>
                          <small>Wolt</small>
                          <b>
                            {number(u.wolt)}
                            {u.wolt !== null && <small>/10</small>}
                          </b>
                          <small>
                            {u.wolt === null ? "Нет данных" : "10 декабря"}
                          </small>
                        </span>
                      )}
                      {(platform === "all" || platform === "Glovo") && (
                        <span>
                          <small>Glovo</small>
                          <b>
                            {number(u.glovo)}
                            <small>%</small>
                          </b>
                          <small>9 декабря</small>
                        </span>
                      )}
                    </>
                  )}
                </div>
              </article>
            ))}
            {!visibleUnits.length && (
              <Empty title="В этом срезе нет оценок">
                Попробуйте другой период или страну.
              </Empty>
            )}
          </div>
        </Panel>
        <p className="section-note">
          {isMaps
            ? "Оценки и отзывы показываются как факты, без тревожной окраски и сравнения Google с Яндексом."
            : isClients
              ? "Источник: месячные агрегаты Dodo IS."
              : "Wolt /10 и Glovo % не складываются в одну среднюю. Дата относится к наблюдению."}
        </p>
      </>
    );
  }
  function compare() {
    return (
      <Panel title="Девелоперы и страны">
        <p className="section-note">
          Этот экран доступен только УК. Страны раскрываются внутри своего
          девелопера.
        </p>
        {["Девелопер 1", "Девелопер 2", "Девелопер 3"].map((d) => (
          <details className="developer-row" key={d} open={d === "Девелопер 1"}>
            <summary>
              <strong>{d}</strong>
              <span>
                {visibleCountries
                  .filter((c) => c.developer === d)
                  .map((c) => c.name)
                  .join(", ") || "Нет стран в срезе"}
              </span>
              <Icon name="down" size={16} />
            </summary>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Страна</th>
                    <th>Пиццерий</th>
                    <th>РС</th>
                    <th>РКО</th>
                    <th>Изменение РКО</th>
                  </tr>
                </thead>
                <tbody>
                  {scopeRows
                    .filter(
                      (r) =>
                        countries.find((c) => c.code === r.code)?.developer ===
                        d,
                    )
                    .map((r) => (
                      <tr key={r.code}>
                        <th>
                          <button
                            className="text-link"
                            onClick={() => goCountry(r.code)}
                          >
                            {countryName(r.code)}
                          </button>
                        </th>
                        <td>{r.count}</td>
                        <td>
                          <Score value={r.rs} />
                        </td>
                        <td>
                          <Score value={r.rko} />
                        </td>
                        <td>
                          <Delta value={r.rkoDelta} />
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </details>
        ))}
      </Panel>
    );
  }
  function inspections() {
    return (
      <>
        <Panel
          title="Принятые проверки УК"
          aside={<span className="muted">Отдельный источник, не РС/РКО</span>}
        >
          <div className="feedback-overview">
            <div>
              <span>Принятых проверок</span>
              <strong>23</strong>
            </div>
            <div>
              <span>Средний результат</span>
              <strong>
                95,8 <small>%</small>
              </strong>
            </div>
          </div>
          <div className="chart-wrap">
            <Sparkline
              large
              values={[97, 95, 96, 98, 94, 99, 96]}
              label="Результаты наших проверок"
            />
          </div>
        </Panel>
        <Panel title="Последние проверки">
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Пиццерия</th>
                  <th>Дата</th>
                  <th>Результат</th>
                  <th>Статус</th>
                </tr>
              </thead>
              <tbody>
                {scoped.slice(0, 4).map((u, i) => (
                  <tr key={u.id}>
                    <th>{unitButton(u)}</th>
                    <td>{10 - i}.12.2026</td>
                    <td>{99 - i},0%</td>
                    <td>
                      <span className="quiet-label">Принята</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      </>
    );
  }
  function workingTable() {
    return (
      <>
        <div className="workbench-summary">
          <div>
            <span>РС</span>
            <Score value={summary?.rs ?? null} />
            <Delta value={summary?.rsDelta ?? null} />
          </div>
          <div>
            <span>РКО</span>
            <Score value={summary?.rko ?? null} />
            <Delta value={summary?.rkoDelta ?? null} />
          </div>
          <span>{scoped.length} пиццерий</span>
        </div>
        <Panel
          title="Все показатели рядом"
          aside={
            <button className="text-link" onClick={() => setHelpOpen(true)}>
              Что сравниваем <Icon name="info" size={14} />
            </button>
          }
        >
          <div className="table-tools">
            {searchBox()}
            <label className="check">
              <input
                type="checkbox"
                checked={onlyRisk}
                onChange={(e) => setOnlyRisk(e.target.checked)}
              />
              Только зона риска
            </label>
            <select
              value={sort}
              aria-label="Сортировка таблицы"
              onChange={(e) => setSort(e.target.value)}
            >
              <option value="asc">Оценка: по возрастанию</option>
              <option value="desc">Оценка: по убыванию</option>
              <option value="name">По названию</option>
            </select>
          </div>
          {unitTable(true)}
        </Panel>
        <p className="section-note">
          Вариант для регулярной работы с цифрами. Подробности — в панели
          строки; шкалы источников подписаны в заголовках.
        </p>
      </>
    );
  }
  function content(): ReactNode {
    if (!allowed)
      return (
        <Empty title="Раздел недоступен для выбранной роли макета">
          <Link className="text-link" to={href("overview")}>
            Открыть обзор
          </Link>
        </Empty>
      );
    if (!scoped.length && country === "MD")
      return (
        <Empty title="За выбранный период нет данных по Молдове">
          <p>Отсутствие данных не означает нулевой результат.</p>
          <button className="text-link" onClick={() => goCountry("all")}>
            Вернуться ко всем странам
          </button>
        </Empty>
      );
    if (variant === "B" && section === "overview") return workingTable();
    if (section === "overview") return overview();
    if (section === "rs" || section === "rko") return source();
    if (section === "matrix") return matrix();
    if (section === "risk")
      return (
        <>
          <Panel
            title="Причины попадания в зону риска"
            aside={
              <span className="count-label">{riskUnits.length} пиццерии</span>
            }
          >
            {riskList()}
          </Panel>
          <Panel title="Подробности пиццерий">
            {unitTable(true, riskUnits)}
          </Panel>
        </>
      );
    if (section === "violations") return violations();
    if (section === "compare") return compare();
    if (section === "inspections") return inspections();
    return feedback();
  }
  function csv() {
    const rows = [
      ["Макет. Вымышленные данные", countryTitle, periods[period]],
      ["Пиццерия", "Страна", "РС", "РКО"],
      ...visibleUnits.map((u) => [
        u.name,
        countryName(u.country),
        String(u.rs),
        String(u.rko),
      ]),
    ];
    const blob = new Blob(
      [
        "\ufeff" +
          rows
            .map((r) =>
              r.map((v) => '"' + v.replaceAll('"', '""') + '"').join(";"),
            )
            .join("\n"),
      ],
      { type: "text/csv;charset=utf-8" },
    );
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "decimus-prototype.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 500);
  }
  const groups = [
    "Главное",
    "Контроль качества",
    "Обратная связь",
    "Подробности",
  ];
  return (
    <>
      <div className="prototype-note">
        <span>
          <b>Макет аналитики</b> · вымышленные данные · изменения не сохраняются
        </span>
        <div>
          <label className="role-label">
            Роль в макете{" "}
            <select
              aria-label="Роль в макете"
              value={role}
              onChange={(e) => {
                patch({
                  role: e.target.value,
                  country: null,
                  unit: null,
                  group: null,
                });
              }}
            >
              <option value="hq">УК</option>
              <option value="partner">Партнёр Сербии</option>
              <option value="control">Контролинг</option>
            </select>
          </label>
          <button onClick={() => setHelpOpen(true)} className="text-link">
            Что изменено
          </button>
        </div>
      </div>
      <aside
        className={
          "app-sidebar " + (variant === "B" ? "app-sidebar-compact" : "")
        }
      >
        <div className="wordmark">
          <img className="brand-mark" src={brandMark} alt="" />
          <div>
            <strong>DECIMUS</strong>
            <small>
              DODO ·{" "}
              {role === "partner" ? "Партнёр Сербии" : "Управляющая компания"}
            </small>
          </div>
        </div>
        <nav aria-label="Приложение">
          <a
            href="https://decimus-demo.vasiliy-garro.workers.dev"
            target="_blank"
            rel="noreferrer"
          >
            <Icon name="home" />
            Открыть текущее демо
          </a>
          <div className="app-current">
            <Icon name="chart" />
            Аналитика
          </div>
          {variant === "A" ? (
            groups.map((g) => (
              <div className="nav-group" key={g}>
                <span>{g}</span>
                {allowedSections
                  .filter((s) => s.group === g)
                  .map((s) => (
                    <Link
                      key={s.key}
                      to={href(s.key)}
                      aria-current={section === s.key ? "page" : undefined}
                    >
                      {s.title}
                    </Link>
                  ))}
              </div>
            ))
          ) : (
            <div className="sidebar-explainer">
              <p>
                {variant === "B"
                  ? "Сначала таблица, затем подробности выбранной строки."
                  : "Сначала страна, затем все её источники в одном контексте."}
              </p>
            </div>
          )}
        </nav>
        <div className="sidebar-footer">
          <span className="avatar">Д</span>
          <div>
            <strong>
              {role === "partner" ? "Партнёр Сербии" : "Аналитик УК"}
            </strong>
            <small>Пример пользователя</small>
          </div>
        </div>
      </aside>
      <div className={"app-main layout-" + variant}>
        <header className="page-header">
          <div>
            <div className="breadcrumbs">
              Аналитика <span>/</span>{" "}
              {variant === "C"
                ? countryTitle
                : sections.find((s) => s.key === section)?.group}
            </div>
            <h1>
              {variant === "C" ? countryTitle : title}
              <button
                className="icon-button"
                onClick={() => setHelpOpen(true)}
                aria-label="О разделе"
              >
                <Icon name="info" size={18} />
              </button>
            </h1>
          </div>
          <div className="header-actions">
            {["overview", "rs", "rko"].includes(section) && (
              <button className="button" onClick={csv} aria-label="CSV макета">
                <Icon name="download" size={16} />
                CSV макета
              </button>
            )}
          </div>
        </header>
        <div className="mobile-context">
          <span>
            {countryTitle} · {periods[period]}
          </span>
          <button
            className="icon-button"
            onClick={() => setMobileFilters(!mobileFilters)}
            aria-label="Открыть фильтры"
            aria-expanded={mobileFilters}
          >
            <Icon name="filter" />
          </button>
        </div>
        <div className={"filters " + (mobileFilters ? "is-open" : "")}>
          {filters()}
        </div>
        {variant === "A" ? (
          <div className="mobile-subnav">{subnav()}</div>
        ) : (
          <div className="workspace-nav">{subnav()}</div>
        )}
        {variant === "C" ? (
          <div className="country-workspace">
            <aside className="country-rail">
              <h2>Страны</h2>
              <button
                aria-pressed={country === "all"}
                onClick={() => goCountry("all")}
              >
                Все страны <span>{visibleCountries.length}</span>
              </button>
              {visibleCountries.map((c) => (
                <button
                  key={c.code}
                  aria-pressed={country === c.code}
                  onClick={() => goCountry(c.code)}
                >
                  <span>
                    {c.name}
                    <small>
                      {scopeRows.find((r) => r.code === c.code)?.count ??
                        countryRows.find((r) => r.code === c.code)?.count ??
                        0}{" "}
                      с оценкой
                    </small>
                  </span>
                  <Icon name="chevron" size={14} />
                </button>
              ))}
            </aside>
            <div className="country-content">
              <div className="country-mobile">
                <label>
                  Страна{" "}
                  <select
                    aria-label="Страна кабинета"
                    value={country}
                    onChange={(e) => goCountry(e.target.value)}
                  >
                    {role !== "partner" && (
                      <option value="all">Все страны</option>
                    )}
                    {visibleCountries.map((c) => (
                      <option key={c.code} value={c.code}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="content-caption">
                <h2>{title}</h2>
                <span>{periodTitle}</span>
              </div>
              {content()}
            </div>
          </div>
        ) : (
          <>
            <div className="content-caption">
              <span>
                {countryTitle} · {periodTitle}
              </span>
              {selectedWeek !== null && (
                <button
                  className="text-link"
                  onClick={() => patch({ week: null })}
                >
                  Весь период
                </button>
              )}
            </div>
            {content()}
          </>
        )}
        <footer className="page-foot">
          Макет показывает компоновку и переходы. Настоящие данные, расчёты и
          права остаются на сервере Decimus.
        </footer>
      </div>
      <Modal
        title={activeUnit?.name ?? "Пиццерия недоступна"}
        open={!!activeUnit || deniedUnit}
        onClose={() => patch({ unit: null })}
      >
        {activeUnit ? (
          <>
            <p className="muted">
              {countryName(activeUnit.country)} · {periods[period]}
            </p>
            <div className="unit-summary">
              <div>
                <span>РС</span>
                <Score value={activeUnit.rs} />
                <Delta value={activeUnit.rsDelta} />
              </div>
              <div>
                <span>РКО</span>
                <Score value={activeUnit.rko} />
                <Delta value={activeUnit.rkoDelta} />
              </div>
            </div>
            <Panel title="Динамика">
              <Sparkline
                large
                values={[84, 86, activeUnit.rko]}
                label="РКО пиццерии"
              />
            </Panel>
            <h3>Что требует разбора</h3>
            <p>
              {activeUnit.hard
                ? "Есть критическое нарушение. Начните с исходного случая."
                : "Критических случаев в этом примере нет."}
            </p>
            <Link
              className="button button-primary"
              to={href("violations", {
                country: activeUnit.country,
                kind: metric,
              })}
            >
              Посмотреть нарушения страны <Icon name="arrow" size={15} />
            </Link>
            <hr />
            <h3>Обратная связь</h3>
            <dl className="facts">
              <div>
                <dt>Google</dt>
                <dd>{number(activeUnit.google)} /5</dd>
              </div>
              <div>
                <dt>Яндекс</dt>
                <dd>{number(activeUnit.yandex)} /5</dd>
              </div>
              <div>
                <dt>Wolt</dt>
                <dd>
                  {number(activeUnit.wolt)}
                  {activeUnit.wolt !== null && " /10"}
                </dd>
              </div>
              <div>
                <dt>Glovo</dt>
                <dd>{number(activeUnit.glovo)}%</dd>
              </div>
            </dl>
            <p className="section-note">
              Шкалы не приводятся к общей оценке. Даты наблюдений доступны в
              источнике.
            </p>
          </>
        ) : (
          <Empty title="Пиццерия вне выбранного среза">
            Закройте панель и выберите доступную пиццерию.
          </Empty>
        )}
      </Modal>
      <Modal
        title="Исходная проверка · пример"
        open={!!evidence}
        onClose={() => setEvidence(null)}
      >
        <p className="muted">
          {evidence?.name} · 25.11.2026 · {countryName(evidence?.country ?? "")}
        </p>
        <h3>
          {issues.find((i) => i.id === expand)?.title ??
            "Замечание из источника"}
        </h3>
        <p>
          В рабочем приложении здесь открывается исходная проверка, указанная
          источником. В макете показана только вымышленная запись для проверки
          перехода.
        </p>
        <p>
          Фотографий в этом наборе источника нет. Фото проверок Decimus вместо
          них не подставляются.
        </p>
      </Modal>
      <Modal
        title="Источники и даты"
        open={sourceOpen}
        onClose={() => setSourceOpen(false)}
      >
        <p>Иллюстративные даты для макета. Это не журнал production.</p>
        <dl className="facts">
          <div>
            <dt>РС / РКО</dt>
            <dd>Таблица контроля · 10.12.2026</dd>
          </div>
          <div>
            <dt>Оценки клиентов</dt>
            <dd>Dodo IS · ноябрь 2026</dd>
          </div>
          <div>
            <dt>Карты</dt>
            <dd>Pointer · 10.12.2026</dd>
          </div>
          <div>
            <dt>Wolt</dt>
            <dd>10.12.2026</dd>
          </div>
          <div>
            <dt>Glovo</dt>
            <dd>09.12.2026</dd>
          </div>
          <div>
            <dt>Наши проверки</dt>
            <dd>Принятые проверки Decimus</dd>
          </div>
        </dl>
        <p>
          Техническое состояние загрузок и настройка подключений остаются в
          администрировании.
        </p>
      </Modal>
      <Modal
        title="Как устроен этот макет"
        open={helpOpen}
        onClose={() => setHelpOpen(false)}
        wide
      >
        <p>
          Выберите один из трёх вариантов нижними стрелками. Период, страна и
          открытый раздел сохраняются при переключении.
        </p>
        <div className="proposal-options">
          <article>
            <b>A · Обзор → разбор</b>
            <p>
              Рекомендуемый путь для большинства: краткая сводка, проблемные
              точки, затем сравнение. Разделы сгруппированы по задаче.
            </p>
          </article>
          <article>
            <b>B · Рабочая таблица</b>
            <p>
              Для аналитика: несколько источников рядом, поиск, сортировка и
              панель пиццерии без ухода со страницы.
            </p>
          </article>
          <article>
            <b>C · Кабинет страны</b>
            <p>
              Для девелопера и партнёра: страна закреплена слева, её источники
              меняются вкладками внутри одного контекста.
            </p>
          </article>
        </div>
        <h3>Что сохраняем</h3>
        <p>
          Все 11 разделов, исходные шкалы, фактические окна РС/РКО, различие
          нуля и отсутствия данных, общий срез в адресе. Сравнение девелоперов
          видно только УК; контролингу не предлагаем наши проверки.
        </p>
        <h3>Что проверяем этим прототипом</h3>
        <p>
          Удобство компоновки и переходов. Данные вымышленные и местами
          сокращены; сервер, реальные выгрузки и проверка прав не подключены.
          Переключатель роли только иллюстрирует видимость меню. Перед
          реализацией нужны API-контракт и серверная приёмка.
        </p>
      </Modal>
      <PrototypeSwitcher variant={variant} />
    </>
  );
}
