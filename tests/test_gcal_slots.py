from datetime import UTC, date, datetime, timedelta

import pytest

from src.gcal.slots import SlotError, SlotPolicy, choose_slot, timed_body

DUE = date(2026, 12, 24)
ZONE = "Europe/Paris"


def busy(start="2026-12-24T09:00:00+01:00", end="2026-12-24T10:00:00+01:00", **extra):
    return {"id": "other", "start": {"dateTime": start}, "end": {"dateTime": end}, **extra}


def test_preferred_and_first_continuous_hour():
    assert choose_slot(DUE, ZONE, [])[0].hour == 9
    assert choose_slot(DUE, ZONE, [busy()])[0].hour == 8
    slot = choose_slot(DUE, ZONE, [busy("2026-12-24T07:00:00+01:00", "2026-12-24T09:30:00+01:00")])
    assert slot[0].hour == 9 and slot[0].minute == 30


def test_all_day_busy_and_malformed_are_not_free():
    with pytest.raises(SlotError, match="conflict"):
        choose_slot(DUE, ZONE, [{"start": {"date": "2026-12-23"}, "end": {"date": "2026-12-25"}}])
    with pytest.raises(SlotError, match="invalid"):
        choose_slot(DUE, ZONE, [{"start": {}}])


@pytest.mark.parametrize(
    "extra", [{"status": "cancelled"}, {"transparency": "transparent"}, {"freeBusyStatus": "free"}]
)
def test_nonbusy_ignored(extra):
    assert choose_slot(DUE, ZONE, [busy(**extra)])[0].hour == 9


def test_self_and_window_boundaries_and_configuration():
    assert choose_slot(DUE, ZONE, [busy(id="self")], own_id="self")[0].hour == 9
    events = [
        busy("2026-12-24T07:00:00+01:00", "2026-12-24T08:00:00+01:00"),
        busy("2026-12-24T17:00:00+01:00", "2026-12-25T09:00:00+01:00"),
    ]
    assert choose_slot(DUE, ZONE, events)[0].hour == 9
    assert choose_slot(DUE, ZONE, [], policy=SlotPolicy(10, 18, 11))[0].hour == 11


@pytest.mark.parametrize(
    "day,zone,expected",
    [
        (date(2026, 3, 29), "Europe/Paris", 1380),
        (date(2026, 10, 25), "Europe/Paris", 1500),
        (DUE, "Asia/Tokyo", 1440),
    ],
)
def test_previous_day_nine_including_dst(day, zone, expected):
    start, end = choose_slot(day, zone, [])
    body = timed_body(title="test", description="link", start=start, end=end, timezone=zone)
    minutes = body["reminders"]["overrides"][0]["minutes"]
    assert minutes == expected
    reminder = (start.astimezone(UTC) - timedelta(minutes=minutes)).astimezone(start.tzinfo)
    assert reminder.date() == day - timedelta(days=1) and reminder.hour == 9
    assert datetime.fromisoformat(body["start"]["dateTime"]) == start


def test_out_of_range_calendar_dates_are_invalid_not_a_crash():
    """Year-1 or year-9999 instants overflow on conversion; that is bad input, not a pass crash."""
    edge = busy("0001-01-01T00:00:00+05:00", "0001-01-01T01:00:00+05:00")
    with pytest.raises(SlotError, match="invalid"):
        choose_slot(DUE, ZONE, [edge])
    with pytest.raises(SlotError, match="invalid"):
        choose_slot(
            DUE,
            "Asia/Tokyo",
            [{"start": {"date": "0001-01-01"}, "end": {"date": "0001-01-02"}}],
        )
