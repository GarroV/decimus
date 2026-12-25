"""Сбор оценок во всех агрегаторах: обход, привязка к пиццериям, страж, запись.

**Два вида сборщиков.** *Поиск у координат* (`SEARCHERS`): от координат каждой
работающей пиццерии страны агрегатора — так сами ловятся новые пиццерии и
переезды страниц. *Известная точка* (`KNOWN`): поиска с сервера нет, точка
берётся из справочника `agg.points`, оценка снимается по её id.

Яндекс Еда сначала обновляет известные карточки без адреса доставки; только
ещё не покрытые пиццерии идут в поиск. Адрес доставки может скрывать живую
карточку. Предпочитаются недавно виденные slug, затем прежние; привязка
проверяется координатами и ручными закреплениями, идентичность — в самой карточке.

**Привязка** точки к пиццерии — ближайшая не дальше `MAX_LINK_M`, одна точка —
одной пиццерии и наоборот: пары разбираются от самой близкой. Закреплённые
вручную пары (`agg.point_links`, D700) берутся первыми и из расчёта по расстоянию
выпадают: площадка, плохо геокодирующая адрес, ставит точку дальше `MAX_LINK_M`,
и без закрепления ночной сбор отменял бы ручную привязку. Две точки одной пиццерии
в пределах `DUPLICATE_M` (дубль карточки) делят привязку так: с оценкой вместо без
оценки, затем с большим числом оценок. Точка Додо без
пиццерии рядом тоже записывается (без кода пиццерии) — так видно, что на
витрине есть то, чего нет в публичном API, — но в оценки не входит.

**Реестр пиццерий.** Каждый сбор читает публичный API Dodo по всем странам IMF и
кладёт пиццерии в `agg.units` (D424): новая появляется сама, по реестру строится
экран «Пиццерии на площадках». Сбой записи реестра сбор не останавливает. Glovo
после обновления известных точек сам ищет точки новым пиццериям (`glovo_link`).

**Страж.** Агрегатор вернул 0 точек, а прошлый удачный сбор принёс больше, или
не ответил ни на один запрос — это сбой (`failed` в журнале), а не «Додо
пропал»: снимок дня не пишется, на странице остаются прошлые оценки с датой.
"""

from __future__ import annotations

import contextvars
import logging
import time
from collections.abc import Callable, Mapping, MutableMapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from types import ModuleType

from src.db import agg_store
from src.db.agg_store import PointRow, RatingRow
from src.db.errors import RatingsError
from src.ratings import maps_link
from src.ratings.maps_link import DodoUnit

from . import (
    base,
    bolt,
    chowdeck,
    glovo,
    glovo_link,
    migros,
    pyszne,
    trendyol,
    wolt,
    yandex_eda,
    yemeksepeti,
)
from .base import AggregatorError, Found

logger = logging.getLogger(__name__)

_ALWAYS: tuple[ModuleType, ...] = (wolt, bolt, yemeksepeti, trendyol, pyszne)


def searchers(relay: bool) -> tuple[tuple[ModuleType, ...], tuple[ModuleType, ...]]:
    """Сборщики по поиску и сборщики на паузе. Яндекс Еда — 429, затем 401 с адреса
    сервера (#670); владелец 11.10.2026: «у яндекса в целом беда сейчас, так что
    давай пока его пропустим» (D397). С домашнего адреса он открыт, поэтому при
    заданном адресе ретранслятора (`MIGROS_RELAY_URL`) идёт через него (D661),
    без адреса остаётся на паузе, чтобы не ловить 429 с прода."""
    return ((*_ALWAYS, yandex_eda), ()) if relay else (_ALWAYS, (yandex_eda,))


#: Сборщики на паузе: модуль цел, но бот к агрегатору не ходит; руками работает.
SEARCHERS, PAUSED = searchers(bool(yandex_eda.relay_base()))
#: Migros Yemek — через ретранслятор на домашнем сервере (D434, `migros.py`).
KNOWN: tuple[ModuleType, ...] = (glovo, chowdeck, migros)
MAX_LINK_M = 400
#: Точки в пределах этого радиуса от пиццерии — возможные дубли одной карточки (D700).
DUPLICATE_M = 50


#: Пауза перед повторным проходом по пиццериям, чей запрос не удался: 429 площадки
#: проходит за полминуты, а повтор сразу упирается в тот же лимит (Wolt, 04.11.2026:
#: каждый ночной сбор терял одну-три пиццерии на 429).
AGG_RETRY_PAUSE_SEC = 30.0
#: Сбор, давший меньше этой доли точек прошлого удачного, — неполный (см. `verdict`).
PARTIAL_SHARE = 0.6
#: Ниже такого числа точек в прошлом сборе долю не сверяем: у малой выборки скачки естественны.
PARTIAL_MIN_POINTS = 10

COVERAGE_ERRORS = {
    "en": "Missing previously known restaurants: {restaurants}",
    "ru": "Не найдены ранее известные пиццерии: {restaurants}",
}


def coverage_error(restaurants: Sequence[str], lang: str = "en") -> str:
    return COVERAGE_ERRORS.get(lang, COVERAGE_ERRORS["en"]).format(
        restaurants=", ".join(restaurants)
    )


@dataclass(frozen=True)
class Outcome:
    aggregator: str
    ok: bool
    points: int
    ratings: int
    error: str | None


def assign(
    candidates: Sequence[tuple[str, str, float]],
    pins: Mapping[str, str] | None = None,
    quality: Mapping[str, tuple[bool, int]] | None = None,
) -> dict[str, tuple[str, int]]:
    """(точка, пиццерия, метры) → точка: (пиццерия, метры). Ближайшие пары
    первыми; точка и пиццерия берутся по разу; дальше `MAX_LINK_M` — не пара.

    `pins` — закреплённые руками пары (точка → пиццерия): берутся первыми, любое
    расстояние, и точка с пиццерией из расчёта выпадают. Закрепление, чья пара не
    в `candidates` (пиццерия не работает, точка не попалась), пропускается.
    `quality` — точка → (есть оценка, число оценок): среди точек в `DUPLICATE_M`
    от пиццерии первой идёт точка с оценкой, затем с большим числом оценок."""
    taken_points: dict[str, tuple[str, int]] = {}
    taken_units: set[str] = set()
    pinned = dict(pins or {})
    for point, unit, metres in candidates:
        if pinned.get(point) == unit and point not in taken_points and unit not in taken_units:
            taken_points[point] = (unit, round(metres))
            taken_units.add(unit)
    rated = quality or {}

    def order(pair: tuple[str, str, float]) -> tuple[int, bool, int, float]:
        point, _, metres = pair
        if metres > DUPLICATE_M:
            return (1, False, 0, metres)
        has_rating, votes = rated.get(point, (False, 0))
        return (0, not has_rating, -votes, metres)

    for point, unit, metres in sorted(candidates, key=order):
        if metres > MAX_LINK_M or point in taken_points or unit in taken_units:
            continue
        taken_points[point] = (unit, round(metres))
        taken_units.add(unit)
    return taken_points


def _quality(seen: Mapping[str, tuple[Found, str]]) -> dict[str, tuple[bool, int]]:
    """Точка → (есть ли оценка, число оценок): чем разбирать дубли карточки в `assign`."""
    return {key: (found.score is not None, found.votes or 0) for key, (found, _) in seen.items()}


def _candidates(
    seen: Mapping[str, tuple[Found, str]], units: Sequence[DodoUnit]
) -> list[tuple[str, str, float]]:
    """Пары (точка, пиццерия, метры) по координатам — для каждой пары точка × пиццерия страны.

    Не только для той пиццерии, у чьих координат точку нашёл каталог: каталог агрегатора
    отдаёт заведения, что доставляют на адрес, и точка, стоящая в 10 м от пиццерии, может в её
    выдачу не попасть (сбой запроса, обрезанная страница), хотя расстояние до неё — факт
    справочника. Привязка по расстоянию не должна зависеть от того, чей запрос её принёс (#1344).
    """
    return [
        (key, unit.dodo_id, maps_link.distance_m(unit.lat, unit.lng, point.lat, point.lng))
        for key, (point, country) in seen.items()
        if point.lat is not None and point.lng is not None
        for unit in units
        if unit.country == country
    ]


def verdict(points: int, errors: int, attempts: int, last_ok_points: int) -> str | None:
    """Почему сбор считать сбоем, или None — удался."""
    if attempts and errors == attempts:
        return f"не ответил ни на один из {attempts} запросов"
    if points == 0 and last_ok_points > 0:
        return f"пустой ответ: ни одной точки Додо, в прошлый раз было {last_ok_points}"
    if last_ok_points >= PARTIAL_MIN_POINTS and points < last_ok_points * PARTIAL_SHARE:
        # Яндекс Еда через ретранслятор отдавал 21 точку вместо 41 без единой ошибки
        # (01.11.2026): запись такого снимка стирала бы со страницы половину оценок.
        return f"неполный ответ: точек {points}, в прошлый раз было {last_ok_points}"
    return None


def _rating(aggregator: str, found: Found, today: date) -> RatingRow | None:
    if found.score is None or not 0 <= found.score <= found.scale:
        return None
    return RatingRow(
        aggregator,
        found.point_key,
        today,
        found.score,
        found.scale,
        found.votes,
        found.votes_exact,
        found.is_open,
    )


def _known_yandex(
    http: base.Http,
    units: Sequence[DodoUnit],
    pins: Mapping[str, str] | None,
    cache: MutableMapping[str, object],
    known: Sequence[PointRow] | None = None,
) -> dict[str, tuple[Found, str]]:
    """Refresh known identities before delivery discovery; never accept another location."""
    active = {u.dodo_id: u for u in units}
    pinned = pins or {}
    rows = sorted(
        known if known is not None else agg_store.known_points(yandex_eda.KEY, recent_first=True),
        key=lambda row: row.point_key not in pinned,
    )
    seen: dict[str, tuple[Found, str]] = {}
    covered: set[str] = set()
    for row in rows:
        uid = pinned.get(row.point_key, row.dodo_id)
        unit = active.get(uid) if uid else None
        if unit is None or uid in covered or row.country_code != unit.country:
            continue
        try:
            found = yandex_eda.refresh(http, row)
        except AggregatorError:
            # A retired alias may have a newer page; discovery remains the fallback.
            continue
        if (
            found.score is None
            or not 0 <= found.score <= found.scale
            or found.lat is None
            or found.lng is None
        ):
            continue
        distance = maps_link.distance_m(unit.lat, unit.lng, found.lat, found.lng)
        if distance > MAX_LINK_M and pinned.get(row.point_key) != uid:
            logger.warning(
                "yandex_eda: known card %s does not match its restaurant location", row.point_key
            )
            continue
        seen[row.point_key] = (found, unit.country)
        cache[f"{yandex_eda.KEY}:{row.point_key}"] = found
        covered.add(unit.dodo_id)
    return seen


def _search_one(
    module: ModuleType,
    units: Sequence[DodoUnit],
    today: date,
    pins: Mapping[str, str] | None = None,
    *,
    known: Sequence[PointRow] | None = None,
) -> tuple[list[PointRow], list[RatingRow], int, int, str | None]:
    """Обойти пиццерии агрегатора: точки, оценки, ошибок, попыток, первая ошибка."""
    http = base.Http(module.GAP_SEC, getattr(module, "HEADERS", None))
    cache: MutableMapping[str, object] = {}
    mine = [u for u in units if u.working and u.country in module.COUNTRIES]
    seen: dict[str, tuple[Found, str]] = {}
    if module is yandex_eda:
        seen = _known_yandex(http, mine, pins, cache, known)
    covered = {uid for uid, _ in assign(_candidates(seen, mine), pins, _quality(seen)).values()}
    errors, first_error = 0, None
    failed: list[DodoUnit] = []
    for unit in mine:
        if unit.dodo_id in covered:
            continue
        try:
            found = module.search(http, unit.lat, unit.lng, unit.country, cache)
        except AggregatorError as exc:
            logger.warning("%s: %s не прочиталась (%s), повторим", module.KEY, unit.name, exc)
            failed.append(unit)
            continue
        for point in found:
            seen.setdefault(point.point_key, (point, unit.country))
    if failed:
        time.sleep(AGG_RETRY_PAUSE_SEC)
    for unit in failed:
        try:
            found = module.search(http, unit.lat, unit.lng, unit.country, cache)
        except AggregatorError as exc:
            errors += 1
            first_error = first_error or f"{unit.name}: {exc}"
            logger.warning("%s: %s не прочиталась (%s)", module.KEY, unit.name, exc)
            continue
        for point in found:
            seen.setdefault(point.point_key, (point, unit.country))
    links = assign(_candidates(seen, mine), pins, _quality(seen))
    names = {u.dodo_id: u.name for u in mine}
    points, ratings = [], []
    for key, (point, country) in seen.items():
        link = links.get(key)
        dodo: str | None = link[0] if link else None
        metres: int | None = link[1] if link else None
        points.append(
            PointRow(
                module.KEY,
                key,
                country,
                point.name,
                point.url,
                point.lat,
                point.lng,
                dodo,
                names.get(dodo) if dodo else None,
                metres,
                dict(point.extra),
            )
        )
        rating = _rating(module.KEY, point, today)
        if rating:
            ratings.append(rating)
    return points, ratings, errors, len(mine), first_error


#: Сколько первых точек «по известной точке» подряд могут не ответить, прежде
#: чем сбор агрегатора прекращается: источник лежит (уснул домашний сервер у
#: Migros), а каждая точка с повторами ждёт минуты — 28 точек тянулись бы час.
GIVE_UP_AFTER = 3


def _known_one(
    module: ModuleType, units: Sequence[DodoUnit], today: date
) -> tuple[list[PointRow], list[RatingRow], int, int, str | None]:
    """Снять оценки точек агрегатора из справочника."""
    if module is glovo:
        with glovo.client() as http:
            return _known_with_http(module, units, today, http)
    return _known_with_http(module, units, today, base.Http(module.GAP_SEC))


def _known_with_http(
    module: ModuleType, units: Sequence[DodoUnit], today: date, http: glovo.StoreClient
) -> tuple[list[PointRow], list[RatingRow], int, int, str | None]:
    known = agg_store.known_points(module.KEY)
    points: list[PointRow] = []
    ratings: list[RatingRow] = []
    errors, first_error = 0, None
    for row in known:
        if errors >= GIVE_UP_AFTER and not points:
            logger.warning(
                "%s: первые %d точек не ответили — источник лежит, остальные не спрашиваем",
                module.KEY,
                errors,
            )
            break
        try:
            found = module.refresh(http, row)
        except AggregatorError as exc:
            errors += 1
            first_error = first_error or f"{row.dodo_name or row.point_key}: {exc}"
            logger.warning("%s: точка %s не прочиталась (%s)", module.KEY, row.point_key, exc)
            continue
        points.append(
            PointRow(
                row.aggregator,
                row.point_key,
                row.country_code,
                found.name or row.name,
                row.url,
                found.lat or row.lat,
                found.lng or row.lng,
                row.dodo_id,
                row.dodo_name,
                row.link_distance_m,
                dict(found.extra),
            )
        )
        rating = _rating(module.KEY, found, today)
        if rating:
            ratings.append(rating)
    if module is glovo:
        new_points, new_ratings = glovo_link.discover(
            http,
            [u for u in units if u.working],
            known,
            agg_store.point_keys(module.KEY),
            today,
        )
        points.extend(new_points)
        ratings.extend(new_ratings)
    return points, ratings, errors, len(known), first_error


def run_one(module: ModuleType, units: Sequence[DodoUnit], today: date) -> Outcome:
    """Один агрегатор: собрать, проверить стражем, записать снимок и журнал."""
    try:
        missing: list[str] = []
        if module in KNOWN:
            points, ratings, errors, attempts, first = _known_one(module, units, today)
        else:
            pins = agg_store.pins(module.KEY)
            if module is yandex_eda:
                known = agg_store.known_points(module.KEY, recent_first=True)
                points, ratings, errors, attempts, first = _search_one(
                    module, units, today, pins, known=known
                )
                active = {
                    u.dodo_id: u for u in units if u.working and u.country in module.COUNTRIES
                }
                expected = {
                    uid
                    for row in known
                    if (uid := pins.get(row.point_key, row.dodo_id)) in active
                    and row.country_code == active[uid].country
                }
                covered = {p.dodo_id for p in points if p.dodo_id}
                missing = sorted(active[uid].name for uid in expected - covered)
            else:
                points, ratings, errors, attempts, first = _search_one(module, units, today, pins)
        failure = verdict(len(points), errors, attempts, agg_store.last_ok_points(module.KEY))
        if failure:
            outcome = Outcome(
                module.KEY, False, len(points), 0, f"{failure}; {first or ''}".strip("; ")
            )
        else:
            saved = agg_store.save(points, ratings)
            note = f"ошибок {errors} из {attempts}: {first}" if errors else None
            if missing:
                note = "; ".join(filter(None, (coverage_error(missing), note)))
            incomplete = bool(missing) or (module is glovo and errors > 0)
            outcome = Outcome(module.KEY, not incomplete, saved[0], saved[1], note)
    except Exception as exc:  # сбой одного агрегатора не останавливает остальные
        logger.exception("%s: сбор упал", module.KEY)
        outcome = Outcome(module.KEY, False, 0, 0, f"{exc.__class__.__name__}: {exc}")
    agg_store.log_load(
        outcome.aggregator,
        ok=outcome.ok,
        points=outcome.points,
        ratings=outcome.ratings,
        error=outcome.error,
    )
    logger.info(
        "Агрегатор %s: %s, точек %d, оценок %d%s",
        outcome.aggregator,
        "ок" if outcome.ok else "СБОЙ",
        outcome.points,
        outcome.ratings,
        f" — {outcome.error}" if outcome.error else "",
    )
    return outcome


def countries(modules: Sequence[ModuleType] = SEARCHERS) -> frozenset[str]:
    return frozenset().union(*(m.COUNTRIES for m in modules if m in SEARCHERS + PAUSED))


def _save_registry(units: Sequence[DodoUnit], today: date) -> None:
    """Реестр пиццерий в базу. Отказ — в журнал: сбор оценок из-за него не встаёт."""
    try:
        agg_store.save_units(units, today)
    except RatingsError:
        logger.exception("Реестр пиццерий не записался — сбор идёт дальше")


def _registry_countries(searching: Sequence[ModuleType]) -> frozenset[str]:
    """Страны для чтения публичного API: все IMF плюс страны сборщиков. База не
    ответила — только страны сборщиков, с записью в журнал."""
    try:
        imf = frozenset(agg_store.imf_countries())
    except RatingsError:
        logger.exception("Страны IMF не прочитались — берём страны сборщиков")
        imf = frozenset()
    return imf | countries(searching)


def run_all(
    today: date,
    *,
    only: Sequence[str] = (),
    fetch_units: Callable[[frozenset[str]], Sequence[DodoUnit]] = maps_link.fetch_units,
) -> tuple[Outcome, ...]:
    """Все агрегаторы (или перечисленные) параллельно — по потоку на агрегатор.

    Нагрузка на каждую витрину та же, что и подряд: у агрегатора свой `Http` со
    своей паузой, а разные агрегаторы — разные сайты. Подряд сбор длится сумму
    всех агрегаторов (на проде 11.10.2026 один Wolt — 9 минут), параллельно —
    самый долгий из них."""
    # Сборщик на паузе бот не зовёт, но руками (`run yandex_eda`) он работает —
    # так проверяют, вернулся ли агрегатор.
    every = SEARCHERS + KNOWN + PAUSED
    modules = [m for m in every if m.KEY in only] if only else list(SEARCHERS + KNOWN)
    if not modules:
        return ()
    searching = [m for m in modules if m in SEARCHERS + PAUSED]
    units = fetch_units(_registry_countries(searching))
    _save_registry(units, today)
    # Потоки пула не наследуют контекст: без копии запись в базу шла бы без
    # пространства и получала отказ (F-037, `src/db/space.py`).
    родитель = contextvars.copy_context()
    with ThreadPoolExecutor(max_workers=len(modules), thread_name_prefix="agg") as pool:
        return tuple(pool.map(lambda m: родитель.copy().run(run_one, m, units, today), modules))
