"""Our audits: actual ratings routes, scoped drilldown, permissions and empty states."""

import html as html_module
import re
from datetime import date, datetime, timezone
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import pytest
from test_web_ratings_d746 import page_html, surface

from src.db.errors import DbError
from src.db.inspection_violations import Coverage, Finding
from src.domain import item_label
from src.ratings.periods import month_period
from src.web import inspection_violations as audit


def finding(n, country="AA", *, code="CLN01", version="v1", day=date(2026, 10, 6)):
    return Finding(
        str(UUID(int=n)),
        str(UUID(int=100 + n)),
        str(UUID(int=200 if country == "AA" else 201)),
        "Demo-" + country,
        country,
        day,
        version,
        code,
        "Saved observation",
        datetime(2026, 12, 1, tzinfo=timezone.utc),
    )


def adapters(monkeypatch, *, rows=None, failure=False):
    rows = rows if rows is not None else (finding(1), finding(2), finding(3, "BB"))
    calls = []

    def read(**kw):
        calls.append(kw)
        if failure:
            raise DbError("Unavailable")
        selected = tuple(
            r
            for r in rows
            if r.country in kw["countries"]
            and kw["begin"] <= r.day <= kw["end"]
            and (kw["reach"].countries is None or r.country in kw["reach"].countries)
        )
        return selected, Coverage(len(selected), len({r.country for r in selected}))

    monkeypatch.setattr(audit.store, "load", read)
    monkeypatch.setattr(audit, "sources", lambda: None)
    monkeypatch.setattr(
        audit.info_titles,
        "item_texts",
        lambda version, **_: (
            item_label.from_csv(
                [
                    {
                        "id": "CLN01",
                        "process_en": "Tidiness",
                        "process_ru": "Порядок",
                        "question_en": "Synthetic requirement " + version,
                        "question_ru": "Учебное требование " + version,
                    }
                ]
            ),
            "found",
        ),
    )
    return calls


@pytest.mark.parametrize("lang,label", [("en", "Our audits"), ("ru", "Наши проверки")])
def test_audit_tab_preserves_filters_and_opens_own_source_checks(monkeypatch, lang, label):
    with surface(monkeypatch, lang=lang) as (client, _):
        calls = adapters(monkeypatch)
        address = f"/ratings/violations?period=2026-Q4&lang={lang}&kind=audit&countries=AA"
        html = page_html(client, address)
        assert label in html
        assert ("Synthetic requirement v1" if lang == "en" else "Учебное требование v1") in html
        assert all(c["countries"] == ("AA",) for c in calls)
        assert "Demo-BB" not in html
        view = audit.load(
            reach=calls[0]["reach"],
            countries=("AA",),
            period=month_period(2026, 10),
            previous=None,
            criterion=None,
            lang=lang,
        )
        assert view.view.total_cases == 2 and view.view.rows[0].share == 100
        opened = page_html(client, address + "&criterion=" + view.view.rows[0].key)
        assert "rt-violation-detail" in opened
        assert f"/inspections/{UUID(int=101)}" in opened
        assert f"/units/{UUID(int=200)}" in opened
        assert "Demo-BB" not in opened
        assert "saved source data contains no photos" not in opened


def test_audit_scope_and_empty_state_do_not_claim_zero_problems(monkeypatch):
    with surface(monkeypatch, saved=()) as (client, _):
        adapters(monkeypatch, rows=())
        html = page_html(
            client, "/ratings/violations?kind=audit&period=2026-Q4&lang=en&countries=BB"
        )
        assert "No accepted audits" in html and "rt-violations-table" not in html


def test_read_failure_is_not_presented_as_no_audits(monkeypatch):
    with surface(monkeypatch) as (client, _):
        adapters(monkeypatch, failure=True)
        html = page_html(client, "/ratings/violations?kind=audit&period=2026-Q4&lang=en")
        assert "could not be loaded" in html and "No accepted audits" not in html


def test_ratings_only_role_cannot_read_audit_findings(monkeypatch):
    with surface(monkeypatch, role="control") as (client, _):
        calls = adapters(monkeypatch)
        assert client.get("/ratings/violations?kind=audit").status_code == 404
        html = page_html(client, "/ratings/violations?kind=rs&lang=en&period=2026-Q4")
        assert "Our audits" not in html and calls == []


def test_versions_and_unclassified_legacy_records_are_not_merged(monkeypatch):
    adapters(monkeypatch)
    rows = (
        finding(1),
        finding(2, version="v2"),
        finding(3, code="LEGACY"),
        finding(4, code="LEGACY"),
    )
    facts = audit.facts(rows, "en")
    assert len({f.criterion_id for f in facts}) == 4
    assert facts[0].text == "Tidiness 1 — Synthetic requirement v1"
    assert facts[1].text == "Tidiness 1 — Synthetic requirement v2"
    assert facts[2].text == "Saved observation"


def test_switching_from_rs_actual_period_to_audits_drops_rating_specific_context(monkeypatch):
    with surface(monkeypatch) as (client, _):
        adapters(monkeypatch)
        html = page_html(
            client,
            "/ratings/violations?kind=rs&lang=en&period=2026-10-01..2026-10-15"
            "&actual_period=rs&period_context=2026-Q4&countries=AA",
        )
        tab = html_module.unescape(re.search(r'<a href="([^"]+)"[^>]*>Our audits</a>', html)[1])
        query = parse_qs(urlparse(tab).query)
        assert query["kind"] == ["audit"] and query["countries"] == ["AA"]
        assert "actual_period" not in query
        result = page_html(client, tab)
        assert "Synthetic requirement v1" in result
