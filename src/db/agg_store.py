"""Оценки в агрегаторах доставки в базе (схема `agg`, миграция 0050).

Запись — одним заходом на агрегатор: точки обновляются, оценки дня ложатся по
ключу (агрегатор, точка, дата), повтор в тот же день перезаписывает тот же
снимок. Отметку «не пиццерия» (`excluded_reason`) запись не трогает — она
ставится руками и переживает сбор, как у карт.

Реестр пиццерий (`agg.units`, миграция 0051, D424) — то, что бот прочитал из
публичного API Dodo: по нему видно, где какая пиццерия, и новые находятся сами.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

import psycopg
from psycopg.types.json import Jsonb

from .config import check_environment
from .errors import RatingsError
from .pool import connection
from .space import apply_space
from .timeouts import timed_connect


class UnitIn(Protocol):
    """Пиццерия из публичного API Dodo, как её пишет `save_units`. Описана здесь,
    а не взята из `src.ratings.maps_link`: db стоит ярусом ниже рейтингов и
    импортировать их не может (контракт слоёв в pyproject.toml)."""

    @property
    def dodo_id(self) -> str: ...
    @property
    def country(self) -> str: ...
    @property
    def name(self) -> str: ...
    @property
    def lat(self) -> float: ...
    @property
    def lng(self) -> float: ...
    @property
    def working(self) -> bool: ...


@dataclass(frozen=True)
class PointRow:
    aggregator: str
    point_key: str
    country_code: str
    name: str | None
    url: str | None
    lat: float | None
    lng: float | None
    dodo_id: str | None
    dodo_name: str | None
    link_distance_m: int | None
    extra: dict[str, object]


@dataclass(frozen=True)
class RatingRow:
    aggregator: str
    point_key: str
    on_date: date
    score: float
    scale: int
    votes: int | None
    votes_exact: bool
    is_open: bool | None


_UPSERT_POINT = """
insert into agg.points (aggregator, point_key, country_code, name, url, lat, lng,
                        dodo_id, dodo_name, link_distance_m, extra, seen_at)
values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
on conflict (aggregator, point_key) do update set
    country_code = excluded.country_code, name = excluded.name, url = excluded.url,
    lat = coalesce(excluded.lat, agg.points.lat), lng = coalesce(excluded.lng, agg.points.lng),
    -- Сбор без привязки (поиск не ответил, 429) не затирает прежнюю привязку (#2242).
    dodo_id = coalesce(excluded.dodo_id, agg.points.dodo_id),
    dodo_name = case when excluded.dodo_id is null then agg.points.dodo_name
                     else excluded.dodo_name end,
    link_distance_m = case when excluded.dodo_id is null then agg.points.link_distance_m
                           else excluded.link_distance_m end,
    extra = agg.points.extra || excluded.extra, seen_at = now()
"""

_UPSERT_RATING = """
insert into agg.ratings (aggregator, point_key, on_date, score, scale, votes, votes_exact, is_open)
values (%s, %s, %s, %s, %s, %s, %s, %s)
on conflict (aggregator, point_key, on_date) do update set
    score = excluded.score, scale = excluded.scale, votes = excluded.votes,
    votes_exact = excluded.votes_exact, is_open = excluded.is_open, loaded_at = now()
"""


def _fail(what: str, exc: psycopg.Error) -> RatingsError:
    return RatingsError(f"{what}: база отказала ({exc.__class__.__name__})")


def save(points: Sequence[PointRow], ratings: Sequence[RatingRow]) -> tuple[int, int]:
    """Записать точки и оценки; вернуть, сколько легло. Отказ базы — `RatingsError`."""
    try:
        with connection(check_environment().dsn) as conn, conn.transaction():
            with conn.cursor() as cur:
                cur.executemany(
                    _UPSERT_POINT,
                    [
                        (
                            p.aggregator,
                            p.point_key,
                            p.country_code,
                            p.name,
                            p.url,
                            p.lat,
                            p.lng,
                            p.dodo_id,
                            p.dodo_name,
                            p.link_distance_m,
                            Jsonb(p.extra),
                        )
                        for p in points
                    ],
                )
                cur.executemany(
                    _UPSERT_RATING,
                    [
                        (
                            r.aggregator,
                            r.point_key,
                            r.on_date,
                            r.score,
                            r.scale,
                            r.votes,
                            r.votes_exact,
                            r.is_open,
                        )
                        for r in ratings
                    ],
                )
    except psycopg.Error as exc:
        raise _fail("Оценки агрегаторов не легли", exc) from exc
    return len(points), len(ratings)


def log_load(
    aggregator: str, *, ok: bool, points: int = 0, ratings: int = 0, error: str | None = None
) -> None:
    """След сбора агрегатора в журнале."""
    try:
        with connection(check_environment().dsn) as conn:
            conn.execute(
                "insert into agg.loads (aggregator, outcome, points, ratings, error) "
                "values (%s, %s, %s, %s, %s)",
                (
                    aggregator,
                    "ok" if ok else "failed",
                    points,
                    ratings,
                    (error or "")[:500] or None,
                ),
            )
    except psycopg.Error as exc:
        raise _fail("Журнал сбора агрегаторов не записался", exc) from exc


def last_run() -> datetime | None:
    """Когда последний раз шёл сбор — удачный или нет (`None` — ни разу).
    Неудачный агрегатор пробуется снова на следующие сутки, а не каждый час:
    иначе один сломанный агрегатор гонял бы весь сбор по кругу."""
    try:
        with connection(check_environment().dsn) as conn:
            row = conn.execute("select max(at) from agg.loads").fetchone()
    except psycopg.Error as exc:
        raise _fail("Журнал сбора агрегаторов не прочитался", exc) from exc
    return row[0] if row else None


def last_ok_points(aggregator: str) -> int:
    """Сколько точек принёс последний удачный сбор агрегатора (0 — ни разу)."""
    try:
        with connection(check_environment().dsn) as conn:
            row = conn.execute(
                "select points from agg.loads where aggregator = %s and outcome = 'ok' "
                "order by at desc limit 1",
                (aggregator,),
            ).fetchone()
    except psycopg.Error as exc:
        raise _fail("Журнал сбора агрегаторов не прочитался", exc) from exc
    return int(row[0]) if row else 0


def known_points(aggregator: str, *, recent_first: bool = False) -> tuple[PointRow, ...]:
    """Точки из справочника; `recent_first` предпочитает недавно виденные карточки."""
    sql = """
        select aggregator, point_key, country_code, name, url, lat, lng, dodo_id, dodo_name,
               link_distance_m, extra
        from agg.points where aggregator = %s and excluded_reason is null
        order by case when %s then seen_at end desc, point_key
    """
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(sql, (aggregator, recent_first)).fetchall()
    except psycopg.Error as exc:
        raise _fail("Точки агрегатора не прочитались", exc) from exc
    return tuple(
        PointRow(
            str(r[0]),
            str(r[1]),
            str(r[2]),
            r[3],
            r[4],
            r[5],
            r[6],
            r[7],
            r[8],
            r[9],
            dict(r[10] or {}),
        )
        for r in rows
    )


@dataclass(frozen=True)
class LatestRating:
    country_code: str
    aggregator: str
    dodo_id: str
    score: float
    scale: int
    votes: int | None
    on_date: date


def latest(countries: Sequence[str], *, until: date | None = None) -> tuple[LatestRating, ...]:
    """Последняя оценка каждой привязанной к пиццерии точки по этим странам — на
    `until` включительно (не задан — на сегодня)."""
    if not countries:
        return ()
    sql = """
        select distinct on (r.aggregator, r.point_key)
               p.country_code, r.aggregator, p.dodo_id, r.score, r.scale, r.votes, r.on_date
        from agg.ratings r
        join agg.points p on p.aggregator = r.aggregator and p.point_key = r.point_key
        where p.country_code = any(%s) and p.dodo_id is not null and p.excluded_reason is null
          and (%s::date is null or r.on_date <= %s::date)
        order by r.aggregator, r.point_key, r.on_date desc
    """
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(sql, (list(countries), until, until)).fetchall()
    except psycopg.Error as exc:
        raise _fail("Оценки агрегаторов не прочитались", exc) from exc
    return tuple(
        LatestRating(
            str(r[0]),
            str(r[1]),
            str(r[2]),
            float(r[3]),
            int(r[4]),
            None if r[5] is None else int(r[5]),
            r[6],
        )
        for r in rows
    )


@dataclass(frozen=True)
class PointHistory:
    """Последние снимки одной точки, привязанной к пиццерии; новые первыми."""

    country_code: str
    aggregator: str
    dodo_id: str
    dodo_name: str
    scale: int
    scores: tuple[float, ...]


_RECENT_SQL = """
    select country_code, aggregator, point_key, dodo_id, dodo_name, scale, score
    from (
        select p.country_code, r.aggregator, r.point_key, p.dodo_id, p.dodo_name, r.scale, r.score,
               row_number() over (
                   partition by r.aggregator, r.point_key order by r.on_date desc
               ) as n
        from agg.ratings r
        join agg.points p on p.aggregator = r.aggregator and p.point_key = r.point_key
        where p.country_code = any(%s) and p.dodo_id is not null and p.excluded_reason is null
          and (%s::date is null or r.on_date <= %s::date)
    ) последние
    where n <= %s
    order by aggregator, point_key, n
"""


def recent(countries: Sequence[str], *, until: date | None, n: int) -> tuple[PointHistory, ...]:
    """Последние `n` снимков каждой привязанной точки по этим странам — на `until` включительно."""
    if not countries:
        return ()
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(_RECENT_SQL, (list(countries), until, until, n)).fetchall()
    except psycopg.Error as exc:
        raise _fail("История оценок агрегаторов не прочиталась", exc) from exc
    grouped: dict[tuple[str, str], list[tuple[object, ...]]] = {}
    for r in rows:
        grouped.setdefault((str(r[1]), str(r[2])), []).append(r)
    return tuple(
        PointHistory(
            str(g[0][0]),
            str(g[0][1]),
            str(g[0][3]),
            str(g[0][4] or ""),
            int(g[0][5]),  # type: ignore[call-overload]
            tuple(float(r[6]) for r in g),  # type: ignore[arg-type]
        )
        for g in grouped.values()
    )


@dataclass(frozen=True)
class LoadState:
    aggregator: str
    at: datetime
    outcome: str
    points: int
    error: str | None
    last_ok: datetime | None

    @property
    def complete(self) -> bool:
        """Сбор удался целиком: исход `ok` и без пометки об ошибках внутри (backlog#2269)."""
        return self.outcome == "ok" and not self.error


def load_states() -> tuple[LoadState, ...]:
    """Последний сбор каждого агрегатора и когда он последний раз удался."""
    sql = """
        select distinct on (l.aggregator) l.aggregator, l.at, l.outcome, l.points, l.error,
               (select max(o.at) from agg.loads o
                where o.aggregator = l.aggregator and o.outcome = 'ok')
        from agg.loads l
        order by l.aggregator, l.at desc
    """
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(sql).fetchall()
    except psycopg.Error as exc:
        raise _fail("Журнал сбора агрегаторов не прочитался", exc) from exc
    return tuple(LoadState(str(r[0]), r[1], str(r[2]), int(r[3]), r[4], r[5]) for r in rows)


@dataclass(frozen=True)
class UpdateRequest:
    """Заявка на обновление вне расписания (миграция 0053). `aggregators` — какие
    собрать; пусто — все, что бот собирает сам. `done_at is None` — в очереди."""

    id: int
    requested_at: datetime
    requested_by: str
    aggregators: tuple[str, ...]
    done_at: datetime | None
    outcome: str | None
    error: str | None


def _request(row: tuple[object, ...]) -> UpdateRequest:
    return UpdateRequest(
        int(row[0]),  # type: ignore[call-overload]
        row[1],  # type: ignore[arg-type]
        str(row[2]),
        tuple(str(a) for a in row[3] or ()),  # type: ignore[attr-defined]
        row[4],  # type: ignore[arg-type]
        None if row[5] is None else str(row[5]),
        None if row[6] is None else str(row[6]),
    )


#: Ключ замка сборщика (#788). Сбор держится на том, что сборщик ровно один;
#: замок делает это правилом базы, а не надеждой: второй процесс против той же
#: базы (перекрывшийся контейнер, ручной запуск модуля) сбор не начинает.
COLLECTOR_LOCK_KEY = 788_0001


@contextmanager
def collector_lock() -> Iterator[bool]:
    """Замок сборщика на время сбора: `True` — взят, `False` — сбор уже идёт.

    Рекомендательный замок сессии Postgres: держится, пока открыто соединение,
    и отпускается базой сам, если процесс умер посреди сбора.
    """
    try:
        conn = timed_connect(check_environment().dsn, batch=True, autocommit=True)
    except psycopg.Error as exc:
        raise _fail("Замок сборщика агрегаторов не взят", exc) from exc
    with conn:
        row = conn.execute("select pg_try_advisory_lock(%s)", (COLLECTOR_LOCK_KEY,)).fetchone()
        got = bool(row and row[0])
        try:
            yield got
        finally:
            if got:
                conn.execute("select pg_advisory_unlock(%s)", (COLLECTOR_LOCK_KEY,))


def open_request() -> UpdateRequest | None:
    """Заявка, которую бот ещё не выполнил (`None` — очередь пуста)."""
    sql = (
        "select id, requested_at, requested_by, aggregators, done_at, outcome, error "
        "from agg.requests where done_at is null"
    )
    try:
        with timed_connect(check_environment().dsn, batch=True) as conn:
            apply_space(conn)
            row = conn.execute(sql).fetchone()
    except psycopg.Error as exc:
        raise _fail("Заявки на обновление агрегаторов не прочитались", exc) from exc
    return _request(row) if row else None


def request_update(aggregators: Sequence[str], *, by: str) -> tuple[UpdateRequest, bool]:
    """Поставить заявку на обновление. Пока предыдущая не выполнена, второй не
    заводится: вернётся она сама и `False`. Заявка принята — вернётся она и `True`.
    `aggregators` пусто — все, что бот собирает сам."""
    sql = (
        "insert into agg.requests (requested_by, aggregators) values (%s, %s) "
        "on conflict do nothing "
        "returning id, requested_at, requested_by, aggregators, done_at, outcome, error"
    )
    try:
        with timed_connect(check_environment().dsn, batch=True) as conn:
            apply_space(conn)
            row = conn.execute(sql, (by, list(aggregators) or None)).fetchone()
    except psycopg.Error as exc:
        raise _fail("Заявка на обновление агрегаторов не легла", exc) from exc
    if row:
        return _request(row), True
    queued = open_request()
    if queued is None:  # выполнили между вставкой и чтением — просьба ушла впустую
        raise RatingsError(
            "Заявка на обновление агрегаторов не легла: очередь сменилась, повторите"
        )
    return queued, False


def finish_request(request_id: int, *, ok: bool, error: str | None = None) -> None:
    """Закрыть заявку исходом сбора; текст ошибки обрезается, как у журнала."""
    try:
        with timed_connect(check_environment().dsn, batch=True) as conn:
            apply_space(conn)
            conn.execute(
                "update agg.requests set done_at = now(), outcome = %s, error = %s "
                "where id = %s and done_at is null",
                ("ok" if ok else "failed", (error or "")[:500] or None, request_id),
            )
    except psycopg.Error as exc:
        raise _fail("Заявка на обновление агрегаторов не закрылась", exc) from exc


@dataclass(frozen=True)
class UnitRow:
    """Пиццерия из реестра. `first_seen is None` — была при первом заполнении."""

    dodo_id: str
    country: str
    name: str
    lat: float
    lng: float
    working: bool
    first_seen: date | None
    last_seen: date


_UPSERT_UNIT = """
insert into agg.units (dodo_id, country_code, name, lat, lng, working, first_seen, last_seen,
                       updated_at)
values (%s, %s, %s, %s, %s, %s, %s, %s, now())
on conflict (dodo_id) do update set
    country_code = excluded.country_code, name = excluded.name, lat = excluded.lat,
    lng = excluded.lng, working = excluded.working, last_seen = excluded.last_seen,
    updated_at = now()
"""


def save_units(units: Sequence[UnitIn], today: date) -> int:
    """Записать реестр пиццерий; вернуть, сколько строк пришло. Новая пиццерия
    получает `first_seen = today`; известная обновляется, а `first_seen` остаётся.
    Первое заполнение (таблица была пуста) пишет `first_seen = null`: иначе
    весь список был бы «новым». Пиццерия без страны отбрасывается."""
    unique = {u.dodo_id: u for u in units if len(u.country) == 2}
    try:
        with connection(check_environment().dsn) as conn, conn.transaction():
            baseline = conn.execute("select not exists (select 1 from agg.units)").fetchone()
            first = None if baseline and baseline[0] else today
            with conn.cursor() as cur:
                cur.executemany(
                    _UPSERT_UNIT,
                    [
                        (u.dodo_id, u.country, u.name, u.lat, u.lng, u.working, first, today)
                        for u in unique.values()
                    ],
                )
    except psycopg.Error as exc:
        raise _fail("Реестр пиццерий не лёг", exc) from exc
    return len(unique)


#: Тестовая пиццерия в публичном API Dodo (`TEST-1`): рабочей не считается.
TEST_UNIT_PATTERN = r"TEST-\d+"
_TEST_UNIT = re.compile(TEST_UNIT_PATTERN, re.IGNORECASE)


def is_test_unit(name: str) -> bool:
    """Имя тестовой пиццерии: `TEST-<число>` целиком, без учёта регистра."""
    return _TEST_UNIT.fullmatch(name.strip()) is not None


def units(countries: Sequence[str] | None = None) -> tuple[UnitRow, ...]:
    """Реестр пиццерий — все или по странам, по стране и имени. Тестовые
    пиццерии (`is_test_unit`) не отдаются: это единственная точка чтения реестра
    для охвата, экрана «Качество» и счётчиков, поэтому отсев живёт здесь (D700)."""
    sql = """
        select dodo_id, country_code, name, lat, lng, working, first_seen, last_seen
        from agg.units where (%s::text[] is null or country_code = any(%s))
        order by country_code, name, dodo_id
    """
    wanted = None if countries is None else list(countries)
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(sql, (wanted, wanted)).fetchall()
    except psycopg.Error as exc:
        raise _fail("Реестр пиццерий не прочитался", exc) from exc
    return tuple(
        UnitRow(str(r[0]), str(r[1]), str(r[2]), float(r[3]), float(r[4]), bool(r[5]), r[6], r[7])
        for r in rows
        if not is_test_unit(str(r[2]))
    )


def imf_countries() -> tuple[str, ...]:
    """Коды стран IMF из справочника рейтингов — где искать пиццерии Dodo."""
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(
                "select code from ratings.countries where is_imf order by code"
            ).fetchall()
    except psycopg.Error as exc:
        raise _fail("Страны IMF не прочитались", exc) from exc
    return tuple(str(r[0]) for r in rows)


def point_keys(aggregator: str) -> frozenset[str]:
    """Все ключи точек агрегатора, в том числе отмеченные «не пиццерия»."""
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(
                "select point_key from agg.points where aggregator = %s", (aggregator,)
            ).fetchall()
    except psycopg.Error as exc:
        raise _fail("Точки агрегатора не прочитались", exc) from exc
    return frozenset(str(r[0]) for r in rows)


@dataclass(frozen=True)
class CoverageRow:
    """Точка агрегатора, привязанная к пиццерии, и её последняя оценка (если была)."""

    aggregator: str
    dodo_id: str
    country_code: str
    score: float | None
    scale: int | None
    on_date: date | None


def coverage() -> tuple[CoverageRow, ...]:
    """Привязанные точки всех агрегаторов с последней оценкой каждой. Пиццерия,
    у которой на агрегаторе несколько точек, представлена свежайшей по дате."""
    sql = """
        select distinct on (p.aggregator, p.dodo_id)
               p.aggregator, p.dodo_id, p.country_code, r.score, r.scale, r.on_date
        from agg.points p
        left join lateral (
            select score, scale, on_date from agg.ratings
            where aggregator = p.aggregator and point_key = p.point_key
            order by on_date desc limit 1
        ) r on true
        where p.dodo_id is not null and p.excluded_reason is null
        order by p.aggregator, p.dodo_id, r.on_date desc nulls last
    """
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(sql).fetchall()
    except psycopg.Error as exc:
        raise _fail("Охват агрегаторов не прочитался", exc) from exc
    return tuple(
        CoverageRow(
            str(r[0]),
            str(r[1]),
            str(r[2]),
            None if r[3] is None else float(r[3]),
            None if r[4] is None else int(r[4]),
            r[5],
        )
        for r in rows
    )


def point_countries(aggregator: str) -> frozenset[str]:
    """Страны, где у агрегатора есть точки в справочнике."""
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(
                "select distinct country_code from agg.points "
                "where aggregator = %s and excluded_reason is null",
                (aggregator,),
            ).fetchall()
    except psycopg.Error as exc:
        raise _fail("Страны агрегатора не прочитались", exc) from exc
    return frozenset(str(r[0]) for r in rows)


@dataclass(frozen=True)
class UnmatchedCount:
    """Непривязанные точки и явно исключённые: отдельные счётчики, без адресов."""

    country: str
    aggregator: str
    unmatched: int
    excluded: int


def unmatched_counts() -> tuple[UnmatchedCount, ...]:
    """Один групповой запрос по всем странам; исключённые не считаются пропущенными."""
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(
                "select country_code,aggregator,"
                "count(*) filter(where dodo_id is null and excluded_reason is null),"
                "count(*) filter(where excluded_reason is not null) "
                "from agg.points group by country_code,aggregator "
                "order by country_code,aggregator"
            ).fetchall()
    except psycopg.Error as exc:
        raise _fail("Непривязанные точки агрегаторов не прочитались", exc) from exc
    return tuple(UnmatchedCount(str(c), str(a), int(n), int(x)) for c, a, n, x in rows)


@dataclass(frozen=True)
class OpenPoint:
    """Точка агрегатора, не привязанная к пиццерии, — кандидат на ручную привязку."""

    aggregator: str
    point_key: str
    country_code: str
    name: str | None
    url: str | None
    lat: float
    lng: float


def open_points() -> tuple[OpenPoint, ...]:
    """Непривязанные точки с координатами; исключённые вручную («не пиццерия») не отдаются."""
    sql = """
        select aggregator, point_key, country_code, name, url, lat, lng
        from agg.points
        where dodo_id is null and excluded_reason is null and lat is not null and lng is not null
        order by aggregator, point_key
    """
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(sql).fetchall()
    except psycopg.Error as exc:
        raise _fail("Непривязанные точки не прочитались", exc) from exc
    return tuple(
        OpenPoint(str(r[0]), str(r[1]), str(r[2]), r[3], r[4], float(r[5]), float(r[6]))
        for r in rows
    )


def unit_absent() -> frozenset[tuple[str, str]]:
    """Пары (агрегатор, пиццерия), отмеченные руками «нет на площадке» (D700)."""
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute("select aggregator, dodo_id from agg.unit_absent").fetchall()
    except psycopg.Error as exc:
        raise _fail("Отметки «нет на площадке» не прочитались", exc) from exc
    return frozenset((str(a), str(d)) for a, d in rows)


def mark_absent(aggregator: str, dodo_id: str, *, by: str) -> None:
    """Отметить «пиццерии нет на площадке». Повтор — не ошибка, автор не меняется."""
    try:
        with connection(check_environment().dsn) as conn, conn.transaction():
            conn.execute(
                "insert into agg.unit_absent (aggregator, dodo_id, marked_by) values (%s, %s, %s)"
                " on conflict do nothing",
                (aggregator, dodo_id, by),
            )
    except psycopg.Error as exc:
        raise _fail("Отметка «нет на площадке» не легла", exc) from exc


def unmark_absent(aggregator: str, dodo_id: str) -> None:
    """Снять отметку «нет на площадке». Не было отметки — ничего не меняется."""
    try:
        with connection(check_environment().dsn) as conn, conn.transaction():
            conn.execute(
                "delete from agg.unit_absent where aggregator = %s and dodo_id = %s",
                (aggregator, dodo_id),
            )
    except psycopg.Error as exc:
        raise _fail("Отметка «нет на площадке» не снялась", exc) from exc


@dataclass(frozen=True)
class PointLink:
    """Закреплённая вручную пара: точка агрегатора — пиццерия."""

    aggregator: str
    point_key: str
    dodo_id: str


def point_links(aggregator: str | None = None) -> tuple[PointLink, ...]:
    """Закреплённые привязки — все или одного агрегатора."""
    sql = "select aggregator, point_key, dodo_id from agg.point_links"
    sql += " where aggregator = %s order by point_key" if aggregator else " order by 1, 2"
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(sql, (aggregator,) if aggregator else ()).fetchall()
    except psycopg.Error as exc:
        raise _fail("Закреплённые привязки не прочитались", exc) from exc
    return tuple(PointLink(str(a), str(k), str(d)) for a, k, d in rows)


def pin_link(
    aggregator: str,
    point_key: str,
    dodo_id: str,
    dodo_name: str,
    distance_m: int,
    *,
    by: str,
) -> bool:
    """Закрепить точку за пиццерией и сразу записать привязку в `agg.points`.

    Прежнее закрепление этой точки или этой пиццерии заменяется; точка, что была
    привязана к пиццерии раньше без закрепления, отвязывается — иначе на экране
    у пиццерии были бы две точки. Отметка «нет на площадке» снимается. `False` —
    такой точки нет в справочнике, ничего не записано."""
    try:
        with connection(check_environment().dsn) as conn, conn.transaction():
            known = conn.execute(
                "select 1 from agg.points where aggregator = %s and point_key = %s",
                (aggregator, point_key),
            ).fetchone()
            if known is None:
                return False
            conn.execute(
                "delete from agg.point_links where aggregator = %s"
                " and (point_key = %s or dodo_id = %s)",
                (aggregator, point_key, dodo_id),
            )
            conn.execute(
                "update agg.points set dodo_id = null, dodo_name = null, link_distance_m = null"
                " where aggregator = %s and dodo_id = %s and point_key <> %s",
                (aggregator, dodo_id, point_key),
            )
            conn.execute(
                "update agg.points set dodo_id = %s, dodo_name = %s, link_distance_m = %s"
                " where aggregator = %s and point_key = %s",
                (dodo_id, dodo_name, distance_m, aggregator, point_key),
            )
            conn.execute(
                "insert into agg.point_links (aggregator, point_key, dodo_id, linked_by)"
                " values (%s, %s, %s, %s)",
                (aggregator, point_key, dodo_id, by),
            )
            conn.execute(
                "delete from agg.unit_absent where aggregator = %s and dodo_id = %s",
                (aggregator, dodo_id),
            )
    except psycopg.Error as exc:
        raise _fail("Закреплённая привязка не легла", exc) from exc
    return True


def unpin_link(aggregator: str, point_key: str) -> None:
    """Снять закрепление и отвязать точку: ближайшая пиццерия подберётся при следующем сборе."""
    try:
        with connection(check_environment().dsn) as conn, conn.transaction():
            gone = conn.execute(
                "delete from agg.point_links where aggregator = %s and point_key = %s returning 1",
                (aggregator, point_key),
            ).fetchone()
            if gone is not None:
                conn.execute(
                    "update agg.points set dodo_id = null, dodo_name = null,"
                    " link_distance_m = null where aggregator = %s and point_key = %s",
                    (aggregator, point_key),
                )
    except psycopg.Error as exc:
        raise _fail("Закреплённая привязка не снялась", exc) from exc


def pins(aggregator: str) -> Mapping[str, str]:
    """Закреплённые пары агрегатора для сборщика: ключ точки → пиццерия."""
    return {link.point_key: link.dodo_id for link in point_links(aggregator)}
