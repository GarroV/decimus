"""Суточный сбор данных Dodo IS для «Качества» (D671): порядок, окна, отказ по доступу, журнал.

Сеть (`client.api_get`, `client.working_pizzerias`) и база (`dodois_metrics_store`, входы) подменены
двойниками: настоящих запросов и записей нет. Живой формат ответов продаж и заказов не сверен —
это проверка порядка и сумм, а не формата.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from src.db import dodois_logins as logins
from src.db import dodois_metrics_store as store
from src.dodois import client, metrics
from src.dodois.client import UNAUTHORIZED, DodoisError, Response
from src.domain import dodois as rules
from src.domain import dodois_metrics as parse

А = "000d3a240c719a8711e68aba13f7f862"
Б = "000d3a240c719a8711e68aba13f7fc8a"
СЕГОДНЯ = date(2026, 10, 28)
СЕЙЧАС = datetime(2026, 10, 28, 3, 0, tzinfo=UTC)
ДОСТУП = "access-ZZZZ-secret"


def _вход(state: str = rules.OK) -> rules.Login:
    return rules.Login(
        country="BG",
        contour="intl",
        source="invite",
        issued_by="o",
        account_name=None,
        account_email=None,
        linked_at=СЕЙЧАС,
        scope="shared sales",
        units_total=2,
        units_open=2,
        refreshed_at=None,
        access_expires_at=None,
        checked_at=None,
        state=state,
        reason=None,
    )


class Мир:
    """Двойник Dodo IS и базы: что запрошено, что записано."""

    def __init__(self) -> None:
        self.запросы: list[tuple[str, dict[str, str]]] = []
        self.ответ: Any = None  # функция (path, query) -> Response
        self.продажи: list[tuple[date, list[str], list[parse.SalesRow]]] = []
        self.агрегаторы: list[tuple[date, list[str], list[parse.AggregatorMonth]]] = []
        self.оценки: list[tuple[date, list[str], list[parse.KrRow]]] = []
        self.журнал: list[tuple[int | None, bool, int, str | None]] = []
        self.удачных: dict[str, bool] = {}
        self.последняя: dict[str, datetime | None] = {}


@pytest.fixture
def мир(monkeypatch: pytest.MonkeyPatch) -> Мир:
    w = Мир()

    def api_get(contour: str, path: str, query: Any, token: str, **_: Any) -> Response:
        assert token == ДОСТУП
        w.запросы.append((path, dict(query)))
        return w.ответ(path, dict(query))

    monkeypatch.setattr(client, "api_get", api_get)
    monkeypatch.setattr(client, "working_pizzerias", lambda country: [А, Б])
    monkeypatch.setattr(logins, "read_tokens", lambda country: logins.Tokens(ДОСТУП, "r"))
    monkeypatch.setattr(store, "country_units", lambda country: [А])
    monkeypatch.setattr(store, "start_load", lambda country, kind: 1)
    monkeypatch.setattr(
        store,
        "finish_load",
        lambda i, *, ok, rows=0, error=None: w.журнал.append((i, ok, rows, error)),
    )
    monkeypatch.setattr(store, "has_ok_load", lambda country, kind: w.удачных.get(kind, False))
    monkeypatch.setattr(store, "last_ok_at", lambda country, kind: w.последняя.get(kind))
    monkeypatch.setattr(
        store,
        "replace_sales",
        lambda month, units, rows: w.продажи.append((month, list(units), list(rows))) or len(rows),
    )
    monkeypatch.setattr(
        store,
        "replace_aggregators",
        lambda month, units, rows: (
            w.агрегаторы.append((month, list(units), list(rows))) or len(rows)
        ),
    )
    monkeypatch.setattr(
        store,
        "replace_kr",
        lambda month, units, rows: w.оценки.append((month, list(units), list(rows))) or len(rows),
    )
    return w


def _ок(тело: Any) -> Response:
    return Response(200, {}, тело)


def _нет_доступа() -> Response:
    return Response(403, {}, {"code": "NoAccessToUnit"})


def _без_сна(_: float) -> None:
    return None


def test_продажи_месяца_складываются_по_окнам_и_заменяют_месяц_целиком(мир: Мир) -> None:
    мир.удачных[parse.KIND_SALES] = True  # не первая загрузка: прошлый и текущий месяцы

    def ответ(path: str, query: dict[str, str]) -> Response:
        строка = {
            "unitId": А,
            "orderSource": "Website",
            "salesChannel": "Delivery",
            "ordersCount": 2,
            "sales": 10,
        }
        return _ок({"result": [строка]})

    мир.ответ = ответ

    исходы = metrics.collect_country(_вход(), [parse.KIND_SALES], today=СЕГОДНЯ, sleep=_без_сна)

    assert [o.ok for o in исходы] == [True]
    сентябрь = next(p for p in мир.продажи if p[0] == date(2026, 9, 1))
    # Сентябрь — 30 дней, окна по 7: 5 окон; каждое дало 2 заказа на 10.
    assert сентябрь[2][0].orders == 10
    assert str(сентябрь[2][0].revenue) == "50"
    assert сентябрь[1] == [А, Б]  # заменяется месяц обеих пиццерий, ответивших в заход
    assert мир.журнал[-1][1:] == (True, 2, None)


def test_пиццерия_без_доступа_выделяется_делением_пачки_и_её_месяц_не_стирается(мир: Мир) -> None:
    мир.удачных[parse.KIND_KR] = True

    def ответ(path: str, query: dict[str, str]) -> Response:
        if Б in query["units"]:
            return _нет_доступа()
        return _ок(
            {
                "customerRatings": [
                    {
                        "unitId": А,
                        "avgDineInOrderRate": 4.5,
                        "avgDeliveryOrderRate": 4,
                        "dineInRateCount": 3,
                        "deliveryRateCount": 2,
                    }
                ]
            }
        )

    мир.ответ = ответ

    исходы = metrics.collect_country(_вход(), [parse.KIND_KR], today=СЕГОДНЯ, sleep=_без_сна)

    assert исходы[0].ok
    месяц, заменены, _ = мир.оценки[0]
    assert заменены == [А]  # Б без доступа: его прежние строки остаются
    assert месяц == date(2026, 10, 1)


def test_заказы_агрегаторов_листаются_постранично_до_конца_выдачи(мир: Мир) -> None:
    мир.удачных[parse.KIND_AGGREGATORS] = True
    страницы = iter(
        [
            {
                "sales": [
                    {
                        "unitId": А,
                        "aggregatorName": "Glovo",
                    }
                ],
                "isEndOfListReached": False,
            },
            {
                "sales": [
                    {
                        "unitId": А,
                        "aggregatorName": "Glovo",
                    }
                ],
                "isEndOfListReached": True,
            },
        ]
    )

    def ответ(path: str, query: dict[str, str]) -> Response:
        assert query["orderSource"] == "Aggregator"
        if int(query["skip"]) == 0 and query["from"].startswith("2026-09"):
            return _ок({"sales": [], "isEndOfListReached": True})
        return _ок(next(страницы, {"sales": [], "isEndOfListReached": True}))

    мир.ответ = ответ

    metrics.collect_country(_вход(), [parse.KIND_AGGREGATORS], today=СЕГОДНЯ, sleep=_без_сна)

    октябрь = next(p for p in мир.агрегаторы if p[0] == date(2026, 10, 1))
    assert [(r.aggregator, r.orders, r.revenue) for r in октябрь[2]] == [("Glovo", 2, None)]


def test_неизвестная_форма_ответа_пишется_неудачей_с_именами_ключей(мир: Мир) -> None:
    мир.ответ = lambda path, query: _ок({"result": [{"unitId": А, "итого": 5}]})

    исходы = metrics.collect_country(_вход(), [parse.KIND_SALES], today=СЕГОДНЯ, sleep=_без_сна)

    assert not исходы[0].ok
    assert исходы[0].error is not None
    assert исходы[0].error.startswith("unknown_shape")
    assert "итого" in исходы[0].error
    assert мир.продажи == []  # ничего не записано
    assert мир.журнал[-1][1] is False


def test_отказ_dodo_is_пишется_видом_отказа(мир: Мир) -> None:
    def ответ(path: str, query: dict[str, str]) -> Response:
        raise DodoisError("rate_limited")

    мир.ответ = ответ

    исходы = metrics.collect_country(_вход(), [parse.KIND_KR], today=СЕГОДНЯ, sleep=_без_сна)

    assert (исходы[0].ok, исходы[0].error) == (False, "rate_limited")


def test_первая_загрузка_берёт_историю_а_повторная_нет(мир: Мир) -> None:
    мир.ответ = lambda path, query: _ок({"customerRatings": []})

    metrics.collect_country(_вход(), [parse.KIND_KR], today=СЕГОДНЯ, sleep=_без_сна)
    первая = len(мир.оценки)
    мир.оценки.clear()
    мир.удачных[parse.KIND_KR] = True
    metrics.collect_country(_вход(), [parse.KIND_KR], today=СЕГОДНЯ, sleep=_без_сна)

    assert первая == 13
    assert len(мир.оценки) == 2


def test_вид_данных_свеж_сутки_и_после_них_снова_в_работе(мир: Мир) -> None:
    мир.последняя[parse.KIND_SALES] = СЕЙЧАС - timedelta(hours=5)
    мир.последняя[parse.KIND_KR] = СЕЙЧАС - timedelta(hours=21)

    assert metrics.due_kinds("BG", СЕЙЧАС) == [
        parse.KIND_AGGREGATORS,
        parse.KIND_KR,
        parse.KIND_RATINGS,
    ]


def test_страна_с_истёкшим_входом_пропускается(monkeypatch: pytest.MonkeyPatch, мир: Мир) -> None:
    monkeypatch.setattr(logins, "list_logins", lambda: (_вход(rules.EXPIRED),))

    assert metrics.run_pass(now=СЕЙЧАС, sleep=_без_сна) == []
    assert мир.запросы == []


def test_тяжёлый_вид_всех_стран_идёт_после_лёгких_видов_каждой(
    monkeypatch: pytest.MonkeyPatch, мир: Мир
) -> None:
    """Годовая выгрузка агрегаторов одной страны не держит первые данные остальных (#2321)."""

    def вход(country: str) -> rules.Login:
        return rules.Login(**{**_вход().__dict__, "country": country})

    monkeypatch.setattr(logins, "list_logins", lambda: (вход("TR"), вход("CY")))
    порядок: list[tuple[str, tuple[str, ...]]] = []

    def собрать(login: rules.Login, kinds: list[str], **_: Any) -> list[metrics.Outcome]:
        порядок.append((login.country, tuple(kinds)))
        return [metrics.Outcome(login.country, kind, True, 1) for kind in kinds]

    monkeypatch.setattr(metrics, "collect_country", собрать)

    исходы = metrics.run_pass(now=СЕЙЧАС, sleep=_без_сна)

    лёгкие = (parse.KIND_SALES, parse.KIND_KR, parse.KIND_RATINGS)
    assert порядок == [
        ("TR", лёгкие),
        ("CY", лёгкие),
        ("TR", (parse.KIND_AGGREGATORS,)),
        ("CY", (parse.KIND_AGGREGATORS,)),
    ]
    assert len(исходы) == 8


def test_нет_ключей_входа_это_неудача_без_хождения_в_сеть(
    monkeypatch: pytest.MonkeyPatch, мир: Мир
) -> None:
    monkeypatch.setattr(logins, "read_tokens", lambda country: None)

    исходы = metrics.collect_country(_вход(), list(parse.KINDS), today=СЕГОДНЯ, sleep=_без_сна)

    assert {(o.ok, o.error) for o in исходы} == {(False, "no_tokens")}
    assert мир.запросы == []


def test_оценки_контроля_и_проверки_идут_без_префикса_страны_и_делят_пачку_по_доступу(
    мир: Мир, monkeypatch: pytest.MonkeyPatch
) -> None:
    мир.удачных[parse.KIND_RATINGS] = True
    записано: dict[str, Any] = {}

    def заменить_оценки(начало: date, конец: date, units: Any, rows: Any) -> int:
        записано["оценки"] = (начало, конец, list(units), list(rows))
        return len(rows)

    def заменить_проверки(начало: date, конец: date, units: Any, rows: Any) -> int:
        записано["проверки"] = list(rows)
        return len(rows)

    monkeypatch.setattr(store, "replace_rating_periods", заменить_оценки)
    monkeypatch.setattr(store, "replace_checkup_periods", заменить_проверки)

    def ответ(path: str, query: dict[str, str]) -> Response:
        assert path.startswith("/controlling/")  # без /dodopizza/<cc>
        if Б in query["units"]:
            return _нет_доступа()
        if path.endswith("/checkups"):
            проверка = {
                "id": "1",
                "unitId": А,
                "periodFrom": "2026-10-05",
                "periodTo": "2026-10-11",
                "ratingKind": "Standards",
                "status": "Completed",
            }
            return _ок({"checkups": [проверка], "isEndOfListReached": True})
        строка = {
            "unitId": А,
            "periodFrom": "2026-10-05",
            "periodTo": "2026-10-11",
            "rate": 90,
            "publishStatus": "Published",
        }
        return _ок({"unitRates": [строка], "isEndOfListReached": True})

    мир.ответ = ответ

    исходы = metrics.collect_country(_вход(), [parse.KIND_RATINGS], today=СЕГОДНЯ, sleep=_без_сна)

    assert исходы[0].ok
    начало, конец, заменены, рейтинги = записано["оценки"]
    assert (начало, конец) == (date(2026, 9, 1), СЕГОДНЯ)
    assert заменены == [А]  # пиццерия без доступа не стирается
    assert {r.kind for r in рейтинги} == {"rko", "rs"}
    assert [c.checkups for c in записано["проверки"]] == [1]  # из двух окон — одна проверка


def test_проверки_периода_начатого_до_окна_не_пишутся_неполным_счётом(
    мир: Мир, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Окно загрузки начинается 1 сентября: неделя с 25 августа видна не вся (#1407)."""
    мир.удачных[parse.KIND_RATINGS] = True
    записано: list[Any] = []
    monkeypatch.setattr(store, "replace_rating_periods", lambda *a: 0)

    def заменить(начало: date, конец: date, units: Any, rows: Any) -> int:
        записано.extend(rows)
        return len(rows)

    monkeypatch.setattr(store, "replace_checkup_periods", заменить)

    def проверка(номер: str, начало: str, конец: str) -> dict[str, str]:
        return {
            "id": номер,
            "unitId": А,
            "periodFrom": начало,
            "periodTo": конец,
            "ratingKind": "Standards",
            "status": "Completed",
        }

    def ответ(path: str, query: dict[str, str]) -> Response:
        if path.endswith("/checkups"):
            ранняя = проверка("1", "2026-08-25", "2026-08-31")
            своя = проверка("2", "2026-10-05", "2026-10-11")
            return _ок({"checkups": [ранняя, своя], "isEndOfListReached": True})
        return _ок({"unitRates": [], "isEndOfListReached": True})

    мир.ответ = ответ

    metrics.collect_country(_вход(), [parse.KIND_RATINGS], today=СЕГОДНЯ, sleep=_без_сна)

    assert [str(c.period_from) for c in записано] == ["2026-10-05"]


def test_accounting_uses_smaller_pages_for_product_payload(мир: Мир) -> None:
    sizes = []

    def reply(path, query):
        sizes.append(int(query["take"]))
        return _ок({"sales": [], "isEndOfListReached": True})

    мир.ответ = reply
    metrics._aggregators_month("BG", "intl", ДОСТУП, [А], date(2026, 10, 1), СЕГОДНЯ, _без_сна)
    assert sizes == [100]
    assert sizes[0] < metrics.PAGE_SIZE


def test_public_uuid_aliases_are_canonicalized_before_requests_and_month_replacement(
    мир: Мир, monkeypatch: pytest.MonkeyPatch
) -> None:
    from uuid import UUID

    monkeypatch.setattr(
        client, "working_pizzerias", lambda country: [str(UUID(А)).upper(), Б.upper()]
    )
    monkeypatch.setattr(store, "country_units", lambda country: [А, А.upper(), "invalid"])
    мир.удачных[parse.KIND_KR] = True
    мир.ответ = lambda path, query: Response(
        200,
        {},
        {
            "customerRatings": [
                {
                    "unitId": key,
                    "dineInRateCount": 2,
                    "avgDineInOrderRate": 4.5,
                    "deliveryRateCount": 0,
                }
                for key in query["units"].split(",")
            ]
        },
    )
    outcomes = metrics.collect_country(_вход(), [parse.KIND_KR], today=СЕГОДНЯ, sleep=_без_сна)
    assert outcomes[0].ok
    assert all(query["units"].split(",") == sorted([А, Б]) for _, query in мир.запросы)
    assert len(мир.оценки) == 2
    for _, covered, rows in мир.оценки:
        assert covered == sorted([А, Б])
        assert {row.dodo_id for row in rows} == set(covered)


@pytest.mark.parametrize("kind", parse.KINDS)
def test_all_metric_kinds_receive_same_canonical_uuid_set(
    мир: Мир, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    from uuid import UUID

    monkeypatch.setattr(
        client, "working_pizzerias", lambda country: [str(UUID(А)).upper(), Б.upper()]
    )
    monkeypatch.setattr(store, "country_units", lambda country: [А, А.upper()])
    seen = []

    def collect(kind, country, login, token, units, months, today, sleep):
        seen.append(units)
        return 0

    monkeypatch.setattr(metrics, "_collect_kind", collect)
    assert metrics.collect_country(_вход(), [kind], today=СЕГОДНЯ, sleep=_без_сна)[0].ok
    assert seen == [sorted([А, Б])]


def test_uuid_aliases_are_canonical_before_batching(
    мир: Мир, monkeypatch: pytest.MonkeyPatch
) -> None:
    from uuid import UUID

    monkeypatch.setattr(client, "working_pizzerias", lambda country: [str(UUID(А)).upper(), А])
    мир.удачных[parse.KIND_KR] = True
    мир.ответ = lambda path, query: _ок({"customerRatings": []})
    metrics.collect_country(_вход(), [parse.KIND_KR], today=СЕГОДНЯ, sleep=_без_сна)
    assert {query["units"] for _, query in мир.запросы} == {А}
    assert all(units == [А] for _, units, _ in мир.оценки)


def test_sales_requires_coverage_in_every_window(мир: Мир) -> None:
    def answer(path: str, query: dict[str, str]) -> Response:
        if query["from"].startswith("2026-10-01") and Б in query["units"]:
            return _нет_доступа()
        return _ок(
            {
                "result": [
                    {
                        "unitId": unit,
                        "orderSource": "Website",
                        "salesChannel": "Delivery",
                        "ordersCount": 1,
                        "sales": 10,
                    }
                    for unit in query["units"].split(",")
                ]
            }
        )

    мир.ответ = answer
    units, rows = metrics._sales_month(
        "BG", "intl", ДОСТУП, [А, Б], date(2026, 10, 1), СЕГОДНЯ, _без_сна
    )
    assert units == [А]
    assert {row.dodo_id for row in rows} == {А}


@pytest.mark.parametrize("null_page", [0, 1])
def test_null_aggregator_page_is_failure_without_replacement(мир: Мир, null_page: int) -> None:
    мир.удачных[parse.KIND_AGGREGATORS] = True

    def answer(path: str, query: dict[str, str]) -> Response:
        if int(query["skip"]) == null_page * int(query["take"]):
            return _ок(None)
        return _ок(
            {"sales": [{"unitId": А, "aggregatorName": "Glovo"}], "isEndOfListReached": False}
        )

    мир.ответ = answer
    (outcome,) = metrics.collect_country(
        _вход(), [parse.KIND_AGGREGATORS], today=СЕГОДНЯ, sleep=_без_сна
    )
    assert not outcome.ok
    assert outcome.error and outcome.error.startswith("unknown_shape")
    assert мир.агрегаторы == []
    assert мир.журнал[-1][1] is False


def test_unrequested_unit_fails_before_month_write(мир: Мир) -> None:
    мир.ответ = lambda path, query: _ок(
        {
            "customerRatings": [
                {
                    "unitId": "c" * 32,
                    "avgDineInOrderRate": 5,
                    "dineInRateCount": 1,
                    "avgDeliveryOrderRate": None,
                    "deliveryRateCount": 0,
                }
            ]
        }
    )
    (outcome,) = metrics.collect_country(_вход(), [parse.KIND_KR], today=СЕГОДНЯ, sleep=_без_сна)
    assert not outcome.ok
    assert мир.оценки == []


def test_ratings_partial_coverage_filters_all_rows(
    мир: Мир, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: list[tuple[list[str], list[Any]]] = []

    def replace(start: date, stop: date, units: list[str], rows: list[Any]) -> int:
        captured.append((units, rows))
        return len(rows)

    monkeypatch.setattr(store, "replace_rating_periods", replace)
    monkeypatch.setattr(store, "replace_checkup_periods", replace)

    def answer(path: str, query: dict[str, str]) -> Response:
        if path == parse.CHECKUPS_PATH:
            if Б in query["units"]:
                return _нет_доступа()
            return _ок([])
        return _ок(
            [
                {"unitId": unit, "periodFrom": "2026-09-28", "periodTo": "2026-10-04", "rate": 90}
                for unit in query["units"].split(",")
            ]
        )

    мир.ответ = answer
    metrics._ratings_range("intl", ДОСТУП, [А, Б], [date(2026, 10, 1)], СЕГОДНЯ, _без_сна)
    assert all(units == [А] for units, _ in captured)
    assert {row.dodo_id for _, rows in captured for row in rows} == {А}


def test_empty_aggregator_response_is_successful_empty_month(мир: Мир) -> None:
    мир.удачных[parse.KIND_AGGREGATORS] = True
    мир.ответ = lambda path, query: _ок([])
    (outcome,) = metrics.collect_country(
        _вход(), [parse.KIND_AGGREGATORS], today=СЕГОДНЯ, sleep=_без_сна
    )
    assert outcome.ok
    assert len(мир.агрегаторы) == 2
    assert all(units == [А, Б] and rows == [] for _, units, rows in мир.агрегаторы)


def test_invalid_checkup_does_not_write_valid_ratings_first(
    мир: Мир, monkeypatch: pytest.MonkeyPatch
) -> None:
    writes: list[str] = []
    monkeypatch.setattr(store, "replace_rating_periods", lambda *args: writes.append("ratings"))
    monkeypatch.setattr(store, "replace_checkup_periods", lambda *args: writes.append("checkups"))

    def answer(path: str, query: dict[str, str]) -> Response:
        if path == parse.CHECKUPS_PATH:
            return _ок([{"unitId": А, "id": "synthetic", "unexpected": True}])
        return _ок(
            [{"unitId": А, "periodFrom": "2026-09-28", "periodTo": "2026-10-04", "rate": 90}]
        )

    мир.ответ = answer
    with pytest.raises(parse.ShapeError):
        metrics._ratings_range("intl", ДОСТУП, [А], [date(2026, 10, 1)], СЕГОДНЯ, _без_сна)
    assert writes == []


def test_accounting_large_order_pages_are_read_in_smaller_complete_chunks(мир: Мир) -> None:
    calls: list[tuple[int, int]] = []

    def answer(path: str, query: dict[str, str]) -> Response:
        take, skip = int(query["take"]), int(query["skip"])
        calls.append((take, skip))
        # A real 1000-order response exceeds the client's 4 MiB JSON limit.
        if take > 100:
            return _ок(None)
        return _ок(
            {
                "sales": [{"unitId": А, "aggregatorName": "Glovo"}] * (100 if skip == 0 else 37),
                "isEndOfListReached": skip != 0,
            }
        )

    мир.ответ = answer
    covered, rows = metrics._aggregators_month(
        "BG", "intl", ДОСТУП, [А], date(2026, 10, 1), СЕГОДНЯ, _без_сна
    )
    assert covered == [А]
    assert calls == [(100, 0), (100, 100)]
    assert [(row.aggregator, row.orders) for row in rows] == [("Glovo", 137)]


def test_smaller_accounting_pages_preserve_the_previous_total_row_budget(
    мир: Мир, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(metrics, "MAX_PAGES", 1)
    calls: list[int] = []

    def answer(path: str, query: dict[str, str]) -> Response:
        skip = int(query["skip"])
        calls.append(skip)
        return _ок(
            {
                "sales": [{"unitId": А, "aggregatorName": "Glovo"}],
                "isEndOfListReached": len(calls) == 3,
            }
        )

    мир.ответ = answer
    _covered, rows = metrics._aggregators_month(
        "BG", "intl", ДОСТУП, [А], date(2026, 10, 1), СЕГОДНЯ, _без_сна
    )
    assert calls == [0, 100, 200]
    assert rows[0].orders == 3


def test_accounting_page_budget_failure_never_replaces_a_partial_month(
    мир: Мир, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(metrics, "MAX_PAGES", 1)
    мир.удачных[parse.KIND_AGGREGATORS] = True

    def answer(path: str, query: dict[str, str]) -> Response:
        return _ок(
            {
                "sales": [{"unitId": А, "aggregatorName": "Glovo"}],
                "isEndOfListReached": False,
            }
        )

    мир.ответ = answer
    (outcome,) = metrics.collect_country(
        _вход(), [parse.KIND_AGGREGATORS], today=СЕГОДНЯ, sleep=_без_сна
    )
    assert not outcome.ok
    assert outcome.error and outcome.error.startswith("unknown_shape")
    assert мир.агрегаторы == []


def test_ratings_ask_at_most_30_units_per_call(мир: Мир, monkeypatch: pytest.MonkeyPatch) -> None:
    """На 40 пиццериях контроль Dodo IS отвечает 401 (BY, 56 пиццерий): пачка не больше 30."""
    monkeypatch.setattr(store, "replace_rating_periods", lambda *a: 0)
    monkeypatch.setattr(store, "replace_checkup_periods", lambda *a: 0)
    units = [f"{i:032x}" for i in range(56)]

    def answer(path: str, query: dict[str, str]) -> Response:
        if len(query["units"].split(",")) > 30:
            return Response(401, {}, None)
        return _ок([])

    мир.ответ = answer
    metrics._ratings_range("cis", ДОСТУП, units, [date(2026, 11, 1)], СЕГОДНЯ, _без_сна)
    asked = [set(q["units"].split(",")) for _, q in мир.запросы]
    assert asked and max(len(u) for u in asked) <= 30
    for path in [*parse.RATING_PATHS.values(), parse.CHECKUPS_PATH]:
        covered = set().union(*(set(q["units"].split(",")) for p, q in мир.запросы if p == path))
        assert covered == set(units)


def test_401_on_multi_unit_batch_splits_it() -> None:
    """Контроль Dodo IS отвечает 401 на слишком большой пачке (#1709): пачка делится."""
    units = [f"{i:032x}" for i in range(8)]

    def get(batch: list[str]) -> Response:
        if len(batch) > 3:
            raise DodoisError(UNAUTHORIZED)
        return _ок(batch)

    got = [u for batch, _ in metrics._each_batch(units, 8, get) for u in batch]
    assert sorted(got) == units


def test_401_on_single_unit_is_dead_login() -> None:
    """401 на одной пиццерии — мёртвый вход: делить нечего, отказ поднимается."""

    def get(batch: list[str]) -> Response:
        raise DodoisError(UNAUTHORIZED)

    with pytest.raises(DodoisError):
        list(metrics._each_batch([f"{i:032x}" for i in range(4)], 4, get))
