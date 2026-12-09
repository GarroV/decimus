"""Real ratings template, synthetic source records; filters and drill-down links."""

import re
from datetime import date
from html import unescape
from urllib.parse import parse_qs, urlsplit

import pytest
from ratings_page import подготовить, получить

from src.db import ratings_read as read
from src.db.errors import RatingsError


def prepare(monkeypatch):
    подготовить(monkeypatch)
    monkeypatch.setattr(
        read,
        "source_rating_periods",
        lambda **_: (
            read.SourceRatingPeriod(
                "a" * 32,
                "Demo A",
                "RS",
                "rko",
                date(2026, 9, 7),
                date(2026, 9, 13),
                97,
                "Published",
                2,
            ),
        ),
    )
    monkeypatch.setattr(read, "score_facts", lambda **_: ())
    monkeypatch.setattr(
        read,
        "collection_facts",
        lambda **_: (
            read.CollectionFact(
                "a" * 32, "Demo A", "RS", date(2026, 9, 7), date(2026, 9, 13), 0, 4
            ),
        ),
    )


def test_matrix_scores_and_week_country_drilldown_keep_scope(monkeypatch):
    prepare(monkeypatch)
    html = получить(monkeypatch, "/ratings/matrix?group=country&value=RS&scope=all")
    assert "data-ratings-matrix" in html and "97,00" in html
    links = [unescape(h) for h in re.findall(r'href="([^"]+)"', html)]
    target = next(h for h in links if h.startswith("/ratings/rko?") and "2026-09-07" in h)
    query = parse_qs(urlsplit(target).query)
    assert query["period"] == ["2026-09-07..2026-09-13"]
    assert query["value"] == ["RS"] and query["scope"] == ["all"]
    assert all("\n" not in h for h in links)


@pytest.mark.parametrize("mode,text", [("units", "97,00"), ("restaurant", "0"), ("delivery", "4")])
def test_modes_keep_selection_and_have_actual_values(monkeypatch, mode, text):
    prepare(monkeypatch)
    html = получить(monkeypatch, f"/ratings/matrix?matrix_view={mode}&group=country&value=RS")
    assert f'data-matrix-view="{mode}"' in html and "Demo A" in html
    assert f'name="matrix_view" value="{mode}"' in html
    assert re.search(rf'<a[^>]*aria-label="[^"]*">{text}</a>', html)
    if mode != "units":
        assert "Доля пиццерий с отчётами" in html
        assert ("0,0%" if mode == "restaurant" else "100,0%") in html


def test_non_hq_no_developer_column_and_failure_is_not_empty_or_zero(monkeypatch):
    prepare(monkeypatch)
    html = получить(monkeypatch, "/ratings/matrix", tenant="GE")
    assert "rm-dev-col" not in html

    def fail(**_):
        raise RatingsError("synthetic unavailable collection")

    monkeypatch.setattr(read, "collection_facts", fail)
    html = получить(monkeypatch, "/ratings/matrix?matrix_view=delivery")
    assert "Не удалось загрузить сводную таблицу" in html
    assert "data-ratings-matrix" not in html
