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
    parsed = _parse(_ocr(image))
    if parsed is None:
        raise WorkoutPhotoError(
            "Couldn't read a workout in that picture. Try a clearer shot of the summary."
        )
    activity, calories, distance, minutes = parsed
    taken = _choose_when(captured, _stamp(file_time), _stamp(phone_time))
    kind = "weights" if any(word in activity.lower() for word in STRENGTH_WORDS) else "cardio"
    return ReadWorkout(activity, kind, calories, distance, minutes, taken)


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
