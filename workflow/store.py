"""Saves validations in one SQLite file, so work survives a refresh and past validations stay on record."""

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from workflow.records import Validation

DATA = Path(__file__).parent.parent / "data"
DB_FILE = DATA / "validations.db"


def _connect() -> sqlite3.Connection:
    DB_FILE.parent.mkdir(exist_ok=True)
    connection = sqlite3.connect(DB_FILE)
    connection.execute(
        "CREATE TABLE IF NOT EXISTS validations (id TEXT PRIMARY KEY, updated TEXT NOT NULL, data TEXT NOT NULL)"
    )
    return connection


# ponytail: one JSON document per validation. Split into tables (findings, results) when other
# tools need to query them directly, or when several people edit one validation at once.
def save(validation: Validation) -> None:
    with closing(_connect()) as db, db:
        db.execute(
            "INSERT OR REPLACE INTO validations VALUES (?, ?, ?)",
            (validation.id, datetime.now().isoformat(timespec="seconds"), validation.model_dump_json()),
        )


def load(validation_id: str) -> Validation | None:
    with closing(_connect()) as db:
        row = db.execute("SELECT data FROM validations WHERE id = ?", (validation_id,)).fetchone()
    # No context, so quote checks are skipped: every stored reply was checked when it arrived.
    return Validation.model_validate_json(row[0]) if row else None


def all_validations() -> list[tuple[Validation, str]]:
    """Every validation with its last update time, newest first."""
    with closing(_connect()) as db:
        rows = db.execute("SELECT data, updated FROM validations ORDER BY updated DESC").fetchall()
    return [(Validation.model_validate_json(data), updated) for data, updated in rows]


def delete(validation_id: str) -> None:
    with closing(_connect()) as db, db:
        db.execute("DELETE FROM validations WHERE id = ?", (validation_id,))


def new_id() -> str:
    """Model validation IDs run MV-0001, MV-0002 and so on (template field 1.2 is assigned here)."""
    with closing(_connect()) as db:
        count = db.execute("SELECT COUNT(*) FROM validations").fetchone()[0]
        taken = {row[0] for row in db.execute("SELECT id FROM validations")}
    number = count + 1
    while f"MV-{number:04d}" in taken:
        number += 1
    return f"MV-{number:04d}"


def evidence_dir(validation_id: str) -> Path:
    folder = DATA / "evidence" / validation_id
    folder.mkdir(parents=True, exist_ok=True)
    return folder
