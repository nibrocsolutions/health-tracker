"""Read a workout summary picture on the Pi. The picture is not stored."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from io import BytesIO

import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError
from pytesseract import TesseractNotFoundError

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception:
    pass

MAX_BYTES = 12_000_000

ACTIVITY_WORDS = (
    "walk",
    "run",
    "jog",
    "hike",
    "cycle",
    "cycling",
    "bike",
    "ride",
    "swim",
    "row",
    "elliptical",
    "strength",
    "weight",
    "lift",
    "yoga",
    "dance",
    "stair",
    "cardio",
    "hiit",
)

STRENGTH_WORDS = ("strength", "weight", "lift", "functional")


class WorkoutPhotoError(Exception):
    pass


@dataclass
class ReadWorkout:
    activity: str
    kind: str
    calories: int | None
    distance_mi: float | None
    minutes: int | None
    pace: str | None
    taken: datetime


def read_workout_picture(data: bytes, file_time: str, phone_time: str) -> ReadWorkout:
    if len(data) > MAX_BYTES:
        raise WorkoutPhotoError("That picture is too large.")
    if not data:
        raise WorkoutPhotoError(
            "Daily received an empty picture. In the shortcut, set picture to File and Shortcut Input."
        )
    try:
        image = Image.open(BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise WorkoutPhotoError(
            "Daily couldn't open that picture. In the shortcut, set picture to File and Shortcut Input."
        ) from exc
    captured = _exif_time(image)
    image = ImageOps.exif_transpose(image)
    text = _ocr(image)
    parsed = _parse(text)
    if parsed is None:
        raise WorkoutPhotoError(
            "Couldn't read a workout in that picture. Try a clearer shot of the summary."
        )
    activity, calories, distance, minutes = parsed
    taken = _choose_when(captured, _stamp(file_time), _stamp(phone_time))
    printed_clock, printed_minutes = _printed_time(text)
    if printed_clock is not None:
        taken = taken.replace(hour=printed_clock[0], minute=printed_clock[1], second=0, microsecond=0)
    if minutes is None:
        minutes = printed_minutes
    kind = "weights" if any(word in activity.lower() for word in STRENGTH_WORDS) else "cardio"
    return ReadWorkout(activity, kind, calories, distance, minutes, _pace(text), taken)


def _exif_time(image: Image.Image) -> datetime | None:
    try:
        raw = image.getexif().get(36867) or image.getexif().get(306)
    except Exception:
        return None
    if not isinstance(raw, str):
        return None
    try:
        return datetime.strptime(raw.strip(), "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def _stamp(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip()
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _choose_when(captured: datetime | None, file_time: datetime | None, phone_time: datetime | None) -> datetime:
    phone = phone_time or datetime.now().replace(second=0, microsecond=0)
    earliest = datetime(2015, 1, 1)
    latest = phone + timedelta(days=1)
    for candidate in (captured, file_time):
        if candidate and earliest <= candidate <= latest:
            return candidate.replace(second=0, microsecond=0)
    return phone.replace(second=0, microsecond=0)


def _ocr(image: Image.Image) -> str:
    rgb = image.convert("RGB")
    if max(rgb.size) > 1600:
        rgb.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    chunks = []
    try:
        chunks.append(pytesseract.image_to_string(rgb, config="--psm 6"))
        width, height = rgb.size
        if height > 240:
            bottom = rgb.crop((0, int(height * 0.45), width, height))
            bottom = bottom.resize((bottom.width * 2, bottom.height * 2), Image.Resampling.LANCZOS)
            chunks.append(pytesseract.image_to_string(bottom, config="--psm 6"))
    except TesseractNotFoundError as exc:
        raise WorkoutPhotoError("This Pi can't read pictures yet.") from exc
    return "\n".join(chunks)


def _parse(text: str) -> tuple[str, int | None, float | None, int | None] | None:
    lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    blob = " ".join(lines)
    calories = None
    calorie_match = re.search(r"\b(\d{1,5})\s*CAL\b", blob, re.I)
    if calorie_match:
        value = int(calorie_match.group(1))
        if 1 <= value <= 20000:
            calories = value
    distance = None
    distance_match = re.search(r"\b(\d+(?:\.\d+)?)\s*(MI|KM)\b", blob, re.I)
    if distance_match:
        value = float(distance_match.group(1))
        if distance_match.group(2).upper() == "KM":
            value *= 0.621371
        value = round(value, 2)
        if 0 < value <= 200:
            distance = value
    minutes = _minutes(lines, blob)
    activity = None
    for line in lines:
        lowered = line.lower()
        if any(word in lowered for word in ACTIVITY_WORDS):
            cleaned = " ".join(re.sub(r"[^A-Za-z ]+", " ", line).split()).title()[:80]
            if cleaned:
                activity = cleaned
                break
    if activity is None and (calories is not None or distance is not None):
        activity = "Workout"
    if activity is None:
        return None
    return activity, calories, distance, minutes


def _minutes(lines: list[str], blob: str) -> int | None:
    word = re.search(r"\b(\d{1,4})\s*MIN\b", blob, re.I)
    if word:
        return _keep_minutes(int(word.group(1)))
    long = re.search(r"\b(\d{1,2}):(\d{2}):(\d{2})\b", blob)
    if long:
        return _keep_minutes(int(long.group(1)) * 60 + int(long.group(2)))
    for line in lines:
        if not re.search(r"time|duration|elapsed", line, re.I):
            continue
        clock = re.search(r"\b(\d{1,3}):(\d{2})\b", line)
        if clock and int(clock.group(2)) < 60:
            return _keep_minutes(int(clock.group(1)))
    return None


def _keep_minutes(value: int) -> int | None:
    if 1 <= value <= 12 * 60:
        return value
    return None


_MERIDIAN = r"(AM|PM|A\.M\.|P\.M\.)"
_RANGE = re.compile(
    rf"\b(\d{{1,2}}):(\d{{2}})\s*{_MERIDIAN}?\s*(?:-|–|—|to)\s*(\d{{1,2}}):(\d{{2}})\s*{_MERIDIAN}\b",
    re.I,
)
_CLOCK = re.compile(rf"\b(\d{{1,2}}):(\d{{2}})\s*{_MERIDIAN}\b", re.I)
_PACE_UNIT = r"(mi|mile|miles|km|kms|kilometer|kilometers)"
_PACE = re.compile(rf"\b(\d{{1,2}})\s*:\s*(\d{{2}})\s*(?:min(?:ute)?s?)?\s*/\s*{_PACE_UNIT}\b", re.I)
_PACE_QUOTE = re.compile(rf"\b(\d{{1,2}})\s*['′]\s*(\d{{2}})\s*[\"″]?\s*/\s*{_PACE_UNIT}\b", re.I)


def _printed_time(text: str) -> tuple[tuple[int, int] | None, int | None]:
    """Clock or start of a range printed on the picture, ahead of the photo's saved time."""
    cleaned = _PACE.sub(" ", text)
    cleaned = _PACE_QUOTE.sub(" ", cleaned)
    found = _RANGE.search(cleaned)
    if found:
        start, end = _clock_pair(
            int(found.group(1)),
            int(found.group(2)),
            found.group(3),
            int(found.group(4)),
            int(found.group(5)),
            found.group(6),
        )
        if start is not None:
            span = None
            if end is not None:
                minutes = (end[0] * 60 + end[1]) - (start[0] * 60 + start[1])
                if minutes <= 0:
                    minutes += 24 * 60
                span = _keep_minutes(minutes)
            return start, span
    clock = _CLOCK.search(cleaned)
    if clock:
        parsed = _to_24(int(clock.group(1)), int(clock.group(2)), clock.group(3))
        if parsed is not None:
            return parsed, None
    return None, None


def _clock_pair(
    start_hour: int,
    start_minute: int,
    start_meridian: str | None,
    end_hour: int,
    end_minute: int,
    end_meridian: str | None,
) -> tuple[tuple[int, int] | None, tuple[int, int] | None]:
    end = _to_24(end_hour, end_minute, end_meridian)
    if end is None:
        return None, None
    if start_meridian:
        return _to_24(start_hour, start_minute, start_meridian), end
    same = _to_24(start_hour, start_minute, end_meridian)
    if same is None:
        return None, end
    if same[0] * 60 + same[1] < end[0] * 60 + end[1]:
        return same, end
    other = "AM" if _meridian(end_meridian) == "PM" else "PM"
    flipped = _to_24(start_hour, start_minute, other)
    return (flipped or same), end


def _to_24(hour: int, minute: int, meridian: str | None) -> tuple[int, int] | None:
    period = _meridian(meridian)
    if period is None or not 0 <= minute <= 59 or not 1 <= hour <= 12:
        return None
    if period == "AM":
        hour = 0 if hour == 12 else hour
    else:
        hour = 12 if hour == 12 else hour + 12
    return hour, minute


def _meridian(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = value.replace(".", "").upper()
    if cleaned in {"AM", "PM"}:
        return cleaned
    return None


def _pace(text: str) -> str | None:
    match = _PACE.search(text) or _PACE_QUOTE.search(text)
    if match is None:
        return None
    minutes = int(match.group(1))
    seconds = int(match.group(2))
    if not 0 <= minutes <= 59 or not 0 <= seconds <= 59 or (minutes == 0 and seconds == 0):
        return None
    unit = "km" if match.group(3).lower().startswith("k") else "mi"
    return f"{minutes}:{seconds:02d}/{unit}"
