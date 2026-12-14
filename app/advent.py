"""The December walk from Nazareth to Bethlehem, shared by Rob and Jenny."""

import re
import secrets
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import AdventDay, AdventJourney, DayLog, Person, Workout

COMPANIONS = ("Rob", "Jenny")
GOAL_MILES = 90
ADVENT_START_DAY = 1
ADVENT_END_DAY = 24


def advent_year(today: date) -> int:
    if today.month == 1:
        return today.year - 1
    return today.year


def advent_summary(db: Session, today: date, year: int | None = None) -> dict:
    chosen_year = year if year is not None else advent_year(today)
    start = date(chosen_year, 12, ADVENT_START_DAY)
    end = date(chosen_year, 12, ADVENT_END_DAY)
    people: dict[str, Person] = {}
    for person in db.scalars(select(Person).order_by(Person.id)):
        people.setdefault(person.name.strip().casefold(), person)

    companions = []
    for name in COMPANIONS:
        person = people.get(name.casefold())
        companions.append(
            {
                "name": person.name if person else name,
                "found": person is not None,
                "person": person,
                "miles": 0.0,
                "minutes": 0,
                "walks": 0,
            }
        )
    by_id = {item["person"].id: item for item in companions if item["person"] is not None}
    rows = []
    if by_id:
        rows = db.scalars(
            select(DayLog)
            .where(
                DayLog.person_id.in_(list(by_id)),
                DayLog.logged_on >= start,
                DayLog.logged_on <= end,
            )
            .options(selectinload(DayLog.workouts))
            .order_by(DayLog.logged_on, DayLog.id)
        ).all()
    by_day = {(day.person_id, day.logged_on): day for day in rows}

    days = []
    total_minutes = 0
    total_walks = 0
    days_on_road = 0
    for offset in range(ADVENT_END_DAY):
        logged_on = start + timedelta(days=offset)
        walks = []
        for item in companions:
            person = item["person"]
            if person is None:
                continue
            day = by_day.get((person.id, logged_on))
            if day is None:
                continue
            for workout in day.workouts:
                walk = _walk(item["name"], workout)
                walks.append(walk)
                item["walks"] += 1
                item["minutes"] += walk["minutes"] or 0
                if walk["miles"]:
                    item["miles"] += walk["miles"]
        walks.sort(key=lambda walk: (walk["taken_at"] or "99:99", walk["person"]))
        day_miles = _one_total(_miles_by_person(walks).values())
        day_minutes = sum(walk["minutes"] or 0 for walk in walks)
        if day_miles:
            days_on_road += 1
        total_minutes += day_minutes
        total_walks += len(walks)
        days.append(
            {
                "date": logged_on.isoformat(),
                "number": logged_on.day,
                "today": logged_on == today,
                "future": logged_on > today,
                "miles": day_miles,
                "minutes": day_minutes,
                "walks": walks,
            }
        )

    for item in companions:
        item["miles"] = _num(item["miles"])
        item.pop("person", None)
    miles = _one_total(item["miles"] for item in companions)
    leaders = [item["name"] for item in companions if item["found"] and item["miles"] == miles and miles > 0]
    left = _num(max(0, GOAL_MILES - miles))
    return {
        "year": chosen_year,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "goal_miles": GOAL_MILES,
        "today": today.isoformat(),
        "reached": miles >= GOAL_MILES,
        "miles": miles,
        "leaders": leaders,
        "miles_left": left,
        "minutes": total_minutes,
        "walks": total_walks,
        "days_on_road": days_on_road,
        "people": companions,
        "days": days,
    }


def _miles_by_person(walks: list[dict]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for walk in walks:
        if not walk["miles"]:
            continue
        totals[walk["person"]] = totals.get(walk["person"], 0) + walk["miles"]
    return {name: _num(miles) for name, miles in totals.items()}


def _one_total(values) -> float:
    numbers = [float(value) for value in values if value]
    if not numbers:
        return 0
    return _num(max(numbers))


def _walk(person_name: str, workout: Workout) -> dict:
    miles = workout.distance_mi if workout.distance_mi and workout.distance_mi > 0 else None
    return {
        "person": person_name,
        "activity": workout.activity or ("Weights" if workout.kind == "weights" else "Movement"),
        "kind": workout.kind,
        "minutes": workout.minutes,
        "miles": _num(miles) if miles else None,
        "pace": workout.pace,
        "calories": workout.calories,
        "taken_at": workout.taken_at,
    }


def _num(value: float) -> float:
    return round(float(value) + 1e-9, 2)


class JourneyNotFound(LookupError):
    """No guest journey uses this address."""


class JourneyError(ValueError):
    """The guest journey could not take that day."""


_TOKEN = re.compile(r"[A-Za-z0-9_-]{16,64}")


def create_guest_journey(db: Session, name: str, today: date) -> dict:
    token = _new_token(db)
    db.add(AdventJourney(token=token, name=name, year=advent_year(today)))
    db.commit()
    return guest_summary(db, token, today)


def guest_summary(db: Session, token: str, today: date) -> dict:
    journey = _require_journey(db, token)
    start, end = _span(journey.year)
    by_day = {day.logged_on: day for day in journey.days}
    days = []
    total_miles = 0.0
    total_minutes = 0
    days_on_road = 0
    for offset in range(ADVENT_END_DAY):
        logged_on = start + timedelta(days=offset)
        row = by_day.get(logged_on)
        miles = _num(row.miles) if row is not None and row.miles else 0
        minutes = row.minutes or 0 if row is not None else 0
        walks = []
        if row is not None and (miles or minutes):
            walks.append(
                {
                    "person": journey.name,
                    "activity": "Walk",
                    "kind": "cardio",
                    "minutes": minutes or None,
                    "miles": miles or None,
                    "pace": None,
                    "calories": None,
                    "taken_at": None,
                }
            )
            total_miles += miles
            total_minutes += minutes
            if miles:
                days_on_road += 1
        days.append(
            {
                "date": logged_on.isoformat(),
                "number": logged_on.day,
                "today": logged_on == today,
                "future": logged_on > today,
                "miles": miles,
                "minutes": minutes,
                "walks": walks,
            }
        )
    miles = _num(total_miles)
    left = _num(max(0, GOAL_MILES - miles))
    return {
        "token": journey.token,
        "name": journey.name,
        "year": journey.year,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "goal_miles": GOAL_MILES,
        "today": today.isoformat(),
        "reached": miles >= GOAL_MILES,
        "miles": miles,
        "leaders": [journey.name] if miles > 0 else [],
        "miles_left": left,
        "minutes": total_minutes,
        "walks": sum(1 for day in days if day["walks"]),
        "days_on_road": days_on_road,
        "people": [
            {
                "name": journey.name,
                "found": True,
                "miles": miles,
                "minutes": total_minutes,
                "walks": sum(1 for day in days if day["walks"]),
            }
        ],
        "days": days,
    }


def save_guest_day(
    db: Session,
    token: str,
    logged_on: date,
    miles: float | None,
    minutes: int | None,
    today: date,
) -> dict:
    journey = _require_journey(db, token)
    start, end = _span(journey.year)
    if not start <= logged_on <= end:
        raise JourneyError("That day is outside this Advent.")
    row = next((day for day in journey.days if day.logged_on == logged_on), None)
    if miles is None and minutes is None:
        if row is not None:
            db.delete(row)
    elif row is None:
        db.add(AdventDay(journey_id=journey.id, logged_on=logged_on, miles=miles, minutes=minutes))
    else:
        row.miles = miles
        row.minutes = minutes
    db.commit()
    return guest_summary(db, token, today)


def _span(year: int) -> tuple[date, date]:
    return date(year, 12, ADVENT_START_DAY), date(year, 12, ADVENT_END_DAY)


def _require_journey(db: Session, token: str) -> AdventJourney:
    if not _TOKEN.fullmatch(token or ""):
        raise JourneyNotFound(token)
    journey = db.scalar(
        select(AdventJourney)
        .where(AdventJourney.token == token)
        .options(selectinload(AdventJourney.days))
    )
    if journey is None:
        raise JourneyNotFound(token)
    return journey


def _new_token(db: Session) -> str:
    for _ in range(5):
        token = secrets.token_urlsafe(16)
        if db.scalar(select(AdventJourney.id).where(AdventJourney.token == token)) is None:
            return token
    raise JourneyError("The journey couldn't be saved. Try again.")
