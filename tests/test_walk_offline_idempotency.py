"""Real signed write seam: uncertain delivery, immutable request identity and pinned rules."""

# ruff: noqa: F401, F811
import pytest
from test_web_walk_write import АУДИТОР, _нарушение, клиент

from src.domain import get_state
from src.web import walk_write


def test_offline_request_retains_suggestion_without_publishing_alias(клиент, monkeypatch):
    learned = []
    monkeypatch.setattr(walk_write, "learn", lambda *a, **kw: learned.append(kw))
    state = get_state(АУДИТОР)
    body = _нарушение(
        клиент.ссылка(),
        run_id=state.run_id,
        checklist_version=state.checklist_version,
        request_id="dictionary-candidate",
        words="Synthetic observation",
        suggested={
            "code": "CLN05",
            "zone": "hot_kitchen",
            "level": "D1",
            "confidence": 0.8,
            "via": "model",
        },
    )
    assert клиент.запись(**body).status_code == 200
    assert learned == []
    assert get_state(АУДИТОР).findings[0].suggested_code == "CLN05"


def test_retry_after_lost_ack_commits_one_finding(клиент):
    state = get_state(АУДИТОР)
    body = _нарушение(
        клиент.ссылка(),
        run_id=state.run_id,
        checklist_version=state.checklist_version,
        request_id="offline-stable-client-id",
    )
    assert клиент.запись(**body).status_code == 200
    assert клиент.запись(**body).status_code == 200
    assert len(get_state(АУДИТОР).findings) == 1
    assert клиент.запись(**(body | {"text": "Other device revision"})).status_code == 409
    assert get_state(АУДИТОР).findings[0].text == body["text"]


@pytest.mark.parametrize(
    "change", [{"checklist_version": "unknown-version"}, {"run_id": "other-run"}]
)
def test_unknown_run_or_rules_never_commits(клиент, change):
    state = get_state(АУДИТОР)
    body = (
        _нарушение(
            клиент.ссылка(),
            run_id=state.run_id,
            checklist_version=state.checklist_version,
            request_id="offline-version-check",
        )
        | change
    )
    assert клиент.запись(**body).status_code == 409
    assert not get_state(АУДИТОР).findings
