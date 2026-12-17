"""Acceptance cannot shorten or extend the 72-hour completion window."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from src.domain.review_window import deadline, editable


def test_completion_window_boundary_and_acceptance():
    end = datetime(2026, 12, 16, 10, tzinfo=UTC)
    head = SimpleNamespace(
        finished_at=end.isoformat(),
        pushed_at=(end + timedelta(minutes=5)).isoformat(),
        revision_deadline_at=None,
        origin="field",
        retracted=False,
        is_legacy=False,
        on_review=True,
    )
    until = end + timedelta(hours=72)
    assert deadline(head) == until
    assert editable(head, now=until - timedelta(microseconds=1))
    head.on_review = False
    assert editable(head, now=until - timedelta(microseconds=1))
    assert not editable(head, now=until)
    head.revision_deadline_at = until.isoformat()
    head.finished_at = (end + timedelta(days=1)).isoformat()
    assert deadline(head) == until
    assert not editable(head, now=until)
    head.retracted = True
    assert not editable(head, now=end)
