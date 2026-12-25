"""Country comparison opens analysis; history is lazy and respects the reading scope."""

# ruff: noqa: F811

import re
from dataclasses import replace
from datetime import date
from decimal import Decimal
from html import unescape
from urllib.parse import parse_qs, urlsplit

import pytest
from flask.testing import FlaskClient
from test_web_quality import MONTH, _client, ук, чтения  # noqa: F401

from src.db import maps_reviews_store, quality_read, request_memo
from src.db.reach import Reach
from src.ratings import quality_data


def test_comparison_opens_country_analysis(ук: FlaskClient) -> None:
    html = ук.get("/quality?month=2026-09&variant=compare").get_data(as_text=True)
    links = re.findall(r'<a href="([^"]+)" data-country-analysis', html)
    assert links
    assert all("variant=overview" in unescape(href) for href in links)
    assert 'data-block="rs"' in html
    assert 'data-block="audit"' in html


@pytest.mark.parametrize(
    ("key", "descending", "expected"),
    [
        ("name", False, ["Болгария", "Польша"]),
        ("name", True, ["Польша", "Болгария"]),
        ("total", False, ["Польша", "Болгария"]),
        ("total", True, ["Польша", "Болгария"]),
        ("lko", False, ["Польша", "Болгария"]),
        ("lko", True, ["Болгария", "Польша"]),
        ("rs_adj", False, ["Польша", "Болгария"]),
        ("rs_adj", True, ["Болгария", "Польша"]),
        ("audit_adj", False, ["Польша", "Болгария"]),
        ("audit_adj", True, ["Польша", "Болгария"]),
    ],
)
def test_comparison_sorts_every_column_and_keeps_missing_last(
    ук: FlaskClient, key: str, descending: bool, expected: list[str]
) -> None:
    direction = "desc" if descending else "asc"
    html = ук.get(f"/quality?month=2026-09&variant=compare&sort={key}&dir={direction}").get_data(
        as_text=True
    )
    active = html.split("<div hidden data-quality-view-store", 1)[0]
    countries = re.findall(r"data-country-analysis[^>]*>\s*<strong>([^<]+)</strong>", active)
    assert countries == expected
    header = re.search(rf'data-quality-sort="{key}"[^>]*', html).group(0)
    assert f'aria-sort="{"descending" if descending else "ascending"}"' in header
    assert "На одной шкале" not in html


def test_comparison_header_toggles_and_preserves_country_dates_and_language(
    ук: FlaskClient,
) -> None:
    html = ук.get(
        "/quality?country=PL&from=2026-09-01&to=2026-09-30&variant=compare&lang=en"
    ).get_data(as_text=True)
    for direction in ("desc", "asc"):
        href = unescape(
            re.search(r'data-quality-sort="rs_adj"[^>]*>\s*<a[^>]*href="([^"]+)"', html).group(1)
        )
        args = parse_qs(urlsplit(href).query)
        assert args["dir"] == [direction]
        assert args["country"] == ["PL"] and args["lang"] == ["en"]
        assert args["from"] == ["2026-09-01"] and args["to"] == ["2026-09-30"]
        assert args["variant"] == ["compare"]
        html = ук.get(href).get_data(as_text=True)


@pytest.mark.parametrize(
    ("lang", "title"), [("ru", "Как считается"), ("en", "How it is calculated")]
)
def test_metrics_include_an_expandable_calculation_guide(
    ук: FlaskClient, lang: str, title: str
) -> None:
    html = ук.get(f"/quality?country=PL&month=2026-09&variant=metrics&lang={lang}").get_data(
        as_text=True
    )
    guide = re.search(
        r'<details class="qa-method" id="quality-method">(.*?)</details>', html, re.S
    ).group(1)
    assert title in guide
    assert 'class="qa-formula"' in guide and "0 → 0%" in guide
    assert "20%" in guide


def test_audit_links_use_the_snapshot_and_keep_the_selected_country(monkeypatch):
    from types import SimpleNamespace

    from src.db import quality_snapshot
    from src.web import quality_page

    inputs = SimpleNamespace(
        audits={
            "pl": SimpleNamespace(inspection_id="audit-pl"),
            "bg": SimpleNamespace(inspection_id="audit-bg"),
        },
        audit_countries={"pl": "PL", "bg": "BG"},
    )
    monkeypatch.setattr(
        quality_snapshot, "find", lambda *_a, **_kw: SimpleNamespace(months={MONTH: inputs})
    )
    monkeypatch.setattr(
        quality_read, "audit_inspections", lambda *_: pytest.fail("Repeated audit read")
    )
    assert quality_page._audit_inspections(Reach("HQ", None, None), "PL", MONTH) == {
        "pl": "audit-pl"
    }


@pytest.mark.parametrize("variant", ["overview", "metrics"])
def test_country_only_loads_its_sources_and_has_expandable_metrics(
    monkeypatch: pytest.MonkeyPatch, ук: FlaskClient, variant: str
) -> None:
    original = quality_data.load_period
    scopes = []

    def load(reach, countries, months, **kwargs):
        scopes.append(tuple(countries))
        return original(reach, countries, months, **kwargs)

    monkeypatch.setattr(quality_data, "load_period", load)
    html = ук.get(f"/quality?country=PL&month=2026-09&variant={variant}").get_data(as_text=True)
    assert scopes and all(scope == ("PL",) for scope in scopes)
    # Показатели страны — выбор блока и источника ЛКО (92cbe8ee): 3 блока и 4 источника,
    # у каждого своя панель в шаблонах.
    visible = html.split("<div hidden data-quality-view-store", 1)[0]
    assert visible.count("data-quality-panel-template=") == 7
    assert "qa-others" not in html


def test_metrics_tab_keeps_methodology_and_all_source_indicators_visible(ук: FlaskClient) -> None:
    html = ук.get("/quality?country=PL&month=2026-09&variant=metrics&lang=en").get_data(
        as_text=True
    )
    visible = html.split("<div hidden data-quality-view-store", 1)[0]
    assert "qa-proposal--metrics" in visible
    assert "Metrics and methodology" in visible
    # Методика — свёрнутым блоком под страницей (92cbe8ee), источники — панелями выбора.
    assert 'class="qa-method-visible"' in html
    assert "Pizzeria total =" in html
    assert visible.count("data-quality-panel-template=") == 7
    assert all(f'data-quality-choice="{key}"' in visible for key in ("rko", "kr", "maps", "aggs"))


def test_history_has_six_months_and_denies_foreign_country(ук: FlaskClient) -> None:
    response = ук.get("/quality/history?country=PL&month=2026-09")
    assert response.status_code == 200
    data = response.get_json()
    assert len(data["months"]) == 6
    assert data["months"][-1]["month"] == MONTH.isoformat()
    assert data["months"][-1]["values"]["rko"] is not None
    assert ук.get("/quality/history?country=RU&month=2026-09").status_code == 404


def test_history_never_reads_audit_for_control(
    monkeypatch: pytest.MonkeyPatch, чтения: None
) -> None:
    for client in _client(monkeypatch, role="control", countries=("PL",)):
        response = client.get("/quality/history?country=PL&month=2026-09")
    assert response.status_code == 200
    assert all("audit" not in m["values"] for m in response.get_json()["months"])


def test_history_only_loads_units_with_an_input_for_the_missing_block(
    monkeypatch: pytest.MonkeyPatch, чтения: None
) -> None:
    reach = Reach("HQ", None, None)
    original = quality_data.load_month(reach, ("PL", "BG"), MONTH)
    current = {
        code: replace(
            c,
            units=tuple(
                replace(u, values=u.values | {"rs": None, "rs_adj": None, "total": None})
                for u in c.units
            ),
        )
        for code, c in original.items()
    }
    unit = original["PL"].units[0].dodo_id
    prior = date(2026, 8, 1)
    calls = []

    def load(reach, countries, month, **kwargs):
        calls.append((tuple(countries), month))
        return {code: (current if month == MONTH else original)[code] for code in countries}

    monkeypatch.setattr(quality_data, "_load_month", load)
    monkeypatch.setattr(
        quality_read, "history_candidates", lambda *_: {prior: frozenset({(unit, "rs")})}
    )
    result = quality_data.load_period(reach, ("PL", "BG"), (MONTH,))
    assert calls == [(("PL", "BG"), MONTH), (("PL",), prior)]
    assert next(u for u in result["PL"].units if u.dodo_id == unit).values["rs"] is not None
    assert result["BG"].values["rs"] is None


def test_map_read_is_reused_without_using_a_future_measurement(
    monkeypatch: pytest.MonkeyPatch, чтения: None
) -> None:
    later = date(2026, 10, 1)
    calls = []

    def stats(provider, *, until):
        calls.append((provider, until))
        return maps_reviews_store.MonthlyStats(
            {
                "unit": {
                    MONTH: (10, Decimal(40)),
                    later: (10, Decimal(50)),
                }
            },
            MONTH,
        )

    monkeypatch.setattr(maps_reviews_store, "monthly_stats", stats)
    with request_memo.scope():
        fresh, _ = quality_data._month_maps(later)
        old, _ = quality_data._month_maps(MONTH)
    assert fresh["Google"]["unit"][0] == 5
    assert old["Google"]["unit"][0] == 4
    assert len(calls) == 2  # Two providers, each read once for both months.
