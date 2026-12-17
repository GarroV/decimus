"""The photo deadline belongs to the original record, never its last edit."""

from datetime import UTC, datetime, timedelta

import pytest

from src.domain.technical_photos import editable, recorded_at

INITIAL = datetime(2026, 12, 16, 9, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("age", "allowed"), [(-1, False), (0, True), (259199, True), (259200, False), (259201, False)]
)
def test_72_hour_boundary(age, allowed):
    point = {"status": "recorded", "recorded_at": INITIAL.isoformat()}
    assert editable(point, now=INITIAL + timedelta(seconds=age)) is allowed


def test_later_confirmation_cannot_extend_the_original_window():
    point = {
        "status": "recorded",
        "recorded_at": INITIAL.isoformat(),
        "confirmed_at": (INITIAL + timedelta(days=2)).isoformat(),
    }
    assert not editable(point, now=INITIAL + timedelta(days=3))


@pytest.mark.parametrize("stamp", [None, "bad", "2026-12-16T09:00:00"])
def test_unknown_or_naive_timestamp_never_grants_editing(stamp):
    point = {"status": "recorded", "confirmed_at": stamp}
    assert recorded_at(point) is None
    assert not editable(point, now=INITIAL)


def test_legacy_confirmation_is_an_immutable_fallback():
    assert editable({"status": "ok", "confirmed_at": INITIAL.isoformat()}, now=INITIAL)
    assert not editable({"status": "pending", "confirmed_at": INITIAL.isoformat()}, now=INITIAL)
