"""Explicit answers, immutable snapshots and staff-only entry points (synthetic content)."""

from __future__ import annotations

from datetime import UTC
from html.parser import HTMLParser
from string import Formatter
from typing import Any

import pytest

from src.domain import additional_checklists as rules
from src.domain.permissions import role_may
from src.domain.tenants import HQ_TENANT


def test_feature_translations_cover_registered_languages_and_english_fallback() -> None:
    from src.web.texts import UI_LANGS
    from src.web.texts_additional import ADDITIONAL_TEXTS, texts

    for translations in ADDITIONAL_TEXTS.values():
        assert set(translations) == set(UI_LANGS)
        placeholders = {field for _, field, _, _ in Formatter().parse(translations["en"]) if field}
        for value in translations.values():
            assert value.strip()
            assert {field for _, field, _, _ in Formatter().parse(value) if field} == placeholders
    assert texts("unknown-language") == texts("en")


def spec() -> dict[str, Any]:
    return {
        "title": "Test questionnaire",
        "description": "",
        "context_label": "Platform",
        "groups": [
            {
                "title": "Checks",
                "items": [
                    {
                        "id": "test_1",
                        "title": "Test item",
                        "kind": "status",
                        "required": True,
                        "hint": "",
                        "example": "",
                        "references": [],
                    }
                ],
            }
        ],
    }


def test_snapshot_survives_later_edits() -> None:
    original = spec()
    frozen = rules.snapshot(original)
    original["groups"][0]["items"][0]["title"] = "Changed"
    assert frozen["groups"][0]["items"][0]["title"] == "Test item"


@pytest.mark.parametrize("status", ["issue", "not_checked", "na"])
def test_negative_or_skipped_answers_require_reason(status: str) -> None:
    assert rules.missing(spec(), {"test_1": {"status": status}}) == ["test_1"]
    assert rules.missing(spec(), {"test_1": {"status": status, "comment": "Observed detail"}}) == []


def test_unanswered_is_distinct_from_ok() -> None:
    assert rules.missing(spec(), {}) == ["test_1"]
    assert rules.missing(spec(), {"test_1": {"status": "ok"}}) == []


def test_duplicate_codes_cannot_overwrite_answers() -> None:
    value = spec()
    value["groups"][0]["items"] *= 2
    with pytest.raises(rules.Refused):
        rules.definition(value)


def test_empty_draft_allowed_but_not_published() -> None:
    value = {**spec(), "groups": []}
    assert rules.definition(value)["groups"] == []
    with pytest.raises(rules.Refused, match="empty"):
        rules.snapshot(value)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "not a number"])
def test_invalid_numeric_answer(value: str) -> None:
    with pytest.raises(rules.Refused, match="number"):
        rules.answer({"kind": "number"}, {"value": value})


def test_required_number_allows_zero() -> None:
    value = spec()
    value["groups"][0]["items"][0]["kind"] = "number"
    row = rules.answer({"kind": "number"}, {"value": "0"})
    assert rules.missing(value, {"test_1": row}) == []


@pytest.mark.parametrize("role", ["admin", "auditor", "superadmin", "control"])
def test_partner_cannot_receive_internal_permissions(role: str) -> None:
    for action in ("view.additional", "additional.read", "additional.conduct", "additional.manage"):
        assert not role_may(role, "partner-test", action)


def test_hq_control_conducts_without_editing_templates() -> None:
    assert role_may("control", HQ_TENANT, "additional.conduct")
    assert not role_may("control", HQ_TENANT, "additional.manage")
    assert not role_may("guest", HQ_TENANT, "additional.conduct")


def test_web_partner_cannot_open_page_api_or_image(monkeypatch: pytest.MonkeyPatch) -> None:
    from web_harness import войти, подменить_двери, собрать

    from src.db import additional_checklists as store

    подменить_двери(monkeypatch, tenant="partner-test", role="admin")
    monkeypatch.setattr(store, "catalogue", lambda **_: pytest.fail("partner reached storage"))
    client = собрать(tenant="default").test_client()
    assert войти(client).status_code == 302
    assert client.get("/additional").status_code == 404
    assert client.get("/admin/additional").status_code == 404
    assert client.get("/additional/images/11111111-1111-1111-1111-111111111111").status_code == 404
    assert (
        client.post(
            "/additional/api", json={"op": "boot"}, headers={"Origin": "http://localhost"}
        ).status_code
        == 404
    )


def test_builder_page_uses_platform_shell(monkeypatch: pytest.MonkeyPatch) -> None:
    from web_harness import войти, подменить_двери, собрать

    подменить_двери(monkeypatch, tenant=HQ_TENANT, role="developer")
    client = собрать(tenant="default").test_client()
    войти(client)
    response = client.get("/admin/additional")
    assert response.status_code == 200
    assert b"additional-app" in response.data


def test_import_preserves_source_questions_without_treating_observations_as_answers() -> None:
    from tools.import_additional_workbook import build

    rows = {5: {"B": "Sample group"}, 6: {"B": "Sample question", "C": "Example observation"}}
    result = build(rows, {"title": "Sample", "groups": [{"row": 5, "items": [6]}]})
    assert result["groups"][0]["items"][0]["example"] == "Example observation"
    assert rules.missing(result, {}) == ["source_6"]


def test_period_uses_inclusive_dates_and_calendar_midnights_across_dst() -> None:
    first, until = rules.period_bounds("2026-03-29", "2026-03-29", zone="Europe/Belgrade")
    assert first is not None and until is not None
    assert first.isoformat() == "2026-03-29T00:00:00+01:00"
    assert until.isoformat() == "2026-03-30T00:00:00+02:00"
    assert (until.astimezone(UTC) - first.astimezone(UTC)).total_seconds() == 23 * 3600


@pytest.mark.parametrize(
    ("first", "last"),
    [
        ("2026-12-11", "2026-12-10"),
        ("bad", ""),
        (None, ""),
        ("20261210", ""),
    ],
)
def test_invalid_period_is_refused(first: Any, last: Any) -> None:
    with pytest.raises(rules.Refused, match="period"):
        rules.period_bounds(first, last)


@pytest.mark.parametrize("role", ["developer", "control"])
def test_additional_navigation_is_under_checks_without_opening_control_audits(
    monkeypatch: pytest.MonkeyPatch, role: str
) -> None:
    from web_harness import войти, подменить_двери, собрать

    class Links(HTMLParser):
        def __init__(self) -> None:
            super().__init__()
            self.links: list[dict[str, Any]] = []

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            if tag == "a":
                self.links.append(dict(attrs))

    подменить_двери(monkeypatch, tenant=HQ_TENANT, role=role)
    client = собрать(tenant="default").test_client()
    войти(client)
    result = client.get("/additional")
    assert result.status_code == 200
    html = result.get_data(as_text=True)
    links = Links()
    links.feed(html)
    desktop = [
        a
        for a in links.links
        if a.get("href", "").startswith("/additional?") and "sidenav__" in a.get("class", "")
    ]
    assert len(desktop) == 1
    assert "sidenav__subitem" in desktop[0]["class"]
    branch = html.split('<details class="sidenav__checks"', 1)[1].split("</details>", 1)[0]
    assert " open" in branch.split(">", 1)[0]
    assert ('href="/inspections?' in branch) == (role != "control")
    assert ('href="/inspections/technical?' in branch) == (role != "control")
    assert b"additional-registry.js" in result.data
