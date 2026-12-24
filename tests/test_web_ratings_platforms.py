"""«Агрегаторы» и «Карты» (D660): причина словами у каждой пиццерии без точки, раскрытие
страны, плитки по площадкам, привязка по ссылке на месте. Правила причин — чистые, без базы;
страница рендерится настоящая над собранным охватом."""

from __future__ import annotations

import re
from datetime import date

import pytest
from ratings_page import клиент, подготовить, получить

from src.db.agg_store import UnitRow
from src.ratings import coverage
from src.ratings.aggregators import summary as ragg
from src.web import ratings as screen
from src.web import ratings_platforms as rp

СЕГОДНЯ = date(2026, 10, 27)


def _unit(dodo_id: str, name: str, country: str = "RO") -> UnitRow:
    return UnitRow(dodo_id, country, name, 44.4, 26.1, True, None, СЕГОДНЯ)


def _ряд(unit: UnitRow, **клетки: coverage.Cell) -> coverage.Row:
    return coverage.Row(unit, False, клетки)


СВЕЖАЯ = coverage.Cell(coverage.SCORE, 9.1, 10, СЕГОДНЯ, False)
СТАРАЯ = coverage.Cell(coverage.SCORE, 98.0, 100, date(2026, 10, 10), True)
НЕТ_ТОЧКИ = coverage.Cell(coverage.MISSING)
БЕЗ_ОЦЕНОК = coverage.Cell(coverage.UNRATED)
НЕТ_В_СТРАНЕ = coverage.Cell(coverage.ABSENT)


def test_причины_у_пиццерии_без_точки_словами_кодами(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rp.collect, "PAUSED", (type("M", (), {"KEY": "yandex_eda"}),))
    строки = [
        _ряд(_unit("a", "А"), wolt=СВЕЖАЯ, glovo=СВЕЖАЯ, yandex_eda=НЕТ_В_СТРАНЕ),
        _ряд(_unit("b", "Б"), wolt=НЕТ_ТОЧКИ, glovo=БЕЗ_ОЦЕНОК, yandex_eda=НЕТ_ТОЧКИ),
        _ряд(_unit("c", "В"), wolt=СВЕЖАЯ, glovo=СТАРАЯ, yandex_eda=НЕТ_В_СТРАНЕ),
    ]

    gaps = rp._gaps(строки, ("wolt", "glovo", "yandex_eda"))

    assert [g.unit.name for g in gaps] == ["Б", "В"]  # у «А» всё на месте и ничего лишнего
    assert [(r.platform, r.code) for r in gaps[0].reasons] == [
        ("wolt", rp.UNLINKED),
        ("glovo", rp.UNRATED),
        ("yandex_eda", rp.PAUSED),
    ]
    assert [(r.platform, r.code, r.on_date) for r in gaps[1].reasons] == [
        ("glovo", rp.STALE, date(2026, 10, 10))
    ]


def _охват() -> rp.AggView:
    румыния = [
        _ряд(_unit("a", "Бухарест-1"), wolt=СВЕЖАЯ, glovo=НЕТ_ТОЧКИ),
        _ряд(_unit("b", "Бухарест-2"), wolt=БЕЗ_ОЦЕНОК, glovo=СВЕЖАЯ),
    ]
    польша = [_ряд(_unit("c", "Варшава-1", "PL"), wolt=НЕТ_В_СТРАНЕ, glovo=СТАРАЯ)]
    оценки = {"wolt": ragg.AggScore(9.1, 10, 120, 1), "glovo": ragg.AggScore(97.5, 100, 800, 1)}
    return rp.AggView(
        platforms=("wolt", "glovo"),
        tiles=(
            rp.Tile("wolt", оценки["wolt"], 2, 2),
            rp.Tile("glovo", оценки["glovo"], 2, 3),
        ),
        countries=(
            rp.CountryBlock("RO", оценки, tuple(румыния)),
            rp.CountryBlock("PL", {}, tuple(польша)),
        ),
        gaps=rp._gaps([*румыния, *польша], ("wolt", "glovo")),
        as_of=СЕГОДНЯ,
        later=False,
    )


def _агрегаторы(monkeypatch: pytest.MonkeyPatch, адрес: str = "/ratings/agg") -> str:
    подготовить(monkeypatch)
    monkeypatch.setattr(screen.ratings_platforms, "build_agg", lambda *_a, **_k: _охват())
    return получить(monkeypatch, адрес)


def test_плитки_по_площадкам_и_таблица_страна_на_площадку(monkeypatch: pytest.MonkeyPatch) -> None:
    html = _агрегаторы(monkeypatch)

    assert re.findall(r'<div class="pk-tile__label">(.*?)</div>', html) == ["Wolt", "Glovo"]
    assert "привязано 2 из 2" in html and "привязано 2 из 3" in html
    assert "9.1<span" in html and "97.5%" in html  # оценка — в родной шкале площадки
    румыния = re.search(r'<tbody class="rt-group[^"]*" data-country="RO">(.*?)</tbody>', html, re.S)
    assert румыния
    assert "Бухарест-1" in румыния.group(1) and "Бухарест-2" in румыния.group(1)
    assert "пиццерий: 1" in румыния.group(1)  # сколько привязано у страны


def test_страна_раскрывается_сервером_по_адресу_без_скрипта(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    закрыта = _агрегаторы(monkeypatch)
    открыта = _агрегаторы(monkeypatch, "/ratings/agg?country=RO")

    assert 'class="rt-group" data-country="RO"' in закрыта
    assert 'class="rt-group is-open" data-country="RO"' in открыта
    assert 'class="rt-group" data-country="PL"' in открыта  # раскрыта одна, остальные нет
    # Меню оболочки тоже несёт aria-expanded, поэтому смотрим только на ссылки стран.
    assert "data-rt-country" in открыта
    for html, expanded in ((открыта, "true"), (закрыта, "false")):
        country = re.search(
            r'<tbody class="rt-group[^"]*" data-country="RO">(.*?)</tbody>', html, re.S
        )
        assert country
        toggle = re.search(r"<a\b[^>]*data-rt-country[^>]*>", country.group(1))
        assert toggle and f'aria-expanded="{expanded}"' in toggle.group(0)
    # открытая страна едет в ссылки фильтров: пересчёт не сворачивает её
    assert "&amp;country=RO" in открыта.split('id="rt-bar-form"')[1].split("</form>")[0]


def test_чего_не_хватает_на_экране_нет_пиццерия_без_оценки_просто_прочерк(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    html = _агрегаторы(monkeypatch)

    # О неполных данных сообщаем владельцу, а не читателю: блока и причин на экране нет.
    assert "Чего не хватает" not in html
    assert "не привязана — точка рядом" not in html
    assert "оценок у неё ещё нет" not in html
    assert "Бухарест-1" in html and "Варшава-1" in html  # сами пиццерии — в раскрытии стран


def test_привязка_по_ссылке_только_в_администрировании(monkeypatch: pytest.MonkeyPatch) -> None:
    html = _агрегаторы(monkeypatch)

    assert 'action="/ratings/coverage/link?' not in html
    from test_web_administration import _рейтинги_без_базы

    _рейтинги_без_базы(monkeypatch)
    for c in клиент(monkeypatch):
        response = c.get("/administration?tab=ratings&block=aggregators")
        assert response.status_code == 200
        admin = response.get_data(as_text=True)
    assert 'action="/ratings/coverage/link?' in admin
    assert 'name="aggregator" value="glovo"' in admin
    assert admin.count('name="dodo_id"') == 1


def test_без_права_формы_привязки_нет(monkeypatch: pytest.MonkeyPatch) -> None:
    подготовить(monkeypatch)
    monkeypatch.setattr(screen.ratings_platforms, "build_agg", lambda *_a, **_k: _охват())
    for c in клиент(monkeypatch, tenant="GE"):
        html = c.get("/ratings/agg").get_data(as_text=True)
    assert "Чего не хватает" not in html and "coverage/link" not in html


def test_база_не_ответила_агрегаторы_говорят_об_этом(monkeypatch: pytest.MonkeyPatch) -> None:
    подготовить(monkeypatch)
    html = получить(monkeypatch, "/ratings/agg")  # `build_agg` в заглушке отдаёт None

    assert 'class="rt-empty"' in html and "Чего не хватает" not in html


def test_карты_пиццерии_на_google_и_яндексе(monkeypatch: pytest.MonkeyPatch) -> None:
    подготовить(monkeypatch)
    охват = coverage.Coverage(
        platforms=(
            coverage.Platform("2", coverage.KIND_MAP),
            coverage.Platform("1", coverage.KIND_MAP),
        ),
        rows=(
            _ряд(
                _unit("a", "Бухарест-1"),
                **{"2": coverage.Cell(coverage.SCORE, 4.7, 5, СЕГОДНЯ, False), "1": НЕТ_ТОЧКИ},
            ),
        ),
        new=0,
        unlinked=0,
    )
    monkeypatch.setattr(screen.ratings_platforms, "build_maps", lambda *_a, **_k: охват)
    html = получить(monkeypatch, "/ratings/maps")

    assert "Пиццерии на картах" in html and "Бухарест-1" in html
    assert "4.70" in html and ">Google<" in html and ">Яндекс<" not in html


def test_раздел_не_пуст_когда_оценки_есть_а_реестра_пиццерий_нет(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#1605: `agg.units` пуст (или без работающих), охват пустой, а оценки в `agg.ratings`
    есть — «Качество» и «Стабильно ниже порога» их показывают, раздел «Агрегаторы» тоже."""
    from src.db import agg_store

    оценки = (
        agg_store.LatestRating("RO", "wolt", "a" * 32, 8.7, 10, 120, СЕГОДНЯ),
        agg_store.LatestRating("RO", "glovo", "b" * 32, 88.0, 100, 80, СЕГОДНЯ),
    )
    monkeypatch.setattr(rp.agg_store, "units", lambda codes=None: ())
    monkeypatch.setattr(rp.agg_store, "coverage", lambda: ())
    monkeypatch.setattr(rp.agg_store, "point_countries", lambda key: frozenset())
    monkeypatch.setattr(rp.agg_store, "unit_absent", lambda: frozenset())
    monkeypatch.setattr(rp.agg_store, "open_points", lambda: ())
    monkeypatch.setattr(ragg.agg_store, "latest", lambda countries, until=None: оценки)

    вид = rp.build_agg(("RO",), until=СЕГОДНЯ, today=СЕГОДНЯ)

    assert вид is not None and set(вид.platforms) == {"wolt", "glovo"}
    assert {t.platform: (t.score.avg, t.score.scale) for t in вид.tiles} == {
        "wolt": (8.7, 10),
        "glovo": (88.0, 100),
    }
    assert вид.countries[0].scores["wolt"].avg == 8.7


@pytest.mark.parametrize("providers", [(2,), (1,), (2, 1), ()])
def test_maps_show_available_services_without_judgements(monkeypatch, providers):
    from src.db.maps_store import MapListing
    from src.ratings.maps import CountryMaps, MapScore

    build_maps = rp.build_maps
    подготовить(monkeypatch)
    monkeypatch.setattr(rp.agg_store, "units", lambda *_a: (_unit("a", "Demo-1"),))
    monkeypatch.setattr(
        rp.maps_store,
        "unit_listings",
        lambda p, units: (
            {"a": MapListing(3.4 if p == 2 else 4.7, 120, СЕГОДНЯ, "https://example.com/card")}
            if p in providers
            else {}
        ),
    )
    view = build_maps(("RO",), today=СЕГОДНЯ)
    assert view is not None
    assert [p.key for p in view.platforms] == [str(p) for p in providers]
    monkeypatch.setattr(screen.ratings_platforms, "build_maps", lambda *_a, **_k: view)
    monkeypatch.setattr(
        screen,
        "_maps",
        lambda groups, *_a: tuple(
            CountryMaps(
                name, {p: MapScore(4.7, 120, int(p in providers), 0.3) for p in (2, 1)}, СЕГОДНЯ
            )
            for name, _ in groups
        ),
    )
    html = получить(monkeypatch, "/ratings/maps")
    assert all(
        label not in html
        for label in ("Google ниже", "Данные устарели", "Нет привязки Google", "Яндекс − Google")
    )
    assert "rt-delta" not in html and "<meter" not in html and 'class="rt-stale"' not in html
    if providers:
        assert "отзывов: 120" in html and "27.10.2026" in html
        assert 'href="https://example.com/card"' in html
    else:
        assert "данных карт пока нет" in html


def test_maps_keep_zero_reviews_and_distinguish_missing_data_from_read_failure(monkeypatch):
    from src.db.errors import RatingsError
    from src.db.maps_store import MapListing

    monkeypatch.setattr(rp.agg_store, "units", lambda *_a: (_unit("a", "Demo-1"),))
    monkeypatch.setattr(
        rp.maps_store,
        "unit_listings",
        lambda p, units: (
            {"a": MapListing(0.0, 0, date(2025, 1, 1), "javascript:alert(1)")} if p == 1 else {}
        ),
    )
    view = rp.build_maps(("RO",), today=СЕГОДНЯ)
    assert view and [p.key for p in view.platforms] == ["1"]
    cell = view.rows[0].cells["1"]
    assert cell.state == coverage.UNRATED and cell.score is None
    assert cell.reviews == 0 and cell.source_url is None
    assert cell.stale is False and cell.on_date == date(2025, 1, 1)

    def failed(*_a):
        raise RatingsError("Fixture source unavailable")

    monkeypatch.setattr(rp.maps_store, "unit_listings", failed)
    assert rp.build_maps(("RO",), today=СЕГОДНЯ) is None


def test_home_map_rows_only_include_services_with_data():
    from src.web.home_ratings_block import Block, Column, MapScore

    column = Column(
        "RO",
        False,
        None,
        None,
        None,
        None,
        (
            MapScore(2, None, None, 0),
            MapScore(1, 4.7, 0.3, 120),
        ),
    )
    assert Block(columns=(column,)).map_providers == (1,)
    from dataclasses import replace

    without_reviews = replace(column, maps=(MapScore(2, None, None, 0, 1),))
    assert Block(columns=(without_reviews,)).map_providers == (2,)


def test_пиццерия_в_агрегаторах_ведёт_на_свой_экран(monkeypatch: pytest.MonkeyPatch) -> None:
    """#2341: имя в раскрытой стране — ссылка на профиль, если пиццерия есть в справочнике."""
    from src.db import directory

    monkeypatch.setattr(
        directory,
        "list_units",
        lambda **_: [directory.Unit("unit-a", "Бухарест-1", "a", (), "RO")],
    )
    html = _агрегаторы(monkeypatch)

    assert re.search(r'<a href="/units/unit-a[^"]*">Бухарест-1</a>', html)
    assert "Бухарест-2</a>" not in html  # нет в справочнике — остаётся текстом
