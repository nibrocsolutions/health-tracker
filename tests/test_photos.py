from app.photos import _pace, _printed_time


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
