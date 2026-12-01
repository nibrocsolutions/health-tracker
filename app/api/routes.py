from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Person
from app.photos import WorkoutPhotoError
from app.queries import person_or_404
from app.schemas import DayWrite, MealsWrite, PersonIn, WorkoutIn
from app.serialize import person_out
from app.share import share_message, share_page
from app.service import (
    add_workout,
    add_workout_from_picture,
    ensure_share_token,
    marks_between,
    person_for_share_token,
    progress_for,
    read_day,
    remove_person,
    remove_workout,
    save_meals,
    save_scalars,
)

router = APIRouter()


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
    return {"token": token}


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


async def _accept_share(
    person: Person,
    picture: UploadFile,
    file_time: str,
    phone_time: str,
    db: Session,
    *,
    as_html: bool,
) -> Response:
    data = await picture.read()
    try:
        result = add_workout_from_picture(db, person.id, data, file_time, phone_time)
    except WorkoutPhotoError as exc:
        detail = str(exc)
        if as_html:
            return HTMLResponse(share_page(detail, ok=False), status_code=422)
        raise HTTPException(status_code=422, detail=detail) from exc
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
        "minutes": result["minutes"],
    }
    return JSONResponse(body, status_code=201)


@router.post("/share/{token}")
async def share_with_token(
    token: str,
    picture: UploadFile = File(...),
    file_time: str = Form(""),
    phone_time: str = Form(""),
    db: Session = Depends(get_db),
) -> Response:
    person = person_for_share_token(db, token)
    return await _accept_share(person, picture, file_time, phone_time, db, as_html=False)


@router.post("/share")
async def share_for_this_phone(
    request: Request,
    picture: UploadFile = File(...),
    file_time: str = Form(""),
    phone_time: str = Form(""),
    db: Session = Depends(get_db),
) -> Response:
    try:
        person = _person_for_cookie(db, request)
    except HTTPException as exc:
        if _wants_html(request) and isinstance(exc.detail, str):
            return HTMLResponse(share_page(exc.detail, ok=False), status_code=exc.status_code)
        raise
    return await _accept_share(
        person,
        picture,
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
