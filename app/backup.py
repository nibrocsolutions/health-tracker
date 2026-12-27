"""Full-database export and import for the admin page.

The file is JSON so it can be opened, copied, and restored on another Pi.
"""

import re
from datetime import date, datetime, timezone

from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    AdventDay,
    AdventJourney,
    DayLog,
    Meal,
    Person,
    ShareGroup,
    ShareMember,
    Workout,
    utcnow,
)
from app.schemas import DayWrite, GuestDayIn, MealIn, PersonIn
from app.serialize import isoformat_utc

FORMAT = "health-backup"
VERSION = 1


class BackupError(ValueError):
    """The file is not a Daily backup we can restore."""


def _message(exc: ValidationError) -> str:
    msg = exc.errors()[0].get("msg", "Check that entry.")
    if msg.startswith("Value error, "):
        return msg[len("Value error, ") :]
    return msg


def _parse_dt(value: object, label: str) -> datetime:
    if not isinstance(value, str) or not value:
        return utcnow()
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise BackupError(f"{label} has a bad time.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _parse_day(value: object, label: str) -> date:
    if not isinstance(value, str):
        raise BackupError(f"{label} has a bad date.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise BackupError(f"{label} has a bad date.") from exc


def _ident(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise BackupError(f"{label} needs a real id.")
    return value


def _require_list(payload: dict, key: str) -> list:
    rows = payload.get(key)
    if not isinstance(rows, list):
        raise BackupError(f"The backup is missing {key}.")
    return rows


def export_backup(db: Session) -> dict:
    people = db.scalars(select(Person).order_by(Person.id)).all()
    days = db.scalars(select(DayLog).order_by(DayLog.id)).all()
    meals = db.scalars(select(Meal).order_by(Meal.id)).all()
    workouts = db.scalars(select(Workout).order_by(Workout.id)).all()
    groups = db.scalars(select(ShareGroup).order_by(ShareGroup.id)).all()
    journeys = db.scalars(select(AdventJourney).order_by(AdventJourney.id)).all()
    return {
        "format": FORMAT,
        "version": VERSION,
        "exported_at": isoformat_utc(datetime.now(timezone.utc)),
        "people": [
            {
                "id": person.id,
                "name": person.name,
                "share_token": person.share_token,
                "created_at": isoformat_utc(person.created_at),
            }
            for person in people
        ],
        "days": [
            {
                "id": day.id,
                "person_id": day.person_id,
                "date": day.logged_on.isoformat(),
                "feeling": day.feeling,
                "notes": day.notes,
                "weight_lb": day.weight_lb,
                "systolic": day.systolic,
                "diastolic": day.diastolic,
                "pulse": day.pulse,
                "water_glasses": day.water_glasses,
                "sleep_hours": day.sleep_hours,
                "created_at": isoformat_utc(day.created_at),
                "updated_at": isoformat_utc(day.updated_at),
            }
            for day in days
        ],
        "meals": [
            {"id": meal.id, "day_id": meal.day_id, "slot": meal.slot, "protein": meal.protein, "side": meal.side}
            for meal in meals
        ],
        "workouts": [
            {
                "id": workout.id,
                "day_id": workout.day_id,
                "kind": workout.kind,
                "minutes": workout.minutes,
                "notes": workout.notes,
                "activity": workout.activity,
                "calories": workout.calories,
                "distance_mi": workout.distance_mi,
                "pace": workout.pace,
                "taken_at": workout.taken_at,
                "created_at": isoformat_utc(workout.created_at),
            }
            for workout in workouts
        ],
        "share_groups": [
            {
                "token": group.token,
                "person_ids": [int(part) for part in group.members_key.split(",") if part],
            }
            for group in groups
        ],
        "journeys": [
            {
                "id": journey.id,
                "token": journey.token,
                "name": journey.name,
                "year": journey.year,
                "created_at": isoformat_utc(journey.created_at),
                "days": [
                    {
                        "date": day.logged_on.isoformat(),
                        "miles": day.miles,
                        "minutes": day.minutes,
                    }
                    for day in journey.days
                ],
            }
            for journey in journeys
        ],
    }


def _validate(payload: object) -> dict:
    if not isinstance(payload, dict) or payload.get("format") != FORMAT or payload.get("version") != VERSION:
        raise BackupError("That file is not a Daily backup.")
    people = []
    seen_people: set[int] = set()
    seen_tokens: set[str] = set()
    for index, row in enumerate(_require_list(payload, "people"), start=1):
        if not isinstance(row, dict):
            raise BackupError(f"Person {index} is not a record.")
        person_id = _ident(row.get("id"), f"Person {index}")
        if person_id in seen_people:
            raise BackupError(f"Person {index} repeats an id.")
        seen_people.add(person_id)
        try:
            name = PersonIn(name=str(row.get("name", ""))).name
        except ValidationError as exc:
            raise BackupError(f"Person {index}: {_message(exc)}") from exc
        people.append(
            {
                "id": person_id,
                "name": name,
                "share_token": _share_token(row.get("share_token"), index, seen_tokens),
                "created_at": _parse_dt(row.get("created_at"), f"Person {index}"),
            }
        )
    share_groups = _share_groups(payload, seen_people, seen_tokens)

    days = []
    seen_days: set[int] = set()
    seen_dates: set[tuple[int, date]] = set()
    for index, row in enumerate(_require_list(payload, "days"), start=1):
        if not isinstance(row, dict):
            raise BackupError(f"Day {index} is not a record.")
        day_id = _ident(row.get("id"), f"Day {index}")
        person_id = _ident(row.get("person_id"), f"Day {index}")
        if person_id not in seen_people:
            raise BackupError(f"Day {index} belongs to a person who is not in the file.")
        if day_id in seen_days:
            raise BackupError(f"Day {index} repeats an id.")
        seen_days.add(day_id)
        logged_on = _parse_day(row.get("date"), f"Day {index}")
        if (person_id, logged_on) in seen_dates:
            raise BackupError(f"Day {index} repeats a date for that person.")
        seen_dates.add((person_id, logged_on))
        try:
            body = DayWrite(
                feeling=row.get("feeling") or "",
                notes=row.get("notes") or "",
                weight_lb=row.get("weight_lb"),
                systolic=row.get("systolic"),
                diastolic=row.get("diastolic"),
                pulse=row.get("pulse"),
                water_glasses=row.get("water_glasses"),
                sleep_hours=row.get("sleep_hours"),
            )
        except ValidationError as exc:
            raise BackupError(f"Day {index}: {_message(exc)}") from exc
        days.append(
            {
                "id": day_id,
                "person_id": person_id,
                "logged_on": logged_on,
                "feeling": body.feeling,
                "notes": body.notes,
                "weight_lb": body.weight_lb,
                "systolic": body.systolic,
                "diastolic": body.diastolic,
                "pulse": body.pulse,
                "water_glasses": body.water_glasses,
                "sleep_hours": body.sleep_hours,
                "created_at": _parse_dt(row.get("created_at"), f"Day {index}"),
                "updated_at": _parse_dt(row.get("updated_at"), f"Day {index}"),
            }
        )

    meals = []
    seen_meals: set[int] = set()
    seen_slots: set[tuple[int, int]] = set()
    for index, row in enumerate(_require_list(payload, "meals"), start=1):
        if not isinstance(row, dict):
            raise BackupError(f"Meal {index} is not a record.")
        meal_id = _ident(row.get("id"), f"Meal {index}")
        day_id = _ident(row.get("day_id"), f"Meal {index}")
        if day_id not in seen_days:
            raise BackupError(f"Meal {index} belongs to a day that is not in the file.")
        if meal_id in seen_meals:
            raise BackupError(f"Meal {index} repeats an id.")
        seen_meals.add(meal_id)
        try:
            body = MealIn(slot=row.get("slot"), protein=row.get("protein") or "", side=row.get("side") or "")
        except ValidationError as exc:
            raise BackupError(f"Meal {index}: {_message(exc)}") from exc
        if not body.protein and not body.side:
            raise BackupError(f"Meal {index} is empty.")
        if (day_id, body.slot) in seen_slots:
            raise BackupError(f"Meal {index} repeats a meal number.")
        seen_slots.add((day_id, body.slot))
        meals.append({"id": meal_id, "day_id": day_id, "slot": body.slot, "protein": body.protein, "side": body.side})

    workouts = []
    seen_workouts: set[int] = set()
    for index, row in enumerate(_require_list(payload, "workouts"), start=1):
        if not isinstance(row, dict):
            raise BackupError(f"Workout {index} is not a record.")
        workout_id = _ident(row.get("id"), f"Workout {index}")
        day_id = _ident(row.get("day_id"), f"Workout {index}")
        if day_id not in seen_days:
            raise BackupError(f"Workout {index} belongs to a day that is not in the file.")
        if workout_id in seen_workouts:
            raise BackupError(f"Workout {index} repeats an id.")
        seen_workouts.add(workout_id)
        workouts.append(_workout_row(row, index, workout_id, day_id))
    return {
        "people": people,
        "days": days,
        "meals": meals,
        "workouts": workouts,
        "share_groups": share_groups,
        "journeys": _advent_journeys(payload),
    }


def _share_groups(payload: dict, seen_people: set[int], seen_tokens: set[str]) -> list[dict]:
    raw = payload.get("share_groups", [])
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise BackupError("The backup's share links are not a list.")
    groups = []
    seen_keys: set[str] = set()
    for index, row in enumerate(raw, start=1):
        label = f"Share link {index}"
        if not isinstance(row, dict):
            raise BackupError(f"{label} is not a record.")
        person_ids = row.get("person_ids")
        if not isinstance(person_ids, list) or len(person_ids) < 2:
            raise BackupError(f"{label} needs at least two people.")
        ids: list[int] = []
        for person_id in person_ids:
            parsed = _ident(person_id, label)
            if parsed not in seen_people:
                raise BackupError(f"{label} belongs to a person who is not in the file.")
            if parsed not in ids:
                ids.append(parsed)
        ids.sort()
        if len(ids) < 2:
            raise BackupError(f"{label} needs at least two people.")
        key = ",".join(str(person_id) for person_id in ids)
        if key in seen_keys:
            raise BackupError(f"{label} repeats a set of people.")
        seen_keys.add(key)
        token = _share_token(row.get("token"), index, seen_tokens)
        if not token:
            raise BackupError(f"{label} needs a token.")
        groups.append({"token": token, "person_ids": ids})
    return groups


def _advent_journeys(payload: dict) -> list[dict] | None:
    if "journeys" not in payload:
        return None
    raw = payload.get("journeys")
    if not isinstance(raw, list):
        raise BackupError("The backup's journeys are not a list.")
    journeys = []
    seen_ids: set[int] = set()
    seen_tokens: set[str] = set()
    for index, row in enumerate(raw, start=1):
        label = f"Journey {index}"
        if not isinstance(row, dict):
            raise BackupError(f"{label} is not a record.")
        journey_id = _ident(row.get("id"), label)
        if journey_id in seen_ids:
            raise BackupError(f"{label} repeats an id.")
        seen_ids.add(journey_id)
        token = str(row.get("token") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", token):
            raise BackupError(f"{label} needs an address Daily understands.")
        if token in seen_tokens:
            raise BackupError(f"{label} repeats an address.")
        seen_tokens.add(token)
        try:
            name = PersonIn(name=str(row.get("name", ""))).name
        except ValidationError as exc:
            raise BackupError(f"{label}: {_message(exc)}") from exc
        year = row.get("year")
        if isinstance(year, bool) or not isinstance(year, int) or not 2000 <= year <= 2100:
            raise BackupError(f"{label} needs a year between 2000 and 2100.")
        days = []
        seen_dates: set[date] = set()
        raw_days = row.get("days") or []
        if not isinstance(raw_days, list):
            raise BackupError(f"{label} days are not a list.")
        for day_index, day in enumerate(raw_days, start=1):
            day_label = f"{label} day {day_index}"
            if not isinstance(day, dict):
                raise BackupError(f"{day_label} is not a record.")
            logged_on = _parse_day(day.get("date"), day_label)
            if logged_on.year != year or logged_on.month != 12 or not 1 <= logged_on.day <= 24:
                raise BackupError(f"{day_label} is outside this Advent.")
            if logged_on in seen_dates:
                raise BackupError(f"{day_label} repeats a date.")
            seen_dates.add(logged_on)
            try:
                body = GuestDayIn(miles=day.get("miles"), minutes=day.get("minutes"))
            except ValidationError as exc:
                raise BackupError(f"{day_label}: {_message(exc)}") from exc
            if body.miles is None and body.minutes is None:
                raise BackupError(f"{day_label} is empty.")
            days.append({"logged_on": logged_on, "miles": body.miles, "minutes": body.minutes})
        journeys.append(
            {
                "id": journey_id,
                "token": token,
                "name": name,
                "year": year,
                "created_at": _parse_dt(row.get("created_at"), label),
                "days": days,
            }
        )
    return journeys


def _share_token(value: object, index: int, seen: set[str]) -> str | None:
    if value is None or value == "":
        return None
    token = str(value).strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", token):
        raise BackupError(f"Person {index} has a share link Daily doesn't understand.")
    if token in seen:
        raise BackupError(f"Person {index} repeats a share link.")
    seen.add(token)
    return token


def _workout_row(row: dict, index: int, workout_id: int, day_id: int) -> dict:
    label = f"Workout {index}"
    kind = str(row.get("kind", ""))
    if kind not in {"cardio", "weights"}:
        raise BackupError(f"{label} needs a kind of cardio or weights.")
    notes = " ".join(str(row.get("notes") or "").split())
    if len(notes) > 200:
        raise BackupError(f"{label} note is too long.")
    activity = _optional_text(row.get("activity"), 80, f"{label} name")
    calories = _optional_int(row.get("calories"), 1, 20000, f"{label} calories")
    distance = _optional_float(row.get("distance_mi"), 0, 200, f"{label} distance")
    pace = _optional_pace(row.get("pace"), label)
    taken_at = _optional_clock(row.get("taken_at"), label)
    minutes = row.get("minutes", 30)
    if minutes is None:
        if not activity and calories is None and distance is None and pace is None:
            raise BackupError(f"{label} is empty.")
    elif isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or not 0 < float(minutes) <= 12 * 60:
        raise BackupError(f"{label} minutes should be between 1 and 720.")
    return {
        "id": workout_id,
        "day_id": day_id,
        "kind": kind,
        "minutes": minutes,
        "notes": notes,
        "activity": activity,
        "calories": calories,
        "distance_mi": distance,
        "pace": pace,
        "taken_at": taken_at,
        "created_at": _parse_dt(row.get("created_at"), label),
    }


def _optional_text(value: object, limit: int, label: str) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if len(text) > limit:
        raise BackupError(f"{label} is too long.")
    return text


def _optional_int(value: object, low: int, high: int, label: str) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise BackupError(f"{label} is not a number Daily can keep.")
    return value


def _optional_float(value: object, low: float, high: float, label: str) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BackupError(f"{label} is not a number Daily can keep.")
    number = round(float(value), 2)
    if not low < number <= high:
        raise BackupError(f"{label} is not a number Daily can keep.")
    return number


def _optional_pace(value: object, label: str) -> str | None:
    if value is None or value == "":
        return None
    text = str(value).strip().lower().replace(" ", "")
    if not re.fullmatch(r"\d{1,2}:\d{2}/(?:mi|km)", text):
        raise BackupError(f"{label} has a pace Daily doesn't understand.")
    minutes, rest = text.split(":")
    seconds = rest.split("/")[0]
    if int(minutes) > 59 or int(seconds) > 59 or (int(minutes) == 0 and int(seconds) == 0):
        raise BackupError(f"{label} has a pace Daily doesn't understand.")
    return text


def _optional_clock(value: object, label: str) -> str | None:
    if value is None or value == "":
        return None
    text = str(value).strip()
    if not re.fullmatch(r"\d{2}:\d{2}", text):
        raise BackupError(f"{label} has a time Daily doesn't understand.")
    hour, minute = (int(part) for part in text.split(":"))
    if hour > 23 or minute > 59:
        raise BackupError(f"{label} has a time Daily doesn't understand.")
    return text


def restore_backup(db: Session, payload: object) -> dict:
    data = _validate(payload)
    db.execute(delete(ShareMember))
    db.execute(delete(ShareGroup))
    db.execute(delete(Workout))
    db.execute(delete(Meal))
    db.execute(delete(DayLog))
    db.execute(delete(Person))
    db.flush()
    for row in data["people"]:
        db.add(
            Person(
                id=row["id"],
                name=row["name"],
                share_token=row["share_token"],
                created_at=row["created_at"],
            )
        )
    db.flush()
    for row in data["days"]:
        db.add(DayLog(**row))
    db.flush()
    for row in data["meals"]:
        db.add(Meal(**row))
    for row in data["workouts"]:
        db.add(Workout(**row))
    db.flush()
    for row in data["share_groups"]:
        group = ShareGroup(token=row["token"], members_key=",".join(str(person_id) for person_id in row["person_ids"]))
        db.add(group)
        db.flush()
        for person_id in row["person_ids"]:
            db.add(ShareMember(group_id=group.id, person_id=person_id))
    if data["journeys"] is not None:
        db.execute(delete(AdventDay))
        db.execute(delete(AdventJourney))
        db.flush()
        for row in data["journeys"]:
            db.add(
                AdventJourney(
                    id=row["id"],
                    token=row["token"],
                    name=row["name"],
                    year=row["year"],
                    created_at=row["created_at"],
                )
            )
            db.flush()
            for day in row["days"]:
                db.add(AdventDay(journey_id=row["id"], **day))
    db.commit()
    return {
        "people": len(data["people"]),
        "days": len(data["days"]),
        "meals": len(data["meals"]),
        "workouts": len(data["workouts"]),
    }
