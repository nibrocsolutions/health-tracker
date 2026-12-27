from datetime import datetime

from app.photos import _minutes, _pace, _parse, _printed_date, _printed_time


def test_printed_time_range_is_used_before_a_saved_time():
    clock, minutes = _printed_time("Outdoor Walk\n7:40 AM - 8:15 AM\n131 CAL")
    assert clock == (7, 40)
    assert minutes == 35


def test_a_single_printed_time_has_no_duration():
    clock, minutes = _printed_time("Outdoor Walk at 6:05 PM")
    assert clock == (18, 5)
    assert minutes is None


def test_a_time_without_am_or_pm_is_not_a_clock():
    clock, minutes = _printed_time("9:41\nOutdoor Walk\n32:15")
    assert clock is None
    assert minutes is None


def test_pace_is_not_treated_as_the_workout_clock():
    assert _printed_time("Pace 10:32 /MI\nOutdoor Walk") == (None, None)
    assert _pace("Average Pace 10:32 /MI") == "10:32/mi"
    assert _pace("5'17\" /km") == "5:17/km"


def test_morning_to_afternoon_range():
    clock, minutes = _printed_time("11:50 - 12:10 PM")
    assert clock == (11, 50)
    assert minutes == 20


def test_printed_header_date_is_the_day_before_the_share():
    shared = datetime(2026, 12, 2, 10, 16)
    text = "Tue, Dec 1\nOutdoor Walk\n7:53 AM-8:29 AM"
    assert _printed_date(text, shared) == datetime(2026, 12, 1).date()
    assert _printed_date("December 1, 2025", shared) == datetime(2025, 12, 1).date()
    assert _printed_date("12/1/26", shared) == datetime(2026, 12, 1).date()
    january = datetime(2027, 1, 3, 9, 0)
    assert _printed_date("Tue, Dec 1", january) == datetime(2026, 12, 1).date()


def test_a_distance_or_clock_is_not_a_printed_date():
    shared = datetime(2026, 12, 2, 10, 16)
    assert _printed_date("1.90 MI\n0:35:40\n7:53 AM-8:29 AM\n119BPM", shared) is None
    assert _printed_date("Yesterday", shared) == datetime(2026, 12, 1).date()


def test_workout_seconds_and_decimal_minutes_are_kept():
    assert _minutes(["Outdoor Walk", "0:56:05", "3.10 MI"], "Outdoor Walk 0:56:05 3.10 MI") == 56 + 5 / 60
    assert _minutes(["Outdoor Walk", "56.05 MIN"], "Outdoor Walk 56.05 MIN") == 56.05
    assert _minutes(["Time", "56:05", "3.10 MI"], "Time 56:05 3.10 MI") == 56 + 5 / 60
    assert _minutes(["Duration 56:05"], "Duration 56:05") == 56 + 5 / 60
    parsed = _parse("Outdoor Walk\n0:56:05\n3.10 MI\n18:05 /MI")
    assert parsed[3] == 56 + 5 / 60


def test_split_calories_and_quote_pace_from_a_dark_card():
    parsed = _parse("Tue, Dec 1\nOutdoor Walk\n13 1CAL 188CAL\n1.90 MI")
    assert parsed[0] == "Outdoor Walk"
    assert parsed[1] == 131
    assert _pace("18°41\" /MI") == "18:41/mi"
