"""The Lo Tide 5K on March 13, 2027, and the marks Rob and Jenny are trying to beat."""

import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.advent import COMPANIONS
from app.models import DayLog, Person, Workout

RACE_NAME = "Lo Tide 5K"
RACE_DATE = date(2027, 3, 13)
RACE_PLACE = "Carolina Beach"
FIVE_K_MILES = 3.1
BEST_MINUTES = 56.37
BEST_PACE = 18.18
# A 5K is about 3.1 miles. A little long still counts. A 10K does not.
FIVE_K_LOW = 3.0
FIVE_K_HIGH = 3.4

_PACE = re.compile(r"^(\d{1,2}):(\d{2})/(mi|km)$")


def race_summary(db: Session, today: date) -> dict:
    people: dict[str, Person] = {}
    for person in db.scalars(select(Person).order_by(Person.id)):
        people.setdefault(person.name.strip().casefold(), person)

    companions = []
    for name in COMPANIONS:
        person = people.get(name.casefold())
        companions.append(_person_goal(db, name, person))

    days_left = (RACE_DATE - today).days
    return {
        "name": RACE_NAME,
        "date": RACE_DATE.isoformat(),
        "place": RACE_PLACE,
        "today": today.isoformat(),
        "days_left": days_left,
        "race_day": days_left == 0,
        "finished": days_left < 0,
        "five_k_miles": FIVE_K_MILES,
        "best_minutes": BEST_MINUTES,
        "best_pace": BEST_PACE,
        "people": companions,
    }


def _person_goal(db: Session, fallback: str, person: Person | None) -> dict:
    if person is None:
        return {
            "name": fallback,
            "found": False,
            "longest_miles": 0,
            "reached_five_k": False,
            "best_minutes": None,
            "best_pace": None,
            "best_pace_label": None,
            "beat_time": False,
            "beat_pace": False,
            "efforts": [],
        }
    rows = db.scalars(
        select(DayLog)
        .where(DayLog.person_id == person.id)
        .options(selectinload(DayLog.workouts))
        .order_by(DayLog.logged_on, DayLog.id)
    ).all()
    efforts = []
    longest = 0.0
    best_minutes = None
    best_pace = None
    best_pace_label = None
    for day in rows:
        for workout in day.workouts:
            miles = workout.distance_mi if workout.distance_mi and workout.distance_mi > 0 else None
            if miles is None:
                continue
            if miles > longest:
                longest = miles
            if not FIVE_K_LOW <= miles <= FIVE_K_HIGH:
                continue
            pace = _pace_per_mile(workout.pace, workout.minutes, miles)
            effort = {
                "date": day.logged_on.isoformat(),
                "activity": workout.activity or "Movement",
                "miles": _num(miles),
                "minutes": workout.minutes,
                "pace": workout.pace,
                "pace_per_mile": _num(pace) if pace is not None else None,
            }
            efforts.append(effort)
            if workout.minutes and (best_minutes is None or workout.minutes < best_minutes):
                best_minutes = workout.minutes
            if pace is not None and (best_pace is None or pace < best_pace):
                best_pace = pace
                best_pace_label = workout.pace or _pace_label(pace)
    efforts.sort(key=lambda item: item["date"], reverse=True)
    longest = _num(longest)
    return {
        "name": person.name,
        "found": True,
        "longest_miles": longest,
        "reached_five_k": longest >= FIVE_K_MILES,
        "best_minutes": best_minutes,
        "best_pace": _num(best_pace) if best_pace is not None else None,
        "best_pace_label": best_pace_label,
        "beat_time": best_minutes is not None and best_minutes < BEST_MINUTES,
        "beat_pace": best_pace is not None and best_pace < BEST_PACE,
        "efforts": efforts[:8],
    }


def _pace_per_mile(pace: str | None, minutes: int | None, miles: float) -> float | None:
    parsed = _parse_pace(pace)
    if parsed is not None:
        return parsed
    if minutes and miles:
        return minutes / miles
    return None


def _parse_pace(pace: str | None) -> float | None:
    if not pace:
        return None
    match = _PACE.fullmatch(pace.strip().lower())
    if match is None:
        return None
    minutes = int(match.group(1)) + int(match.group(2)) / 60
    if match.group(3) == "km":
        minutes *= 1.609344
    return minutes


def _pace_label(pace: float) -> str:
    whole = int(pace)
    seconds = int(round((pace - whole) * 60))
    if seconds == 60:
        whole += 1
        seconds = 0
    return f"{whole}:{seconds:02d}/mi"


def _num(value: float) -> float:
    return round(float(value) + 1e-9, 2)
