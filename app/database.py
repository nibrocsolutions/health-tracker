from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

settings.data_dir.mkdir(parents=True, exist_ok=True)

connect_args = {"check_same_thread": False} if settings.resolved_database_url.startswith("sqlite") else {}
engine = create_engine(settings.resolved_database_url, connect_args=connect_args)


@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record) -> None:
    if settings.resolved_database_url.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def ensure_columns() -> None:
    """Add columns introduced after the first release.

    create_all builds a new database. A Pi that already has a database
    needs the new column added in place.
    """
    if not settings.resolved_database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        tables = {
            row[0]
            for row in conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        if "people" in tables:
            person_columns = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(people)")}
            if "share_token" not in person_columns:
                conn.exec_driver_sql("ALTER TABLE people ADD COLUMN share_token VARCHAR(43)")
            conn.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_people_share_token ON people(share_token)"
            )
        if "days" not in tables:
            return
        columns = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(days)")}
        if "water_glasses" not in columns:
            conn.exec_driver_sql("ALTER TABLE days ADD COLUMN water_glasses INTEGER")
        if "sleep_hours" not in columns:
            conn.exec_driver_sql("ALTER TABLE days ADD COLUMN sleep_hours REAL")
        if "workouts" not in tables:
            return
        workout_info = list(conn.exec_driver_sql("PRAGMA table_info(workouts)"))
        workout_columns = {row[1]: row for row in workout_info}
        minutes_required = workout_columns.get("minutes", (0, "", "", 1))[3]
        if "activity" in workout_columns and not minutes_required:
            if "pace" not in workout_columns:
                conn.exec_driver_sql("ALTER TABLE workouts ADD COLUMN pace VARCHAR(16)")
            return
        if minutes_required:
            conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
            conn.exec_driver_sql("DROP TABLE IF EXISTS workouts__new")
            conn.exec_driver_sql(
                """
                CREATE TABLE workouts__new (
                    id INTEGER NOT NULL PRIMARY KEY,
                    day_id INTEGER NOT NULL,
                    kind VARCHAR(20) NOT NULL,
                    minutes INTEGER,
                    notes VARCHAR(200) NOT NULL,
                    created_at DATETIME NOT NULL,
                    activity VARCHAR(80),
                    calories INTEGER,
                    distance_mi FLOAT,
                    pace VARCHAR(16),
                    taken_at VARCHAR(5),
                    FOREIGN KEY(day_id) REFERENCES days (id) ON DELETE CASCADE
                )
                """
            )
            conn.exec_driver_sql(
                """
                INSERT INTO workouts__new (id, day_id, kind, minutes, notes, created_at)
                SELECT id, day_id, kind, minutes, notes, created_at FROM workouts
                """
            )
            conn.exec_driver_sql("DROP TABLE workouts")
            conn.exec_driver_sql("ALTER TABLE workouts__new RENAME TO workouts")
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            return
        additions = (
            ("activity", "VARCHAR(80)"),
            ("calories", "INTEGER"),
            ("distance_mi", "FLOAT"),
            ("pace", "VARCHAR(16)"),
            ("taken_at", "VARCHAR(5)"),
        )
        for name, column_type in additions:
            if name not in workout_columns:
                conn.exec_driver_sql(f"ALTER TABLE workouts ADD COLUMN {name} {column_type}")


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
