# Daily

A phone-friendly health log for a Raspberry Pi. Each person keeps their own days: six small meals, glasses of water, hours of sleep, movement, weight, blood pressure, and how the day felt. Open it in the phone's browser. There is no app store install.

Built the same way as Dolf: one Python container, SQLite on a Docker volume, and a page served by that same container.

Daily listens on **port 8083**. The other apps already use 8000 (government-tracker), 8081 (math-facts and trip-planner), 8085 (wifi-monitor), 8088 (kinney-aviation), and 8092 (dolf-tracker).

## Quick start (Raspberry Pi or any Docker host)

```bash
git clone https://github.com/nibrocsolutions/health-tracker.git
cd health-tracker
docker compose up -d --build
```

On the phone, open [https://health.nibrocsolutions.com](https://health.nibrocsolutions.com). The container still listens on port 8083; that name is the address the phone uses.

Add it to the home screen (Safari: Share → Add to Home Screen, Chrome: menu → Add to Home screen) and it opens like an app.

### Useful commands

```bash
docker compose logs -f
git pull && docker compose up -d --build
docker compose down
```

`docker compose down` keeps the `health-data` volume. Add `-v` only when you mean to erase the logs.

## What you can do

- Keep a separate log for each person. This phone remembers who you picked
- Log six small meals. Each meal is a protein and a whole-food side, such as egg and cheese with fruit or a vegetable
- Add 30-minute sessions, cardio or weights, more than one on a day if you did both
- Add a picture of a finished workout, such as a watch summary. Daily reads it on the Pi. A time or time range printed on the picture is used first, and pace is kept when the picture shows it. Otherwise the time saved in the picture is used, and a screenshot with no time uses when the file was saved. The picture stays on the phone
- On an iPhone, share that picture to a Shortcut named Daily. iPhone will not list a web page in the share sheet, so the steps under Movement, iPhone share sheet, put Daily there with your other apps. The first action has to be Continue Shortcut in App, or sharing from Photos closes before the picture is sent. Get Contents of URL has to be POST. A 405 in the log means it is still GET. After that, Share, then Daily, and the workout is logged. Delete Format Date, and delete the phone_time field. A picture from the Fitness app, or a screenshot that has not been saved to Photos, is not a date, and Format Date stops the shortcut with Conversion Error before the picture is sent. Daily reads a date or time printed on the picture. The picture is still logged when a date is missing. The share sheet should receive Images and Files. The picture field is a File set to Shortcut Input.
- Write down weight, in pounds, on the days you want to
- Write down blood pressure, and pulse if you took it, on the days you want to
- Leave a feeling and a note for the day overall
- Count glasses of water for the day. Plus adds one, minus takes one away
- Write down hours of sleep for the day. Half hours are fine, such as 7.5
- Open on the calendar. Move between months and tap any day. A dot takes the color of that day's feeling. The day opens under the month, and Log this day edits it
- Look at this week on Progress: meals, minutes, glasses of water, hours of sleep, a weight trend, and recent blood pressure
- Open the Lo Tide 5K page for the race on March 13, 2027 in Carolina Beach. The goal is to finish at least 3.1 miles. The best time and pace come from the 5K workouts. Rob and Jenny share one best section, since they train and race together. That section shows their shared best time and pace, and a top 3 table of the best 5K times and paces with the day and time each one happened. The page uses the Lo Tide Run colors: white, shamrock green, and ocean blue. Under their best time and pace is a calendar from December 25 through race day, with each day's distance and both people's workouts below it. A workout of 3.1 miles or more counts as a 5K. Best time and pace are for 3.1 miles. A workout longer than 3.1 miles is converted to a 5K time and pace, and that 5K split is shown with the workout. Times and paces are kept as recorded, including seconds and decimal minutes. The time and pace cards under the race links show the current best.
- Open Advent Adventure for December 1 through December 24. Mary and Joseph's road from Nazareth to Bethlehem is about 90 miles. The road uses the farther of Rob's miles and Jenny's miles, counted once. A session with no distance is still listed
- Share [https://health.nibrocsolutions.com/journey](https://health.nibrocsolutions.com/journey) on its own. That page shows Rob and Jenny's road and no other part of the log. Someone can start their own journey there and tap a day to write miles and minutes
- Rename or remove a person. Removing someone removes their days

The day is the date on the phone, not a clock on the Pi. Meals, workouts, and readings are stored in SQLite on the Pi, one database for everyone who uses that Pi. `docker compose down` keeps the data. `docker compose down -v` erases it.

Open [https://health.nibrocsolutions.com/admin](https://health.nibrocsolutions.com/admin) to export a full backup or replace the database from a backup file. There is no password on that page.

## Local development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
mkdir -p data
DATA_DIR=./data uvicorn app.main:app --reload --host 0.0.0.0 --port 8083
```

Tests:

```bash
pytest
```

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Health check |
| GET, POST | `/api/people` | People on this Pi |
| PATCH, DELETE | `/api/people/{id}` | Rename or remove a person and their days |
| GET | `/api/days?person_id=&start=&end=` | Calendar marks for a date range |
| GET, PUT | `/api/days/{person_id}/{date}` | One day: feeling, note, weight, blood pressure, glasses of water, hours of sleep |
| PUT | `/api/days/{person_id}/{date}/meals` | All six meals |
| POST | `/api/people/{person_id}/workout-photo` | Read a workout picture and file it on the day it was taken |
| GET | `/api/people/{person_id}/share` | Address token for one person |
| GET | `/api/share-link?person_id=` | Address token for one person, or for every person id you repeat |
| POST | `/share/{token}` | The shortcut sends a workout picture here |
| POST | `/api/days/{person_id}/{date}/workouts` | Add a cardio or weights session |
| DELETE | `/api/workouts/{id}` | Remove a session |
| GET | `/api/progress?person_id=&today=` | This week, including glasses of water and hours of sleep, recent weight, recent blood pressure |
| GET | `/api/race?today=` | Rob and Jenny's progress toward the Lo Tide 5K |
| GET | `/5k` | Lo Tide 5K goal page |
| GET | `/api/advent?today=&year=` | Rob and Jenny's movement from December 1 through December 24, toward 90 miles |
| GET | `/advent` | Advent Adventure page |
| GET | `/journey` | Rob and Jenny's road, by itself, with a way to start another journey |
| POST | `/api/journeys` | Start a journey for someone else. The body is their name |
| GET | `/api/journeys/{token}` | That person's December 1 through December 24 |
| PUT | `/api/journeys/{token}/{date}` | Miles and minutes for one of those days |
| GET | `/api/admin/summary` | Counts for the admin page |
| GET | `/api/admin/export` | Full backup as JSON |
| POST | `/api/admin/import` | Replace the database from that backup |
| DELETE | `/api/admin/people/{id}` | Remove a person and their days |

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATA_DIR` | `./data` locally, `/data` in Docker | SQLite directory |
| `PORT` | `8083` | HTTP port inside the container |
| `PUBLIC_URL` | `https://health.nibrocsolutions.com` | Address pasted into the iPhone shortcut |
| `DATABASE_URL` | `sqlite:///{DATA_DIR}/health.db` | Override the database |

## Notes

- The phone opens [https://health.nibrocsolutions.com](https://health.nibrocsolutions.com). Anyone who can open that address can read and change the logs, and anyone who can open `/admin` can export or replace the whole database. There is no password.
- The iPhone shortcut posts the picture to `https://health.nibrocsolutions.com/share/` plus a token. Check more than one person in the share sheet and that same picture is added to each of them. Paste the new address into Get Contents of URL.
- The image is the multi-arch `python:3.12-slim` image, so it runs on a 64-bit Raspberry Pi and on a normal PC.

## Project layout

```
├── Dockerfile
├── docker-compose.yml
├── app/
│   ├── main.py
│   ├── api/routes.py
│   ├── models.py
│   ├── service.py
│   └── static/
└── tests/
```
