"""Signed conflict replacement preserves both revisions and refuses a moving source."""

# ruff: noqa: F401, F811
from uuid import uuid4

import pytest
from test_web_walk_write import АУДИТОР, ДРУГОЙ_JPEG, _нарушение, клиент

from src.domain import get_state
from src.domain.revisions import finding_revision


def replacement(client):
    first = client.ссылка()
    assert client.запись(**_нарушение(first, text="Server revision")).status_code == 200
    state = get_state(АУДИТОР)
    local = client.ссылка(ДРУГОЙ_JPEG)
    return {
        "op": "resolve",
        "run_id": state.run_id,
        "n": state.findings[0].n,
        "code": "CLN05",
        "zone": "hot_kitchen",
        "level": "D1",
        "text": "Local revision",
        "request_id": uuid4().hex,
        "source_revision": finding_revision(state.findings[0]),
        "new_refs": [local],
        "remove_photos": [first],
        "confirmed": True,
        "resolution_context": {
            "client_id": "device-B",
            "checklist_version": state.checklist_version,
            "words": "Local written observation",
        },
    }


def test_explicit_replace_retains_before_after_and_is_idempotent(клиент):
    body = replacement(клиент)
    assert клиент.запись(**body).status_code == 200
    assert клиент.запись(**body).status_code == 200
    state = get_state(АУДИТОР)
    assert len(state.findings) == 1
    assert state.findings[0].text == "Local revision"
    event = state.finding_history[-1]
    assert event["before"]["text"] == "Server revision"
    assert event["before"]["photos"] == body["remove_photos"]
    assert event["after"][0]["photos"] == body["new_refs"]
    assert event["human_resolution"]["words"] == "Local written observation"
    assert клиент.запись(**(body | {"text": "Different request"})).status_code == 409


@pytest.mark.parametrize("failure", ["confirmation", "version", "concurrent_edit"])
def test_conflict_choice_cannot_overwrite_an_unreviewed_revision(клиент, failure):
    body = replacement(клиент)
    if failure == "confirmation":
        body["confirmed"] = False
    elif failure == "version":
        body["resolution_context"]["checklist_version"] = "unknown-version"
    else:
        assert клиент.запись(op="edit", n=body["n"], text="Third device").status_code == 200
    expected = 422 if failure == "confirmation" else 409
    assert клиент.запись(**body).status_code == expected
    assert get_state(АУДИТОР).findings[0].text == (
        "Third device" if failure == "concurrent_edit" else "Server revision"
    )
