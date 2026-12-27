from io import BytesIO


def _picture(lines, when=None):
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (900, 520), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 52)
    y = 36
    for line in lines:
        draw.text((40, y), line, fill="black", font=font)
        y += 78
    buf = BytesIO()
    if when:
        exif = Image.Exif()
        exif[36867] = when
        image.save(buf, format="JPEG", quality=95, exif=exif)
    else:
        image.save(buf, format="PNG")
    return buf.getvalue()


def _person(client, name="Alex"):
    created = client.post("/api/people", json={"name": name})
    assert created.status_code == 201, created.text
    return created.json()


def _meals(filled=None):
    filled = filled or {}
    meals = []
    for slot in range(1, 7):
        protein, side = filled.get(slot, ("", ""))
        meals.append({"slot": slot, "protein": protein, "side": side})
    return {"meals": meals}


def test_health_and_home_page(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "app": "Daily"}
    page = client.get("/")
    assert page.status_code == 200
    assert "viewport" in page.text
    assert "Daily" in page.text
    assert 'name="apple-mobile-web-app-capable"' in page.text
    assert 'data-tab="calendar"' in page.text
    assert page.text.index('data-tab="calendar"') < page.text.index('data-tab="today"')
    assert 'data-tab="today"' in page.text
    assert 'data-tab="progress"' in page.text
    assert page.text.index('data-tab="progress"') < page.text.index('data-tab="advent"')
    assert 'data-tab="race"' in page.text
    assert page.text.index('data-tab="advent"') < page.text.index('data-tab="race"')
    assert client.get("/advent").status_code == 200
    assert client.get("/5k").status_code == 200
    script = client.get("/static/js/app.js")
    assert script.status_code == 200
    assert 'tab: "calendar"' in script.text
    assert "Add a workout picture" in script.text
    assert "iPhone share sheet" in script.text
    assert "circled i" in script.text
    assert "search box under that sentence" in script.text
    assert "Continue Shortcut in App" in script.text
    assert "Who gets this workout" in script.text
    assert "handoff" in script.text
    assert "If Format Date is already in the shortcut, delete it." in script.text
    assert "Conversion Error" in script.text
    assert "has not been saved to Photos" in script.text
    assert "405" in script.text
    manifest = client.get("/manifest.webmanifest")
    assert manifest.status_code == 200
    assert manifest.json()["share_target"]["action"] == "/share"
    assert manifest.json()["share_target"]["params"]["files"][0]["name"] == "picture"
    assert '<i class="dot tone-great"></i> Great' in script.text
    assert '<i class="dot tone-rough"></i> Rough' in script.text
    admin = client.get("/admin")
    assert admin.status_code == 200
    assert "/static/js/app.js?v=" in admin.text


def test_people_are_separate_logs(client):
    alex = _person(client, "Alex")
    blake = _person(client, "  Blake  ")
    assert blake["name"] == "Blake"
    again = client.post("/api/people", json={"name": "alex"})
    assert again.status_code == 409
    renamed = client.patch(f"/api/people/{alex['id']}", json={"name": "Alexis"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Alexis"
    listed = client.get("/api/people")
    assert [person["name"] for person in listed.json()] == ["Alexis", "Blake"]


def test_day_meals_movement_and_readings(client):
    person = _person(client)
    day = "2026-11-11"
    path = f"/api/days/{person['id']}/{day}"
    empty = client.get(path)
    assert empty.status_code == 200
    assert empty.json()["id"] is None
    assert len(empty.json()["meals"]) == 6

    saved = client.put(path, json={"feeling": "Good", "notes": "  Slept well.  "})
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["feeling"] == "good"
    assert body["notes"] == "Slept well."
    assert body["id"] is not None

    meals = client.put(
        f"{path}/meals",
        json=_meals({1: ("Egg and cheese", "Berries"), 4: ("Chicken", "Broccoli")}),
    )
    assert meals.status_code == 200, meals.text
    filled = [meal for meal in meals.json()["meals"] if meal["protein"] or meal["side"]]
    assert [(meal["slot"], meal["protein"], meal["side"]) for meal in filled] == [
        (1, "Egg and cheese", "Berries"),
        (4, "Chicken", "Broccoli"),
    ]

    moved = client.post(f"{path}/workouts", json={"kind": "Cardio", "minutes": 30, "notes": "Easy walk"})
    assert moved.status_code == 201, moved.text
    lifted = client.post(f"{path}/workouts", json={"kind": "weights", "minutes": 30})
    assert lifted.status_code == 201, lifted.text
    assert [item["kind"] for item in lifted.json()["workouts"]] == ["cardio", "weights"]

    readings = client.put(
        path,
        json={"feeling": "good", "notes": "Slept well.", "weight_lb": 180.44, "systolic": 118, "diastolic": 76, "pulse": 64},
    )
    assert readings.status_code == 200, readings.text
    assert readings.json()["weight_lb"] == 180.4
    assert readings.json()["systolic"] == 118
    assert readings.json()["pulse"] == 64
    assert readings.json()["meals"][0]["protein"] == "Egg and cheese"

    other = _person(client, "Blake")
    hidden = client.get(f"/api/days/{other['id']}/{day}")
    assert hidden.json()["id"] is None


def test_readings_are_optional_and_checked(client):
    person = _person(client)
    path = f"/api/days/{person['id']}/2026-11-12"
    light = client.put(path, json={"weight_lb": 10})
    assert light.status_code == 422
    assert "40 and 800" in light.json()["detail"]
    upside = client.put(path, json={"systolic": 70, "diastolic": 90})
    assert upside.status_code == 422
    assert "higher than the bottom" in upside.json()["detail"]
    half = client.put(path, json={"systolic": 120})
    assert half.status_code == 422
    assert "both" in half.json()["detail"].lower()
    pulse = client.put(path, json={"pulse": 60})
    assert pulse.status_code == 422
    short = client.post(f"{path}/workouts", json={"kind": "cardio", "minutes": 2})
    assert short.status_code == 422
    assert "5 and 180" in short.json()["detail"]
    missing = client.get("/api/days/999/2026-11-12")
    assert missing.status_code == 404


def test_calendar_marks_and_clearing_a_day(client):
    person = _person(client)
    day = "2026-11-11"
    path = f"/api/days/{person['id']}/{day}"
    client.put(f"{path}/meals", json=_meals({2: ("Yogurt", "Apple")}))
    client.post(f"{path}/workouts", json={"kind": "weights", "minutes": 30, "notes": "Squat"})
    client.put(path, json={"feeling": "okay", "notes": "Steady", "weight_lb": 181.2, "systolic": 122, "diastolic": 78})
    marks = client.get("/api/days", params={"person_id": person["id"], "start": "2026-11-01", "end": "2026-11-30"})
    assert marks.status_code == 200, marks.text
    assert len(marks.json()["days"]) == 1
    mark = marks.json()["days"][0]
    assert mark["date"] == day
    assert mark["meals"] == 1
    assert mark["workouts"] == 1
    assert mark["weights_minutes"] == 30
    assert mark["weight_lb"] == 181.2
    assert mark["feeling"] == "okay"
    assert mark["has_notes"] is True

    outside = client.get("/api/days", params={"person_id": person["id"], "start": "2026-10-01", "end": "2026-10-31"})
    assert outside.json()["days"] == []
    backwards = client.get("/api/days", params={"person_id": person["id"], "start": "2026-12-02", "end": "2026-11-01"})
    assert backwards.status_code == 422

    cleared = client.put(f"{path}/meals", json=_meals())
    assert cleared.json()["id"] is not None
    workout_id = cleared.json()["workouts"][0]["id"]
    removed = client.delete(f"/api/workouts/{workout_id}")
    assert removed.status_code == 200, removed.text
    assert removed.json()["workouts"] == []
    blank = client.put(path, json={"feeling": "", "notes": "", "weight_lb": None, "systolic": None, "diastolic": None, "pulse": None, "water_glasses": 0})
    assert blank.json()["id"] is None
    quiet = client.get("/api/days", params={"person_id": person["id"], "start": "2026-11-01", "end": "2026-11-30"})
    assert quiet.json()["days"] == []


def test_week_progress_starts_on_sunday(client):
    person = _person(client)
    client.put(
        f"/api/days/{person['id']}/2026-11-11/meals",
        json=_meals({1: ("Eggs", "Spinach"), 2: ("Tuna", "Carrots")}),
    )
    client.post(f"/api/days/{person['id']}/2026-11-11/workouts", json={"kind": "cardio", "minutes": 30})
    client.post(f"/api/days/{person['id']}/2026-11-12/workouts", json={"kind": "weights", "minutes": 25})
    client.put(f"/api/days/{person['id']}/2026-11-08", json={"feeling": "great", "weight_lb": 180, "water_glasses": 2, "sleep_hours": 7.5})
    client.put(f"/api/days/{person['id']}/2026-11-11", json={"water_glasses": 6, "sleep_hours": 8})
    client.put(f"/api/days/{person['id']}/2026-11-14", json={"systolic": 118, "diastolic": 76, "pulse": 62})
    client.put(f"/api/days/{person['id']}/2026-11-07", json={"feeling": "low", "water_glasses": 5, "sleep_hours": 6})
    progress = client.get("/api/progress", params={"person_id": person["id"], "today": "2026-11-11"})
    assert progress.status_code == 200, progress.text
    week = progress.json()["week"]
    assert week["start"] == "2026-11-08"
    assert week["end"] == "2026-11-14"
    assert week["meals"] == 2
    assert week["possible_meals"] == 42
    assert week["workouts"] == 2
    assert week["cardio_minutes"] == 30
    assert week["weights_minutes"] == 25
    assert week["days_logged"] == 4
    assert week["water_glasses"] == 8
    assert week["sleep_hours"] == 15.5
    assert week["feelings"][0] == {"date": "2026-11-08", "feeling": "great"}
    assert week["feelings"][3]["date"] == "2026-11-11"
    assert week["feelings"][-1]["date"] == "2026-11-14"
    assert [row["date"] for row in progress.json()["weights"]] == ["2026-11-08"]
    assert progress.json()["pressures"][0]["systolic"] == 118
    saturday = client.get("/api/progress", params={"person_id": person["id"], "today": "2026-11-07"})
    assert saturday.json()["week"]["start"] == "2026-11-01"
    assert saturday.json()["week"]["days_logged"] == 1
    assert saturday.json()["week"]["water_glasses"] == 5
    assert saturday.json()["week"]["sleep_hours"] == 6


def test_removing_a_person_removes_their_days(client):
    person = _person(client)
    client.put(f"/api/days/{person['id']}/2026-11-11", json={"notes": "Keep"})
    removed = client.delete(f"/api/people/{person['id']}")
    assert removed.status_code == 204
    assert client.get("/api/people").json() == []
    missing = client.get(f"/api/days/{person['id']}/2026-11-11")
    assert missing.status_code == 404
    summary = client.get("/api/admin/summary")
    assert summary.json()["days"] == 0
    assert summary.json()["people"] == []


def test_water_glasses_count_and_clear(client):
    person = _person(client)
    path = f"/api/days/{person['id']}/2026-11-11"
    saved = client.put(path, json={"notes": "Morning", "water_glasses": 6})
    assert saved.status_code == 200, saved.text
    assert saved.json()["water_glasses"] == 6
    assert saved.json()["notes"] == "Morning"
    marks = client.get("/api/days", params={"person_id": person["id"], "start": "2026-11-11", "end": "2026-11-11"})
    assert marks.json()["days"][0]["water_glasses"] == 6
    kept = client.put(path, json={"notes": "Morning", "water_glasses": 0})
    assert kept.json()["water_glasses"] is None
    assert kept.json()["notes"] == "Morning"
    gone = client.put(path, json={"notes": "", "water_glasses": None})
    assert gone.json()["id"] is None
    too_many = client.put(path, json={"water_glasses": 41})
    assert too_many.status_code == 422
    assert "0 and 40" in too_many.json()["detail"]
    script = client.get("/static/js/app.js")
    assert 'data-act="water"' in script.text
    assert "glasses of water" in script.text


def test_existing_database_gains_water_column(client):
    from app.database import engine, ensure_columns

    person = _person(client)
    path = f"/api/days/{person['id']}/2026-11-11"
    client.put(path, json={"notes": "Keep", "water_glasses": 4})
    with engine.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE days RENAME COLUMN water_glasses TO water_old")
    ensure_columns()
    ensure_columns()
    with engine.begin() as conn:
        columns = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(days)")}
    assert "water_glasses" in columns
    loaded = client.get(path)
    assert loaded.status_code == 200, loaded.text
    assert loaded.json()["notes"] == "Keep"
    assert loaded.json()["water_glasses"] is None


def test_sleep_hours_count_and_clear(client):
    person = _person(client)
    path = f"/api/days/{person['id']}/2026-11-11"
    saved = client.put(path, json={"notes": "Rested", "sleep_hours": 7.5, "water_glasses": 4})
    assert saved.status_code == 200, saved.text
    assert saved.json()["sleep_hours"] == 7.5
    assert saved.json()["water_glasses"] == 4
    whole = client.put(path, json={"notes": "Rested", "sleep_hours": 8, "water_glasses": 4})
    assert whole.json()["sleep_hours"] == 8
    marks = client.get("/api/days", params={"person_id": person["id"], "start": "2026-11-11", "end": "2026-11-11"})
    assert marks.json()["days"][0]["sleep_hours"] == 8
    kept = client.put(path, json={"notes": "Rested", "sleep_hours": 0, "water_glasses": 4})
    assert kept.json()["sleep_hours"] is None
    assert kept.json()["water_glasses"] == 4
    half = client.put(path, json={"sleep_hours": 0.5})
    assert half.json()["sleep_hours"] == 0.5
    too_long = client.put(path, json={"sleep_hours": 24.5})
    assert too_long.status_code == 422
    assert "0 and 24" in too_long.json()["detail"]
    uneven = client.put(path, json={"sleep_hours": 7.25})
    assert uneven.status_code == 422
    assert "half-hour" in uneven.json()["detail"]
    script = client.get("/static/js/app.js")
    assert 'name="sleep_hours"' in script.text
    assert "Save sleep" in script.text
    assert "hours of sleep" in script.text


def test_existing_database_gains_sleep_column(client):
    from app.database import engine, ensure_columns

    person = _person(client)
    path = f"/api/days/{person['id']}/2026-11-11"
    client.put(path, json={"notes": "Keep", "sleep_hours": 7.5})
    with engine.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE days RENAME COLUMN sleep_hours TO sleep_old")
    ensure_columns()
    ensure_columns()
    with engine.begin() as conn:
        columns = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(days)")}
    assert "sleep_hours" in columns
    loaded = client.get(path)
    assert loaded.status_code == 200, loaded.text
    assert loaded.json()["notes"] == "Keep"
    assert loaded.json()["sleep_hours"] is None


def test_workout_picture_uses_the_time_it_was_taken(client):
    person = _person(client, "Skyler")
    picture = _picture(
        ["Outdoor Walk", "Active Calories", "131 CAL", "Distance", "1.90 MI"],
        when="2026:11:03 07:40:00",
    )
    added = client.post(
        f"/api/people/{person['id']}/workout-photo",
        files={"picture": ("walk.jpg", picture, "image/jpeg")},
        data={"file_time": "2026-12-01T09:00", "phone_time": "2026-12-01T09:05"},
    )
    assert added.status_code == 201, added.text
    body = added.json()
    assert body["date"] == "2026-11-03"
    assert body["taken_at"] == "07:40"
    assert body["activity"] == "Outdoor Walk"
    assert body["kind"] == "cardio"
    assert body["calories"] == 131
    assert body["distance_mi"] == 1.9
    assert body["minutes"] is None
    workout = body["day"]["workouts"][0]
    assert workout["activity"] == "Outdoor Walk"
    assert workout["minutes"] is None
    assert workout["taken_at"] == "07:40"

    blank = _picture([" "])
    refused = client.post(
        f"/api/people/{person['id']}/workout-photo",
        files={"picture": ("blank.png", blank, "image/png")},
        data={"phone_time": "2026-11-03T08:00"},
    )
    assert refused.status_code == 422
    assert "Couldn't read a workout" in refused.json()["detail"]
    same_day = client.get(f"/api/days/{person['id']}/2026-11-03").json()
    assert len(same_day["workouts"]) == 1

    other = client.get(f"/api/days/{person['id']}/2026-11-04")
    assert other.json()["id"] is None

    not_a_picture = client.post(
        f"/api/people/{person['id']}/workout-photo",
        files={"picture": ("notes.txt", b"not a picture", "text/plain")},
        data={"phone_time": "2026-11-03T08:00"},
    )
    assert not_a_picture.status_code == 422
    assert "couldn't open that picture" in not_a_picture.json()["detail"]


def test_workout_picture_without_a_camera_time_uses_the_file_time(client):
    person = _person(client, "Reese")
    picture = _picture(["Outdoor Walk", "131 CAL", "1.90 MI"])
    added = client.post(
        f"/api/people/{person['id']}/workout-photo",
        files={"picture": ("walk.png", picture, "image/png")},
        data={"file_time": "2026-11-04T18:05", "phone_time": "2026-12-01T09:05"},
    )
    assert added.status_code == 201, added.text
    assert added.json()["date"] == "2026-11-04"
    assert added.json()["taken_at"] == "18:05"

    old_clock = _picture(["Outdoor Walk", "90 CAL"], when="1999:01:01 06:00:00")
    filed = client.post(
        f"/api/people/{person['id']}/workout-photo",
        files={"picture": ("old.jpg", old_clock, "image/jpeg")},
        data={"file_time": "2026-11-05T08:15", "phone_time": "2026-12-01T09:05"},
    )
    assert filed.status_code == 201, filed.text
    assert filed.json()["date"] == "2026-11-05"
    assert filed.json()["taken_at"] == "08:15"


def test_strength_picture_counts_as_weights(client):
    person = _person(client, "Quinn")
    picture = _picture(["Strength Training", "40 MIN"], when="2026:11:06 16:10:00")
    added = client.post(
        f"/api/people/{person['id']}/workout-photo",
        files={"picture": ("lift.jpg", picture, "image/jpeg")},
        data={"phone_time": "2026-12-01T09:05"},
    )
    assert added.status_code == 201, added.text
    body = added.json()
    assert body["kind"] == "weights"
    assert body["activity"] == "Strength Training"
    assert body["minutes"] == 40
    assert body["date"] == "2026-11-06"

    exported = client.get("/api/admin/export").json()
    row = exported["workouts"][0]
    assert row["activity"] == "Strength Training"
    assert row["minutes"] == 40
    assert row["calories"] is None
    client.post("/api/people", json={"name": "Someone Else"})
    restored = client.post("/api/admin/import", json=exported)
    assert restored.status_code == 200, restored.text
    people = client.get("/api/people").json()
    loaded = client.get(f"/api/days/{people[0]['id']}/2026-11-06").json()
    assert loaded["workouts"][0]["activity"] == "Strength Training"
    assert loaded["workouts"][0]["minutes"] == 40
    assert loaded["workouts"][0]["kind"] == "weights"


def test_old_workout_table_keeps_rows_and_accepts_a_picture(client):
    person = _person(client, "Morgan")
    saved = client.put(
        f"/api/days/{person['id']}/2026-11-02",
        json={"feeling": "good"},
    ).json()
    from app.database import engine, ensure_columns

    with engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE workouts")
        conn.exec_driver_sql(
            """
            CREATE TABLE workouts (
                id INTEGER NOT NULL PRIMARY KEY,
                day_id INTEGER NOT NULL,
                kind VARCHAR(20) NOT NULL,
                minutes INTEGER NOT NULL,
                notes VARCHAR(200) NOT NULL,
                created_at DATETIME NOT NULL
            )
            """
        )
        conn.exec_driver_sql(
            "INSERT INTO workouts (day_id, kind, minutes, notes, created_at) VALUES (?, 'cardio', 30, 'kept', '2026-11-02 12:00:00')",
            (saved["id"],),
        )
    ensure_columns()
    loaded = client.get(f"/api/days/{person['id']}/2026-11-02").json()
    assert loaded["workouts"][0]["minutes"] == 30
    assert loaded["workouts"][0]["notes"] == "kept"
    assert loaded["workouts"][0]["activity"] is None
    picture = _picture(["Outdoor Walk", "131 CAL", "1.90 MI"], when="2026:11:02 19:20:00")
    added = client.post(
        f"/api/people/{person['id']}/workout-photo",
        files={"picture": ("walk.jpg", picture, "image/jpeg")},
        data={"phone_time": "2026-12-01T09:05"},
    )
    assert added.status_code == 201, added.text
    assert added.json()["minutes"] is None
    again = client.get(f"/api/days/{person['id']}/2026-11-02").json()
    assert len(again["workouts"]) == 2
    photo = next(item for item in again["workouts"] if item["activity"] == "Outdoor Walk")
    assert photo["calories"] == 131
    assert photo["distance_mi"] == 1.9
    assert photo["minutes"] is None
    assert photo["taken_at"] == "19:20"


def test_share_sheet_logs_the_picture_for_that_person(client):
    lane = _person(client, "Lane")
    blake = _person(client, "Blake")
    link = client.get(f"/api/people/{lane['id']}/share")
    assert link.status_code == 200, link.text
    token = link.json()["token"]
    assert link.json()["url"] == f"https://health.nibrocsolutions.com/share/{token}"
    assert client.get(f"/api/people/{lane['id']}/share").json()["token"] == token

    picture = _picture(["Outdoor Walk", "131 CAL", "1.90 MI"], when="2026:11:03 07:40:00")
    shared = client.post(
        f"/share/{token}",
        files={"picture": ("walk.jpg", picture, "image/jpeg")},
        data={"phone_time": "2026-12-01T09:05"},
    )
    assert shared.status_code == 201, shared.text
    body = shared.json()
    assert body["message"] == "Outdoor Walk added for Tue, Nov 3 at 7:40 AM."
    assert body["date"] == "2026-11-03"
    assert body["activity"] == "Outdoor Walk"
    assert body["minutes"] is None
    assert client.get(f"/api/days/{lane['id']}/2026-11-03").json()["workouts"][0]["calories"] == 131
    assert client.get(f"/api/days/{blake['id']}/2026-11-03").json()["id"] is None

    unknown = client.post(
        "/share/not-a-real-token",
        files={"picture": ("walk.jpg", picture, "image/jpeg")},
    )
    assert unknown.status_code == 404

    blank = client.post(
        f"/share/{token}",
        files={"picture": ("blank.png", _picture([" "]), "image/png")},
        data={"phone_time": "2026-11-03T08:00"},
    )
    assert blank.status_code == 422
    assert "Couldn't read a workout" in blank.json()["detail"]

    other = _picture(["Outdoor Walk", "90 CAL"])
    client.cookies.set("daily_person", str(blake["id"]))
    page = client.post(
        "/share",
        files={"picture": ("walk.png", other, "image/png")},
        data={"file_time": "2026-11-04T18:05"},
        headers={"Accept": "text/html"},
    )
    client.cookies.clear()
    assert page.status_code == 201, page.text
    assert "text/html" in page.headers["content-type"]
    assert "Outdoor Walk added for Wed, Nov 4 at 6:05 PM." in page.text
    assert 'href="/?date=2026-11-04"' in page.text
    assert client.get(f"/api/days/{blake['id']}/2026-11-04").json()["workouts"][0]["taken_at"] == "18:05"

    confused = client.post(
        "/share",
        files={"picture": ("walk.png", other, "image/png")},
        headers={"Accept": "application/json"},
    )
    assert confused.status_code == 422

    exported = client.get("/api/admin/export").json()
    saved = next(person for person in exported["people"] if person["name"] == "Lane")
    assert saved["share_token"] == token
    restored = client.post("/api/admin/import", json=exported)
    assert restored.status_code == 200, restored.text
    again = client.post(
        f"/share/{token}",
        files={"picture": ("lift.png", _picture(["Strength Training", "40 MIN"]), "image/png")},
        data={"phone_time": "2026-11-06T16:10"},
    )
    assert again.status_code == 201, again.text
    assert again.json()["kind"] == "weights"
    assert again.json()["message"].startswith("Strength Training added")


def test_one_picture_is_added_for_each_checked_person(client):
    rob = _person(client, "Rob")
    jenny = _person(client, "Jenny")
    link = client.get("/api/share-link", params=[("person_id", rob["id"]), ("person_id", jenny["id"])])
    assert link.status_code == 200, link.text
    body = link.json()
    assert body["names"] == ["Jenny", "Rob"]
    assert body["url"] == f"https://health.nibrocsolutions.com/share/{body['token']}"
    again = client.get("/api/share-link", params=[("person_id", jenny["id"]), ("person_id", rob["id"])])
    assert again.json()["token"] == body["token"]
    alone = client.get("/api/share-link", params={"person_id": rob["id"]})
    assert alone.json()["token"] == client.get(f"/api/people/{rob['id']}/share").json()["token"]
    assert alone.json()["token"] != body["token"]

    picture = _picture(["Outdoor Walk", "131 CAL", "1.90 MI"], when="2026:11:03 07:40:00")
    shared = client.post(
        f"/share/{body['token']}",
        files={"picture": ("walk.jpg", picture, "image/jpeg")},
        data={"phone_time": "2026-12-01T09:05"},
    )
    assert shared.status_code == 201, shared.text
    assert shared.json()["message"] == "Outdoor Walk added for Jenny and Rob for Tue, Nov 3 at 7:40 AM."
    assert shared.json()["names"] == ["Jenny", "Rob"]
    for person in (rob, jenny):
        day = client.get(f"/api/days/{person['id']}/2026-11-03").json()
        assert day["workouts"][0]["activity"] == "Outdoor Walk"
        assert day["workouts"][0]["calories"] == 131

    exported = client.get("/api/admin/export").json()
    assert exported["share_groups"][0]["token"] == body["token"]
    restored = client.post("/api/admin/import", json=exported)
    assert restored.status_code == 200, restored.text
    kept = client.post(
        f"/share/{body['token']}",
        files={"picture": ("walk.jpg", picture, "image/jpeg")},
        data={"phone_time": "2026-12-01T09:05"},
    )
    assert kept.status_code == 201, kept.text

    removed = client.delete(f"/api/people/{rob['id']}")
    assert removed.status_code == 204, removed.text
    gone = client.post(
        f"/share/{body['token']}",
        files={"picture": ("walk.jpg", picture, "image/jpeg")},
        data={"phone_time": "2026-12-01T09:05"},
    )
    assert gone.status_code == 404


def test_share_accepts_an_iphone_photo_under_another_field_name(client):
    person = _person(client, "Harper")
    token = client.get(f"/api/people/{person['id']}/share").json()["token"]
    from io import BytesIO

    from PIL import Image
    from pillow_heif import register_heif_opener

    register_heif_opener()
    image = Image.open(BytesIO(_picture(["Outdoor Walk", "131 CAL", "1.90 MI"], when="2026:11:03 07:40:00")))
    heic = BytesIO()
    image.save(heic, format="HEIF")
    shared = client.post(
        f"/share/{token}",
        files={"Photo": ("walk.heic", heic.getvalue(), "image/heic")},
        data={"phone_time": "2026-12-01T09:05"},
    )
    assert shared.status_code == 201, shared.text
    assert shared.json()["activity"] == "Outdoor Walk"
    assert shared.json()["date"] == "2026-11-03"
    assert shared.json()["calories"] == 131

    text_field = client.post(
        f"/share/{token}",
        data={"picture": "Shortcut Input", "phone_time": "2026-11-03T08:00"},
    )
    assert text_field.status_code == 422
    assert "change picture to File" in text_field.json()["detail"]

    missing = client.post(f"/share/{token}", data={"phone_time": "2026-11-03T08:00"})
    assert missing.status_code == 422
    assert "didn't receive a picture" in missing.json()["detail"]


def test_picture_keeps_seconds_in_the_workout_time(client):
    person = _person(client, "Blair")
    picture = _picture(["Outdoor Walk", "0:56:05", "3.10 MI", "18:05 /MI"], when="2026:12:27 11:23:00")
    added = client.post(
        f"/api/people/{person['id']}/workout-photo",
        files={"picture": ("walk.jpg", picture, "image/jpeg")},
        data={"phone_time": "2026-12-27T12:30"},
    )
    assert added.status_code == 201, added.text
    body = added.json()
    assert body["minutes"] == 56 + 5 / 60
    assert body["pace"] == "18:05/mi"
    assert body["distance_mi"] == 3.1
    loaded = client.get(f"/api/days/{person['id']}/2026-12-27").json()
    assert loaded["workouts"][0]["minutes"] == 56 + 5 / 60


def test_picture_time_and_pace_are_kept(client):
    person = _person(client, "Avery")
    ranged = _picture(["Outdoor Walk", "7:40 AM - 8:15 AM", "131 CAL", "10:32 /MI"])
    added = client.post(
        f"/api/people/{person['id']}/workout-photo",
        files={"picture": ("walk.png", ranged, "image/png")},
        data={"file_time": "2026-11-03T15:00", "phone_time": "2026-12-01T21:10"},
    )
    assert added.status_code == 201, added.text
    body = added.json()
    assert body["date"] == "2026-11-03"
    assert body["taken_at"] == "07:40"
    assert body["minutes"] == 35
    assert body["pace"] == "10:32/mi"
    assert body["day"]["workouts"][0]["pace"] == "10:32/mi"

    plain = _picture(["Outdoor Walk", "90 CAL"], when="2026:11:04 18:05:00")
    kept = client.post(
        f"/api/people/{person['id']}/workout-photo",
        files={"picture": ("later.jpg", plain, "image/jpeg")},
        data={"phone_time": "2026-12-01T21:10"},
    )
    assert kept.status_code == 201, kept.text
    assert kept.json()["taken_at"] == "18:05"
    assert kept.json()["minutes"] is None
    assert kept.json()["pace"] is None

    from app.database import engine, ensure_columns

    with engine.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE workouts DROP COLUMN pace")
    ensure_columns()
    with engine.begin() as conn:
        columns = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(workouts)")}
    assert "pace" in columns
    loaded = client.get(f"/api/days/{person['id']}/2026-11-03").json()
    assert loaded["workouts"][0]["activity"] == "Outdoor Walk"
    assert loaded["workouts"][0]["pace"] is None


def test_printed_date_on_the_picture_beats_the_share_day(client):
    person = _person(client, "Drew")
    picture = _picture(
        ["Tue, Dec 1", "Outdoor Walk", "7:53 AM - 8:29 AM", "131 CAL", "1.90 MI"],
        when="2026:12:02 10:16:00",
    )
    added = client.post(
        f"/api/people/{person['id']}/workout-photo",
        files={"picture": ("walk.jpg", picture, "image/jpeg")},
        data={"file_time": "2026-12-02T10:16", "phone_time": "2026-12-02T10:16"},
    )
    assert added.status_code == 201, added.text
    body = added.json()
    assert body["date"] == "2026-12-01"
    assert body["taken_at"] == "07:53"
    assert body["minutes"] == 36
    assert body["activity"] == "Outdoor Walk"
    assert body["calories"] == 131
    assert client.get(f"/api/days/{person['id']}/2026-12-02").json()["id"] is None
    assert client.get(f"/api/days/{person['id']}/2026-12-01").json()["workouts"][0]["taken_at"] == "07:53"


def test_existing_people_gain_a_share_link_column(client):
    person = _person(client, "Casey")
    from app.database import engine, ensure_columns

    with engine.begin() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        conn.exec_driver_sql("ALTER TABLE people RENAME TO people_old")
        conn.exec_driver_sql(
            """
            CREATE TABLE people (
                id INTEGER NOT NULL PRIMARY KEY,
                name VARCHAR(40) NOT NULL,
                created_at DATETIME NOT NULL
            )
            """
        )
        conn.exec_driver_sql("INSERT INTO people (id, name, created_at) SELECT id, name, created_at FROM people_old")
        conn.exec_driver_sql("DROP TABLE people_old")
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")
    ensure_columns()
    with engine.begin() as conn:
        columns = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(people)")}
    assert "share_token" in columns
    link = client.get(f"/api/people/{person['id']}/share")
    assert link.status_code == 200, link.text
    assert link.json()["token"]


def _movement(person_id, on, **kwargs):
    from datetime import date

    from sqlalchemy import select

    from app.database import SessionLocal
    from app.models import DayLog, Workout

    db = SessionLocal()
    try:
        logged = date.fromisoformat(on)
        day = db.scalar(select(DayLog).where(DayLog.person_id == person_id, DayLog.logged_on == logged))
        if day is None:
            day = DayLog(person_id=person_id, logged_on=logged, feeling="", notes="")
            db.add(day)
            db.flush()
        db.add(
            Workout(
                day_id=day.id,
                kind=kwargs.get("kind", "cardio"),
                minutes=kwargs.get("minutes", 35),
                notes="",
                activity=kwargs.get("activity", "Outdoor Walk"),
                calories=kwargs.get("calories"),
                distance_mi=kwargs.get("miles"),
                pace=kwargs.get("pace"),
                taken_at=kwargs.get("taken_at"),
            )
        )
        db.commit()
    finally:
        db.close()


def test_advent_adventure_uses_rob_and_jenny_through_december_24(client):
    rob = _person(client, "Rob")
    jenny = _person(client, "jenny")
    other = _person(client, "Alex")
    _movement(rob["id"], "2026-11-30", miles=8, taken_at="08:00")
    _movement(rob["id"], "2026-12-01", miles=1.9, minutes=35, calories=131, pace="18:41/mi", taken_at="07:53")
    _movement(jenny["id"], "2026-12-01", miles=2.5, minutes=40, taken_at="18:10")
    _movement(rob["id"], "2026-12-02", kind="weights", activity="Strength Training", minutes=30, miles=None)
    _movement(other["id"], "2026-12-02", miles=10)
    _movement(rob["id"], "2026-12-03", miles=3, minutes=50, taken_at="06:40")
    _movement(jenny["id"], "2026-12-25", miles=4)

    journey = client.get("/api/advent", params={"today": "2026-12-03"})
    assert journey.status_code == 200, journey.text
    body = journey.json()
    assert body["year"] == 2026
    assert body["start"] == "2026-12-01"
    assert body["end"] == "2026-12-24"
    assert body["goal_miles"] == 90
    assert body["reached"] is False
    assert body["miles"] == 4.9
    assert body["miles_left"] == 85.1
    assert body["leaders"] == ["Rob"]
    assert body["minutes"] == 155
    assert body["walks"] == 4
    assert body["days_on_road"] == 2
    assert [person["name"] for person in body["people"]] == ["Rob", "jenny"]
    assert body["people"][0]["miles"] == 4.9
    assert body["people"][1]["miles"] == 2.5
    assert len(body["days"]) == 24
    first = body["days"][0]
    assert first["date"] == "2026-12-01"
    assert first["miles"] == 2.5
    assert [walk["person"] for walk in first["walks"]] == ["Rob", "jenny"]
    assert first["walks"][0]["pace"] == "18:41/mi"
    quiet = body["days"][1]
    assert quiet["date"] == "2026-12-02"
    assert quiet["miles"] == 0
    assert quiet["minutes"] == 30
    assert quiet["walks"][0]["activity"] == "Strength Training"
    assert body["days"][2]["today"] is True
    assert body["days"][3]["future"] is True
    assert body["days"][-1]["date"] == "2026-12-24"

    _movement(rob["id"], "2026-12-04", miles=86, minutes=100)
    arrived = client.get("/api/advent", params={"today": "2026-12-03"})
    assert arrived.json()["miles"] == 90.9
    assert arrived.json()["miles_left"] == 0
    assert arrived.json()["reached"] is True
    assert arrived.json()["days"][3]["future"] is True

    removed = client.delete(f"/api/people/{jenny['id']}")
    assert removed.status_code == 204, removed.text
    alone = client.get("/api/advent", params={"today": "2026-12-03"})
    assert alone.json()["people"][1] == {"name": "Jenny", "found": False, "miles": 0, "minutes": 0, "walks": 0}
    assert alone.json()["miles"] == 90.9

    missing = client.get("/api/advent", params={"today": "2026-12-03", "year": 2025})
    assert missing.json()["miles"] == 0
    assert missing.json()["people"][0]["found"] is True
    assert missing.json()["people"][1]["found"] is False
    january = client.get("/api/advent", params={"today": "2027-01-05"})
    assert january.json()["year"] == 2026
    assert january.json()["days"][0]["future"] is False
    bad_year = client.get("/api/advent", params={"year": 1999})
    assert bad_year.status_code == 422

    script = client.get("/static/js/app.js")
    assert "Advent Adventure" in script.text
    assert "Nazareth" in script.text
    assert "Bethlehem" in script.text
    assert "enrolled with Mary his espoused wife, who was with child" in script.text
    assert "to be taxed" not in script.text
    assert "not added together" in script.text


def test_shared_journey_is_separate_from_the_health_log(client):
    assert client.get("/journey").status_code == 200
    assert client.get("/journey/").status_code == 200
    assert 'class="journey"' in client.get("/journey").text or "journey" in client.get("/journey").text
    rob = _person(client, "Rob")
    _movement(rob["id"], "2026-12-01", miles=1.9, minutes=35)

    started = client.post("/api/journeys", params={"today": "2026-12-14"}, json={"name": " Sam "})
    assert started.status_code == 201, started.text
    body = started.json()
    token = body["token"]
    assert body["name"] == "Sam"
    assert body["year"] == 2026
    assert body["miles"] == 0
    assert body["url"] == f"https://health.nibrocsolutions.com/journey/{token}"
    assert client.get(f"/journey/{token}").status_code == 200
    assert "Sam" not in [person["name"] for person in client.get("/api/people").json()]

    saved = client.put(
        f"/api/journeys/{token}/2026-12-01",
        params={"today": "2026-12-14"},
        json={"miles": 3.5, "minutes": 40},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["miles"] == 3.5
    assert saved.json()["miles_left"] == 86.5
    assert saved.json()["days"][0]["walks"][0]["activity"] == "Walk"
    assert saved.json()["days"][13]["today"] is True
    assert saved.json()["days"][14]["future"] is True

    added = client.put(
        f"/api/journeys/{token}/2026-12-02",
        params={"today": "2026-12-14"},
        json={"miles": 2, "minutes": 30},
    )
    assert added.json()["miles"] == 5.5
    quiet = client.put(
        f"/api/journeys/{token}/2026-12-03",
        params={"today": "2026-12-14"},
        json={"minutes": 20},
    )
    assert quiet.json()["miles"] == 5.5
    assert quiet.json()["days"][2]["miles"] == 0
    assert quiet.json()["days"][2]["minutes"] == 20
    cleared = client.put(
        f"/api/journeys/{token}/2026-12-02",
        params={"today": "2026-12-14"},
        json={"miles": None, "minutes": None},
    )
    assert cleared.json()["miles"] == 3.5
    assert cleared.json()["days"][1]["walks"] == []

    assert client.put(f"/api/journeys/{token}/2026-12-25", json={"miles": 1}).status_code == 422
    assert client.put(f"/api/journeys/{token}/2026-12-04", json={"miles": 150}).status_code == 422
    assert client.get("/api/journeys/not-a-real-journey").status_code == 404
    assert client.post("/api/journeys", json={"name": " "}).status_code == 422

    advent = client.get("/api/advent", params={"today": "2026-12-14"})
    assert advent.json()["miles"] == 1.9

    arrived = client.put(
        f"/api/journeys/{token}/2026-12-04",
        params={"today": "2026-12-14"},
        json={"miles": 90},
    )
    assert arrived.json()["miles"] == 93.5
    assert arrived.json()["reached"] is True

    other = client.post("/api/journeys", params={"today": "2027-01-02"}, json={"name": "Pat"})
    assert other.status_code == 201, other.text
    assert other.json()["year"] == 2026
    assert other.json()["miles"] == 0

    exported = client.get("/api/admin/export").json()
    assert exported["journeys"][0]["name"] == "Sam"
    assert exported["journeys"][0]["days"][0]["miles"] == 3.5
    older = {
        "format": "health-backup",
        "version": 1,
        "people": [],
        "days": [],
        "meals": [],
        "workouts": [],
    }
    kept = client.post("/api/admin/import", json=older)
    assert kept.status_code == 200, kept.text
    assert client.get(f"/api/journeys/{token}").json()["miles"] == 93.5

    restored = client.post("/api/admin/import", json=exported)
    assert restored.status_code == 200, restored.text
    assert client.get(f"/api/journeys/{token}").json()["miles"] == 93.5
    assert client.get("/api/people").json()[0]["name"] == "Rob"

    empty = dict(older)
    empty["journeys"] = []
    wiped = client.post("/api/admin/import", json=empty)
    assert wiped.status_code == 200, wiped.text
    assert client.get(f"/api/journeys/{token}").status_code == 404

    script = client.get("/static/js/app.js")
    assert "Start your own journey" in script.text
    assert "Tap a day to add miles and minutes." in script.text


def test_lotide_5k_tracks_distance_time_and_pace(client):
    rob = _person(client, "Rob")
    jenny = _person(client, "jenny")
    other = _person(client, "Alex")
    _movement(rob["id"], "2026-12-01", miles=1.9, minutes=35, pace="18:41/mi")
    _movement(rob["id"], "2027-01-10", miles=3.11, minutes=55, pace="17:40/mi", activity="Outdoor Run")
    _movement(rob["id"], "2027-01-17", miles=6.2, minutes=110, pace="17:44/mi")
    _movement(jenny["id"], "2027-02-01", miles=3.1, minutes=58, pace="18:41/mi")
    _movement(other["id"], "2027-02-02", miles=3.1, minutes=40, pace="12:00/mi")
    _movement(rob["id"], "2027-02-03", miles=3.1, minutes=54, pace="17:25/mi", activity="Outdoor Run")
    _movement(rob["id"], "2027-02-03", miles=3.1, minutes=50, pace="16:08/mi", activity="Outdoor Walk", taken_at="07:15")
    _movement(jenny["id"], "2027-02-03", miles=3.1, minutes=59, pace="19:02/mi", activity="Outdoor Run")
    _movement(jenny["id"], "2027-02-03", miles=3.1, minutes=50, pace="16:08/mi", activity="Outdoor Walk", taken_at="07:15")
    _movement(jenny["id"], "2027-02-03", miles=1.2, minutes=24, pace="20:00/mi", activity="Outdoor Walk")

    goal = client.get("/api/race", params={"today": "2026-12-27"})
    assert goal.status_code == 200, goal.text
    body = goal.json()
    assert body["name"] == "Lo Tide 5K"
    assert body["date"] == "2027-03-13"
    assert body["days_left"] == 76
    assert body["five_k_miles"] == 3.1
    assert "best_minutes" not in body
    assert "best_pace" not in body
    rob_goal = body["people"][0]
    jenny_goal = body["people"][1]
    assert rob_goal["name"] == "Rob"
    assert rob_goal["longest_miles"] == 6.2
    assert rob_goal["reached_five_k"] is True
    assert rob_goal["best_minutes"] == 50
    assert rob_goal["best_pace_label"] == "16:08/mi"
    assert "beat_time" not in rob_goal
    assert "beat_pace" not in rob_goal
    assert [effort["miles"] for effort in rob_goal["efforts"]] == [3.1, 3.1, 6.2, 3.11]
    assert [effort["five_k_minutes"] for effort in rob_goal["efforts"]] == [54, 50, 55, 54.82]
    assert [effort["five_k_pace_label"] for effort in rob_goal["efforts"]] == ["17:25/mi", "16:08/mi", "17:44/mi", "17:40/mi"]
    assert jenny_goal["name"] == "jenny"
    assert jenny_goal["reached_five_k"] is True
    assert jenny_goal["best_minutes"] == 50
    assert jenny_goal["best_pace_label"] == "16:08/mi"
    assert [effort["minutes"] for effort in jenny_goal["efforts"]] == [59, 50, 58]
    assert [(row["five_k_minutes"], row["five_k_pace_label"], row["date"], row["taken_at"]) for row in body["leaders"]] == [
        (50, "16:08/mi", "2027-02-03", "07:15"),
        (54, "17:25/mi", "2027-02-03", None),
        (54.82, "17:40/mi", "2027-01-10", None),
    ]
    assert all("person" not in row and "name" not in row for row in body["leaders"])

    assert body["start"] == "2026-12-25"
    assert body["days"][0]["date"] == "2026-12-25"
    assert body["days"][-1]["date"] == "2027-03-13"
    assert body["days"][-1]["race_day"] is True
    assert all(day["date"] != "2026-12-01" for day in body["days"])
    by_date = {day["date"]: day for day in body["days"]}
    jan10 = by_date["2027-01-10"]["walks"]
    assert [(walk["person"], walk["five_k"], walk["miles"]) for walk in jan10] == [("Rob", True, 3.11)]
    assert jan10[0]["five_k_minutes"] == 54.82
    assert jan10[0]["five_k_pace_label"] == "17:40/mi"
    jan17 = by_date["2027-01-17"]["walks"]
    assert jan17[0]["five_k"] is True
    assert jan17[0]["miles"] == 6.2
    assert jan17[0]["five_k_minutes"] == 55
    assert jan17[0]["five_k_pace_label"] == "17:44/mi"
    feb3 = by_date["2027-02-03"]["walks"]
    assert [(walk["person"], walk["five_k"], walk["minutes"]) for walk in feb3] == [
        ("Rob", True, 54),
        ("Rob", True, 50),
        ("jenny", True, 59),
        ("jenny", True, 50),
        ("jenny", False, 24),
    ]
    assert [walk["five_k_minutes"] for walk in feb3] == [54, 50, 59, 50, None]
    assert [walk["five_k_pace_label"] for walk in feb3] == ["17:25/mi", "16:08/mi", "19:02/mi", "16:08/mi", None]
    assert rob_goal["best_pace_label"] == "16:08/mi"
    assert by_date["2027-02-02"]["walks"] == []

    race_day = client.get("/api/race", params={"today": "2027-03-13"}).json()
    assert race_day["race_day"] is True
    assert race_day["days_left"] == 0
    after = client.get("/api/race", params={"today": "2027-03-14"}).json()
    assert after["finished"] is True

    script = client.get("/static/js/app.js")
    assert "Lo Tide 5K" in script.text
    assert "https://runsignup.com/Race/NC/CarolinaBeach/LoTideRun" in script.text
    assert "https://runsignup.com/Race/LoTideRun/Page/Course" in script.text
    assert "56.37" not in script.text
    assert "18.18" not in script.text
    assert "Beat " not in script.text
    assert "bestRaceMark" in script.text
    assert 'raceGoal("Time", timeValue' in script.text
    assert 'raceGoal("Pace", paceValue' in script.text
    assert "Best 5K time" in script.text
    assert "Best 5K pace" in script.text
    assert "The time and pace cards show the current best" in script.text
    assert "race-board" in script.text
    assert "Top 3" in script.text
    assert "race-bests" not in script.text
    assert "5K split" in script.text
    assert "Training days" in script.text
    assert "The first workout recorded that day is the 5K" not in script.text
    assert "Later ·" not in script.text
    assert "A workout of 3.1 miles or more counts as a 5K" in script.text
    assert "Rob and Jenny" in script.text
    assert "converted to a 5K time and pace" in script.text
    assert "Those workouts show the 5K split" in script.text
    assert 'classList.toggle("race"' in script.text
    assert "#008a32" in client.get("/static/css/app.css").text
    assert "Advent Adventure" in script.text
    assert "formatWorkoutMinutes" in script.text
    assert "Math.round(minutes * 100) / 100" in script.text


def test_5k_keeps_fractional_minutes_and_recorded_pace(client):
    rob = _person(client, "Rob")
    jenny = _person(client, "Jenny")
    _movement(rob["id"], "2026-12-27", miles=3.1, minutes=56.05, pace="18:05/mi", taken_at="11:23")
    _movement(jenny["id"], "2026-12-27", miles=3.1, minutes=56.05, pace="18:05/mi", taken_at="11:23")
    _movement(rob["id"], "2026-12-26", miles=3.23, minutes=64.5, pace="19:57/mi", taken_at="10:32")

    body = client.get("/api/race", params={"today": "2026-12-27"}).json()
    rob_goal = body["people"][0]
    assert rob_goal["best_minutes"] == 56.05
    assert rob_goal["best_pace_label"] == "18:05/mi"
    assert body["people"][1]["best_minutes"] == 56.05
    assert body["people"][1]["best_pace_label"] == "18:05/mi"
    assert body["leaders"][0]["five_k_minutes"] == 56.05
    assert body["leaders"][0]["five_k_pace_label"] == "18:05/mi"
    by_date = {day["date"]: day for day in body["days"]}
    today = by_date["2026-12-27"]["walks"][0]
    assert today["minutes"] == 56.05
    assert today["five_k_minutes"] == 56.05
    assert today["pace"] == "18:05/mi"
    assert today["five_k_pace_label"] == "18:05/mi"
    longer = by_date["2026-12-26"]["walks"][0]
    assert longer["minutes"] == 64.5
    assert longer["five_k_minutes"] == 61.9
    assert longer["five_k_pace_label"] == "19:57/mi"

    loaded = client.get(f"/api/days/{rob['id']}/2026-12-27").json()
    assert loaded["workouts"][0]["minutes"] == 56.05
    exported = client.get("/api/admin/export").json()
    kept = next(row for row in exported["workouts"] if row["minutes"] == 56.05)
    assert kept["pace"] == "18:05/mi"
    restored = client.post("/api/admin/import", json=exported)
    assert restored.status_code == 200, restored.text
    again = client.get(f"/api/days/{rob['id']}/2026-12-27").json()
    assert again["workouts"][0]["minutes"] == 56.05


def test_december_27_whole_minutes_are_restored_to_56_05(client):
    rob = _person(client, "Rob")
    jenny = _person(client, "Jenny")
    other = _person(client, "Alex")
    _movement(rob["id"], "2026-12-27", miles=3.1, minutes=56, pace="18:05/mi", taken_at="11:23")
    _movement(jenny["id"], "2026-12-27", miles=3.1, minutes=56, pace="18:05/mi", taken_at="11:23")
    _movement(other["id"], "2026-12-27", miles=3.1, minutes=56, pace="18:05/mi", taken_at="11:23")
    _movement(rob["id"], "2026-12-26", miles=3.23, minutes=64, pace="19:57/mi", taken_at="10:32")

    from app.database import restore_december_27_minutes

    restore_december_27_minutes()
    restore_december_27_minutes()

    assert client.get(f"/api/days/{rob['id']}/2026-12-27").json()["workouts"][0]["minutes"] == 56.05
    assert client.get(f"/api/days/{jenny['id']}/2026-12-27").json()["workouts"][0]["minutes"] == 56.05
    assert client.get(f"/api/days/{other['id']}/2026-12-27").json()["workouts"][0]["minutes"] == 56
    assert client.get(f"/api/days/{rob['id']}/2026-12-26").json()["workouts"][0]["minutes"] == 64
    body = client.get("/api/race", params={"today": "2026-12-27"}).json()
    assert body["people"][0]["best_minutes"] == 56.05
    assert body["leaders"][0]["five_k_minutes"] == 56.05
    assert body["leaders"][0]["five_k_pace_label"] == "18:05/mi"
