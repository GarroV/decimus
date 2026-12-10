"""Explicit answers, immutable snapshots and staff-only entry points (synthetic content)."""

from __future__ import annotations

from typing import Any

import pytest

from src.domain import additional_checklists as rules
from src.domain.permissions import role_may
from src.domain.tenants import HQ_TENANT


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
