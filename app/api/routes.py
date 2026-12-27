import logging
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.advent import JourneyError, JourneyNotFound, advent_summary, create_guest_journey, guest_summary, save_guest_day
from app.race import race_summary
from app.config import settings
from app.database import get_db
from app.models import Person
from app.photos import WorkoutPhotoError
from app.queries import person_or_404
from app.schemas import DayWrite, GuestDayIn, MealsWrite, PersonIn, WorkoutIn
from app.serialize import person_out
from app.share import share_message, share_page
from app.service import (
    add_workout,
    add_workout_from_picture,
    add_workout_for_people,
    ensure_share_token,
    marks_between,
    people_for_share_token,
    progress_for,
    share_link_for,
    read_day,
    remove_person,
    remove_workout,
    save_meals,
    save_scalars,
)

router = APIRouter()
logger = logging.getLogger("uvicorn.error")


def _name_taken(db: Session, name: str, ignore_id: int | None = None) -> bool:
    stmt = select(Person).where(func.lower(Person.name) == name.lower())
    if ignore_id is not None:
        stmt = stmt.where(Person.id != ignore_id)
    return db.scalar(stmt) is not None


@router.get("/api/health")
def health() -> dict:
    return {"status": "ok", "app": "Daily"}


@router.get("/api/people")
def list_people(db: Session = Depends(get_db)) -> list[dict]:
    people = db.scalars(select(Person).order_by(Person.name)).all()
    return [person_out(person) for person in people]


@router.post("/api/people", status_code=201)
def create_person(payload: PersonIn, db: Session = Depends(get_db)) -> dict:
    if _name_taken(db, payload.name):
        raise HTTPException(status_code=409, detail="Someone with that name is already on this tracker.")
    person = Person(name=payload.name)
    db.add(person)
    db.commit()
    db.refresh(person)
    return person_out(person)


@router.patch("/api/people/{person_id}")
def rename_person(person_id: int, payload: PersonIn, db: Session = Depends(get_db)) -> dict:
    person = person_or_404(db, person_id)
    if _name_taken(db, payload.name, ignore_id=person.id):
        raise HTTPException(status_code=409, detail="Someone with that name is already on this tracker.")
    person.name = payload.name
    db.commit()
    db.refresh(person)
    return person_out(person)


@router.delete("/api/people/{person_id}", status_code=204)
def delete_person(person_id: int, db: Session = Depends(get_db)) -> Response:
    person = person_or_404(db, person_id)
    remove_person(db, person)
    return Response(status_code=204)


@router.get("/api/days")
def list_marks(
    person_id: int,
    start: date,
    end: date,
    db: Session = Depends(get_db),
) -> dict:
    return {"days": marks_between(db, person_id, start, end)}


@router.get("/api/days/{person_id}/{logged_on}")
def get_logged_day(person_id: int, logged_on: date, db: Session = Depends(get_db)) -> dict:
    return read_day(db, person_id, logged_on)


@router.put("/api/days/{person_id}/{logged_on}")
def put_logged_day(
    person_id: int,
    logged_on: date,
    payload: DayWrite,
    db: Session = Depends(get_db),
) -> dict:
    return save_scalars(db, person_id, logged_on, payload)


@router.put("/api/days/{person_id}/{logged_on}/meals")
def put_meals(
    person_id: int,
    logged_on: date,
    payload: MealsWrite,
    db: Session = Depends(get_db),
) -> dict:
    return save_meals(db, person_id, logged_on, payload)


@router.get("/api/people/{person_id}/share")
def share_link(person_id: int, db: Session = Depends(get_db)) -> dict:
    token = ensure_share_token(db, person_id)
    return {"token": token, "url": f"{settings.public_base}/share/{token}"}


@router.get("/api/share-link")
def share_link_for_people(person_id: list[int] = Query(), db: Session = Depends(get_db)) -> dict:
    return share_link_for(db, person_id)


def _person_for_cookie(db: Session, request: Request) -> Person:
    raw = request.cookies.get("daily_person", "")
    if raw.isdigit():
        person = db.get(Person, int(raw))
        if person is not None:
            return person
    people = db.scalars(select(Person).order_by(Person.id)).all()
    if len(people) == 1:
        return people[0]
    if not people:
        raise HTTPException(status_code=404, detail="Add a person in Daily before sharing a workout.")
    raise HTTPException(
        status_code=422,
        detail="Open Daily, choose who this phone is for, and share the picture again.",
    )


def _wants_html(request: Request) -> bool:
    return "text/html" in request.headers.get("accept", "")


def _share_refused(detail: str, *, as_html: bool) -> Response:
    logger.warning("Workout share refused: %s", detail)
    if as_html:
        return HTMLResponse(share_page(detail, ok=False), status_code=422)
    raise HTTPException(status_code=422, detail=detail)


async def _shared_picture(request: Request) -> tuple[bytes, str, str]:
    """Accept the picture however the iPhone shortcut happens to send it."""
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type.startswith("image/") or content_type == "application/octet-stream":
        data = await request.body()
        if not data:
            raise WorkoutPhotoError(
                "Daily received an empty picture. In the shortcut, set picture to File and Shortcut Input."
            )
        return data, "", ""
    form = await request.form()
    uploads = []
    texts: dict[str, str] = {}
    for key, value in form.multi_items():
        if isinstance(value, str):
            texts.setdefault(key.lower(), value)
            continue
        if hasattr(value, "read"):
            uploads.append((key.lower(), value))
    chosen = None
    for key, upload in uploads:
        if key in {"picture", "file", "image", "photo"}:
            chosen = upload
            break
    if chosen is None and uploads:
        chosen = uploads[0][1]
    if chosen is None:
        if "picture" in texts:
            raise WorkoutPhotoError(
                "The picture field arrived as text. In the shortcut, change picture to File and set it to Shortcut Input."
            )
        raise WorkoutPhotoError(
            "Daily didn't receive a picture. Add a File field named picture and set it to Shortcut Input."
        )
    data = await chosen.read()
    if not data:
        raise WorkoutPhotoError(
            "Daily received an empty picture. In the shortcut, set picture to File and Shortcut Input."
        )
    return data, texts.get("file_time", ""), texts.get("phone_time", "")


async def _accept_share(
    people: list[Person],
    data: bytes,
    file_time: str,
    phone_time: str,
    db: Session,
    *,
    as_html: bool,
) -> Response:
    try:
        result = add_workout_for_people(db, people, data, file_time, phone_time)
    except WorkoutPhotoError as exc:
        return _share_refused(str(exc), as_html=as_html)
    message = share_message(result)
    if as_html:
        return HTMLResponse(share_page(message, ok=True, logged_on=result["date"]), status_code=201)
    body = {
        "message": message,
        "date": result["date"],
        "taken_at": result["taken_at"],
        "activity": result["activity"],
        "kind": result["kind"],
        "calories": result["calories"],
        "distance_mi": result["distance_mi"],
        "pace": result["pace"],
        "minutes": result["minutes"],
        "names": result["names"],
    }
    return JSONResponse(body, status_code=201)


@router.post("/share/{token}")
async def share_with_token(
    token: str,
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    people = people_for_share_token(db, token)
    try:
        data, file_time, phone_time = await _shared_picture(request)
    except WorkoutPhotoError as exc:
        return _share_refused(str(exc), as_html=False)
    return await _accept_share(people, data, file_time, phone_time, db, as_html=False)


@router.post("/share")
async def share_for_this_phone(
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    try:
        person = _person_for_cookie(db, request)
    except HTTPException as exc:
        if _wants_html(request) and isinstance(exc.detail, str):
            return HTMLResponse(share_page(exc.detail, ok=False), status_code=exc.status_code)
        raise
    try:
        data, file_time, phone_time = await _shared_picture(request)
    except WorkoutPhotoError as exc:
        return _share_refused(str(exc), as_html=_wants_html(request))
    return await _accept_share(
        [person],
        data,
        file_time,
        phone_time,
        db,
        as_html=_wants_html(request),
    )


@router.post("/api/people/{person_id}/workout-photo", status_code=201)
async def post_workout_photo(
    person_id: int,
    picture: UploadFile = File(...),
    file_time: str = Form(""),
    phone_time: str = Form(""),
    db: Session = Depends(get_db),
) -> dict:
    data = await picture.read()
    try:
        return add_workout_from_picture(db, person_id, data, file_time, phone_time)
    except WorkoutPhotoError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/days/{person_id}/{logged_on}/workouts", status_code=201)
def post_workout(
    person_id: int,
    logged_on: date,
    payload: WorkoutIn,
    db: Session = Depends(get_db),
) -> dict:
    return add_workout(db, person_id, logged_on, payload)


@router.delete("/api/workouts/{workout_id}")
def delete_workout(workout_id: int, db: Session = Depends(get_db)) -> dict:
    return remove_workout(db, workout_id)


@router.get("/api/progress")
def progress(person_id: int, today: date | None = None, db: Session = Depends(get_db)) -> dict:
    return progress_for(db, person_id, today or date.today())


@router.get("/api/race")
def race(today: date | None = None, db: Session = Depends(get_db)) -> dict:
    return race_summary(db, today or date.today())


@router.get("/api/advent")
def advent(today: date | None = None, year: int | None = None, db: Session = Depends(get_db)) -> dict:
    if year is not None and not 2000 <= year <= 2100:
        raise HTTPException(status_code=422, detail="Pick a year between 2000 and 2100.")
    return advent_summary(db, today or date.today(), year)


def _journey_url(summary: dict) -> dict:
    summary["url"] = f"{settings.public_base}/journey/{summary['token']}"
    return summary


def _journey_call(work):
    try:
        return _journey_url(work())
    except JourneyNotFound as exc:
        raise HTTPException(status_code=404, detail="That journey is not on this Daily.") from exc
    except JourneyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/journeys", status_code=201)
def post_journey(payload: PersonIn, today: date | None = None, db: Session = Depends(get_db)) -> dict:
    when = today or date.today()
    return _journey_call(lambda: create_guest_journey(db, payload.name, when))


@router.get("/api/journeys/{token}")
def get_journey(token: str, today: date | None = None, db: Session = Depends(get_db)) -> dict:
    when = today or date.today()
    return _journey_call(lambda: guest_summary(db, token, when))


@router.put("/api/journeys/{token}/{logged_on}")
def put_journey_day(
    token: str,
    logged_on: date,
    payload: GuestDayIn,
    today: date | None = None,
    db: Session = Depends(get_db),
) -> dict:
    when = today or date.today()
    return _journey_call(
        lambda: save_guest_day(db, token, logged_on, payload.miles, payload.minutes, when)
    )
