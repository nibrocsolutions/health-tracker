"""Turn a shared workout picture into the sentence the phone shows."""

from datetime import date
from html import escape

WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def share_message(result: dict) -> str:
    logged = date.fromisoformat(result["date"])
    weekday = WEEKDAYS[(logged.weekday() + 1) % 7]
    label = f"{weekday}, {MONTHS[logged.month - 1]} {logged.day}"
    clock = _clock(result.get("taken_at"))
    when = f" at {clock}" if clock else ""
    names = [name for name in result.get("names") or [] if name]
    if len(names) > 1:
        return f"{result['activity']} added for {_join_names(names)} for {label}{when}."
    return f"{result['activity']} added for {label}{when}."


def share_page(message: str, *, ok: bool, logged_on: str | None = None) -> str:
    title = "Daily" if ok else "Daily couldn't log that"
    link = ""
    if logged_on:
        link = f'<p><a href="/?date={escape(logged_on)}">Open that day</a></p>'
    tone = "#1f7a45" if ok else "#b42318"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>
    body {{ margin: 0; padding: 24px; background: #e7f4f2; color: #1c2430; font: 17px/1.4 system-ui, sans-serif; }}
    main {{ max-width: 32rem; margin: 0 auto; background: #fffdf8; border-radius: 18px; padding: 20px; }}
    h1 {{ margin: 0 0 12px; font-size: 1.4rem; }}
    p {{ margin: 0 0 12px; }}
    a {{ color: #0f6e6b; font-weight: 700; }}
    .result {{ color: {tone}; font-weight: 700; }}
  </style>
</head>
<body>
  <main>
    <h1>Daily</h1>
    <p class="result">{escape(message)}</p>
    {link}
  </main>
</body>
</html>
"""


def _join_names(names: list[str]) -> str:
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + f", and {names[-1]}"


def _clock(value: str | None) -> str:
    if not value or len(value) != 5 or value[2] != ":":
        return ""
    hour = int(value[:2])
    minute = value[3:]
    suffix = "AM" if hour < 12 else "PM"
    hour = hour % 12 or 12
    return f"{hour}:{minute} {suffix}"
