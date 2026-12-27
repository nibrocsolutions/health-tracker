"""The Lo Tide 5K on March 13, 2027, and Rob and Jenny's best 5K time and pace."""

import re
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.advent import COMPANIONS
from app.models import DayLog, Person, Workout

RACE_NAME = "Lo Tide 5K"
RACE_DATE = date(2027, 3, 13)
TRAINING_START = date(2026, 12, 25)
RACE_PLACE = "Carolina Beach"
FIVE_K_MILES = 3.1


def race_summary(db: Session, today: date) -> dict:
    people: dict[str, Person] = {}
    for person in db.scalars(select(Person).order_by(Person.id)):
        people.setdefault(person.name.strip().casefold(), person)

    companions = []
    found = []
    for name in COMPANIONS:
        person = people.get(name.casefold())
        companions.append(_person_goal(db, name, person))
        if person is not None:
            found.append((person.name, person))

    days_left = (RACE_DATE - today).days
    return {
        "name": RACE_NAME,
        "date": RACE_DATE.isoformat(),
        "start": TRAINING_START.isoformat(),
        "place": RACE_PLACE,
        "today": today.isoformat(),
        "days_left": days_left,
        "race_day": days_left == 0,
        "finished": days_left < 0,
        "five_k_miles": FIVE_K_MILES,
        "people": companions,
        "leaders": _leaders(companions),
        "days": _calendar(db, found, today),
    }


def _person_goal(db: Session, fallback: str, person: Person | None) -> dict:
    empty = {
        "name": fallback,
        "found": False,
        "longest_miles": 0,
        "reached_five_k": False,
        "best_minutes": None,
        "best_pace": None,
        "best_pace_label": None,
        "efforts": [],
    }
    if person is None:
        return empty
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
        workouts = sorted(day.workouts, key=lambda workout: workout.id)
        for workout in workouts:
            miles = _miles(workout)
            if miles is not None and miles > longest:
                longest = miles
        for workout in workouts:
            miles = _miles(workout)
            if miles is None or miles < FIVE_K_MILES:
                continue
            five_k_minutes, five_k_pace, five_k_pace_label = _five_k_split(workout.minutes, miles, workout.pace)
            efforts.append(
                {
                    "date": day.logged_on.isoformat(),
                    "activity": workout.activity or "Movement",
                    "miles": _num(miles),
                    "minutes": workout.minutes,
                    "five_k_minutes": five_k_minutes,
                    "five_k_pace": five_k_pace,
                    "five_k_pace_label": five_k_pace_label,
                    "pace": workout.pace,
                    "pace_per_mile": five_k_pace,
                    "taken_at": workout.taken_at,
                }
            )
            if five_k_minutes is not None and (best_minutes is None or five_k_minutes < best_minutes):
                best_minutes = five_k_minutes
            if five_k_pace is not None and (best_pace is None or five_k_pace < best_pace):
                best_pace = five_k_pace
                best_pace_label = five_k_pace_label
    efforts.sort(key=lambda item: item["date"], reverse=True)
    longest = _num(longest)
    return {
        "name": person.name,
        "found": True,
        "longest_miles": longest,
        "reached_five_k": longest >= FIVE_K_MILES,
        "best_minutes": best_minutes,
        "best_pace": best_pace,
        "best_pace_label": best_pace_label,
        "efforts": efforts,
    }


def _leaders(companions: list[dict]) -> list[dict]:
    shared: dict[tuple, dict] = {}
    for person in companions:
        for effort in person.get("efforts") or []:
            if effort.get("five_k_minutes") is None:
                continue
            key = (effort["date"], effort["miles"], effort["minutes"], effort["five_k_minutes"])
            current = shared.get(key)
            if current is None:
                shared[key] = {
                    "date": effort["date"],
                    "taken_at": effort.get("taken_at"),
                    "miles": effort["miles"],
                    "minutes": effort["minutes"],
                    "five_k_minutes": effort["five_k_minutes"],
                    "five_k_pace": effort["five_k_pace"],
                    "five_k_pace_label": effort["five_k_pace_label"],
                }
            elif not current.get("taken_at") and effort.get("taken_at"):
                current["taken_at"] = effort["taken_at"]
    ranked = sorted(shared.values(), key=lambda item: (item["five_k_minutes"], item["date"], item.get("taken_at") or ""))
    for person in companions:
        person["efforts"] = person["efforts"][:8]
    return ranked[:3]


def _calendar(db: Session, found: list[tuple[str, Person]], today: date) -> list[dict]:
    by_person = {}
    if found:
        rows = db.scalars(
            select(DayLog)
            .where(
                DayLog.person_id.in_([person.id for _, person in found]),
                DayLog.logged_on >= TRAINING_START,
                DayLog.logged_on <= RACE_DATE,
            )
            .options(selectinload(DayLog.workouts))
        ).all()
        by_person = {(day.person_id, day.logged_on): day for day in rows}

    days = []
    logged_on = TRAINING_START
    while logged_on <= RACE_DATE:
        walks = []
        for name, person in found:
            day = by_person.get((person.id, logged_on))
            if day is None:
                continue
            workouts = sorted(day.workouts, key=lambda workout: workout.id)
            for workout in workouts:
                miles = _miles(workout)
                five_k_minutes, five_k_pace, five_k_pace_label = (
                    _five_k_split(workout.minutes, miles, workout.pace) if miles is not None else (None, None, None)
                )
                walks.append(
                    {
                        "person": name,
                        "activity": workout.activity or ("Weights" if workout.kind == "weights" else "Movement"),
                        "kind": workout.kind,
                        "minutes": workout.minutes,
                        "miles": _num(miles) if miles else None,
                        "pace": workout.pace,
                        "calories": workout.calories,
                        "taken_at": workout.taken_at,
                        "five_k": miles is not None and miles >= FIVE_K_MILES,
                        "five_k_minutes": five_k_minutes,
                        "five_k_pace": five_k_pace,
                        "five_k_pace_label": five_k_pace_label,
                    }
                )
        days.append(
            {
                "date": logged_on.isoformat(),
                "number": logged_on.day,
                "month": logged_on.month,
                "year": logged_on.year,
                "today": logged_on == today,
                "future": logged_on > today,
                "race_day": logged_on == RACE_DATE,
                "walks": walks,
            }
        )
        logged_on += timedelta(days=1)
    return days


def _five_k_minutes(minutes: float | None, miles: float) -> float | None:
    if not minutes or miles < FIVE_K_MILES:
        return None
    if miles == FIVE_K_MILES:
        return _num(minutes)
    return _num(float(minutes) * FIVE_K_MILES / miles)


def _five_k_split(
    minutes: float | None, miles: float, pace: str | None = None
) -> tuple[float | None, float | None, str | None]:
    five_k_minutes = _five_k_minutes(minutes, miles)
    if five_k_minutes is None:
        return None, None, None
    recorded = _pace_minutes(pace)
    if recorded is not None:
        return five_k_minutes, recorded, pace
    computed = five_k_minutes / FIVE_K_MILES
    return five_k_minutes, computed, _pace_label(computed)


def _pace_minutes(label: str | None) -> float | None:
    if not label:
        return None
    match = re.fullmatch(r"(\d{1,2}):(\d{2})/mi", label.strip().lower())
    if match is None:
        return None
    seconds = int(match.group(2))
    if seconds > 59:
        return None
    return int(match.group(1)) + seconds / 60


def _miles(workout: Workout) -> float | None:
    if workout.distance_mi and workout.distance_mi > 0:
        return float(workout.distance_mi)
    return None


def _pace_label(pace: float) -> str:
    total_seconds = pace * 60
    whole = int(total_seconds // 60)
    seconds = total_seconds - whole * 60
    nearest = round(seconds)
    if abs(seconds - nearest) < 1e-9:
        if nearest == 60:
            whole += 1
            nearest = 0
        return f"{whole}:{int(nearest):02d}/mi"
    text = f"{seconds:.10f}".rstrip("0").rstrip(".")
    if "." not in text:
        text = f"{int(text):02d}"
    elif seconds < 10:
        text = f"0{text}"
    return f"{whole}:{text}/mi"


def _num(value: float) -> float:
    return round(float(value) + 1e-9, 2)
