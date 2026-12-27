"""Read a workout summary picture on the Pi. The picture is not stored."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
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
    minutes: float | None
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
    printed_day = _printed_date(text, taken)
    if printed_day is not None:
        taken = taken.replace(year=printed_day.year, month=printed_day.month, day=printed_day.day)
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


def _parse(text: str) -> tuple[str, int | None, float | None, float | None] | None:
    lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    blob = " ".join(lines)
    calories = _calories(blob)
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


def _calories(blob: str) -> int | None:
    # A dark workout card often splits 131 into "13 1CAL".
    joined = re.sub(r"\b(\d{1,4})\s(\d)\s*(?=CAL\b)", r"\1\2", blob, flags=re.I)
    match = re.search(r"\b(\d{1,5})\s*CAL\b", joined, re.I)
    if match is None:
        return None
    value = int(match.group(1))
    if 1 <= value <= 20000:
        return value
    return None


def _minutes(lines: list[str], blob: str) -> float | None:
    cleaned = _PACE.sub(" ", blob)
    cleaned = _PACE_QUOTE.sub(" ", cleaned)
    word = re.search(r"\b(\d{1,4}(?:\.\d+)?)\s*MIN\b", cleaned, re.I)
    if word:
        return _keep_minutes(float(word.group(1)))
    long = re.search(r"\b(\d{1,2}):(\d{2}):(\d{2})\b", cleaned)
    if long and int(long.group(2)) < 60 and int(long.group(3)) < 60:
        return _keep_minutes(int(long.group(1)) * 60 + int(long.group(2)) + int(long.group(3)) / 60)
    cleaned_lines = [" ".join(_PACE_QUOTE.sub(" ", _PACE.sub(" ", line)).split()) for line in lines]
    for index, line in enumerate(cleaned_lines):
        labeled = bool(re.search(r"time|duration|elapsed", line, re.I))
        candidates = [line] if labeled else []
        if labeled and index + 1 < len(cleaned_lines):
            candidates.append(cleaned_lines[index + 1])
        if re.fullmatch(r"\d{1,2}:\d{2}:\d{2}", line):
            candidates.append(line)
        for candidate in candidates:
            if re.search(r"\b(?:AM|PM|A\.M\.|P\.M\.)\b", candidate, re.I):
                continue
            if re.search(r"\d:\d{2}\s*(?:-|–|—|to)\s*\d", candidate):
                continue
            parsed = _duration_minutes(candidate)
            if parsed is not None:
                return parsed
    return None


def _duration_minutes(text: str) -> float | None:
    long = re.search(r"\b(\d{1,2}):(\d{2}):(\d{2})\b", text)
    if long and int(long.group(2)) < 60 and int(long.group(3)) < 60:
        return _keep_minutes(int(long.group(1)) * 60 + int(long.group(2)) + int(long.group(3)) / 60)
    clock = re.search(r"\b(\d{1,3}):(\d{2})\b", text)
    if clock and int(clock.group(2)) < 60:
        return _keep_minutes(int(clock.group(1)) + int(clock.group(2)) / 60)
    return None


def _keep_minutes(value: float) -> float | None:
    if 0 < value <= 12 * 60:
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
_PACE_QUOTE = re.compile(rf"\b(\d{{1,2}})\s*['′°]\s*(\d{{2}})\s*[\"″]?\s*/\s*{_PACE_UNIT}\b", re.I)
_MONTH_NUMBERS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_MONTH = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
_WEEKDAY = r"(?:mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)[a-z]*"
_NAMED_DATE = re.compile(
    rf"\b(?:{_WEEKDAY}[,.]?\s+)?({_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:[,.]?\s+((?:19|20)\d{{2}}))?\b",
    re.I,
)
_ISO_DATE = re.compile(r"\b((?:19|20)\d{2})-(\d{2})-(\d{2})\b")
_SLASH_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/((?:19|20)\d{2}|\d{2})\b")


def _printed_date(text: str, reference: datetime) -> date | None:
    """Calendar day printed on the workout, ahead of when the screenshot was shared."""
    for match in _NAMED_DATE.finditer(text):
        found = _resolve_date(match.group(3), _MONTH_NUMBERS[match.group(1).lower()[:3]], int(match.group(2)), reference)
        if found is not None:
            return found
    for match in _ISO_DATE.finditer(text):
        found = _resolve_date(match.group(1), int(match.group(2)), int(match.group(3)), reference)
        if found is not None:
            return found
    for match in _SLASH_DATE.finditer(text):
        year = int(match.group(3))
        if year < 100:
            year += 2000
        found = _resolve_date(str(year), int(match.group(1)), int(match.group(2)), reference)
        if found is not None:
            return found
    for line in text.splitlines():
        if re.fullmatch(r"[\W_]*yesterday[\W_]*", line.strip(), re.I):
            return reference.date() - timedelta(days=1)
        if re.fullmatch(r"[\W_]*today[\W_]*", line.strip(), re.I):
            return reference.date()
    return None


def _resolve_date(year: str | None, month: int, day: int, reference: datetime) -> date | None:
    chosen = int(year) if year else reference.year
    found = _real_date(chosen, month, day)
    latest = reference.date() + timedelta(days=1)
    if found is not None and year is None and found > latest:
        found = _real_date(chosen - 1, month, day)
    if found is None or found < date(2015, 1, 1) or found > latest:
        return None
    return found


def _real_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _printed_time(text: str) -> tuple[tuple[int, int] | None, float | None]:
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
