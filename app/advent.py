"""The December walk from Nazareth to Bethlehem, shared by Rob and Jenny."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import DayLog, Person, Workout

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
