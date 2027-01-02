"""Prepared clients share one finalization gate with legacy, bot and PDF snapshots."""

# ruff: noqa: F401, F811
import pytest
from test_web_walk_write import АУДИТОР, _нарушение, клиент

from src.bot.sidecar import mark_handed_over
from src.domain import get_state, handed_over, score
from src.domain.offline import OfflinePending, assert_reconciled, clients
from src.domain.revision import revision
from src.report import build_pdf


def identity(client_id="device-A"):
    state = get_state(АУДИТОР)
    return {
        "client_id": client_id,
        "run_id": state.run_id,
        "checklist_version": state.checklist_version,
    }


def complete(client_id="device-A", request_ids=None, completion_id="completion-1"):
    return {
        **identity(client_id),
        "op": "offline_complete",
        "cycle": 1,
        "completion_id": completion_id,
        "manifest": {
            "revision": revision(get_state(АУДИТОР)),
            "request_ids": request_ids or [],
            "keep_server": [],
        },
    }


def test_prepare_blocks_every_finalizer_until_ack_and_pinned_engine_review(клиент):
    assert клиент.запись(op="offline_prepare", **identity()).status_code == 200
    with pytest.raises(OfflinePending):
        mark_handed_over(АУДИТОР, 0)
    assert not handed_over(АУДИТОР)
    with pytest.raises(OfflinePending):
        build_pdf(АУДИТОР)
    state = get_state(АУДИТОР)
    assert (
        клиент.запись(
            **_нарушение(
                клиент.ссылка(),
                run_id=state.run_id,
                checklist_version=state.checklist_version,
                request_id="finding-A",
            )
        ).status_code
        == 200
    )
    assert клиент.запись(**complete(request_ids=["missing-material"])).status_code == 409
    assert clients(АУДИТОР)[0]["status"] == "open"
    body = complete(request_ids=["finding-A"])
    assert клиент.запись(**body).status_code == 200
    assert клиент.запись(**body).status_code == 200
    assert_reconciled(АУДИТОР)
    # The official number remains the existing pinned engine's result, without AI.
    assert score(АУДИТОР).pct == 99.5
    mark_handed_over(АУДИТОР, 1)
    assert handed_over(АУДИТОР)


def test_two_clients_and_a_changed_review_cannot_close_silently(клиент):
    for name in ("device-A", "device-B"):
        assert клиент.запись(op="offline_prepare", **identity(name)).status_code == 200
    stale = complete()
    assert клиент.запись(**_нарушение(клиент.ссылка())).status_code == 200
    assert клиент.запись(**stale).status_code == 409
    assert клиент.запись(**complete()).status_code == 200
    with pytest.raises(OfflinePending):
        assert_reconciled(АУДИТОР)
    assert (
        клиент.запись(
            op="offline_abandon", reason="lost_device", confirmed=False, **identity("device-B")
        ).status_code
        == 422
    )
    assert (
        клиент.запись(
            op="offline_abandon", reason="lost_device", confirmed=True, **identity("device-B")
        ).status_code
        == 200
    )
    assert_reconciled(АУДИТОР)


def test_closed_client_requires_explicit_reopen_and_rejects_old_cycle(клиент):
    assert клиент.запись(op="offline_prepare", **identity()).status_code == 200
    body = complete()
    assert клиент.запись(**body).status_code == 200
    assert (
        клиент.запись(op="offline_prepare", reopen=True, confirmed=True, **identity()).status_code
        == 200
    )
    assert клиент.запись(**body).status_code == 409
    with pytest.raises(OfflinePending):
        assert_reconciled(АУДИТОР)
