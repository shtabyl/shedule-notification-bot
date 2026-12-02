"""SQLite storage: subscribers + per-week snapshots."""
import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from config import DB_PATH

log = logging.getLogger(__name__)


@contextmanager
def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init():
    with _conn() as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS subscribers (
                peer_id       INTEGER PRIMARY KEY,
                subscribed_at TEXT NOT NULL,
                active        INTEGER NOT NULL DEFAULT 1
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS pushed_weeks (
                week_start  TEXT PRIMARY KEY,
                events_json TEXT NOT NULL,
                hash        TEXT NOT NULL,
                pushed_at   TEXT NOT NULL
            )
        """)
    log.info("DB initialised at %s", DB_PATH)


# --- subscribers ---------------------------------------------------------

def subscribe(peer_id: int) -> bool:
    """Return True if newly added."""
    with _conn() as c:
        row = c.execute(
            "SELECT active FROM subscribers WHERE peer_id=?", (peer_id,)
        ).fetchone()
        if row and row["active"]:
            return False
        now = datetime.now(timezone.utc).isoformat()
        c.execute(
            "INSERT INTO subscribers(peer_id, subscribed_at, active) "
            "VALUES(?,?,1) "
            "ON CONFLICT(peer_id) DO UPDATE SET active=1",
            (peer_id, now),
        )
        return True


def unsubscribe(peer_id: int) -> None:
    with _conn() as c:
        c.execute("UPDATE subscribers SET active=0 WHERE peer_id=?", (peer_id,))


def deactivate(peer_id: int) -> None:
    unsubscribe(peer_id)


def active_subscribers() -> list[int]:
    with _conn() as c:
        rows = c.execute(
            "SELECT peer_id FROM subscribers WHERE active=1"
        ).fetchall()
    return [r["peer_id"] for r in rows]


# --- week snapshots ------------------------------------------------------

def get_pushed(week_start_iso: str) -> dict | None:
    with _conn() as c:
        row = c.execute(
            "SELECT events_json, hash FROM pushed_weeks WHERE week_start=?",
            (week_start_iso,),
        ).fetchone()
    if not row:
        return None
    return {"events": json.loads(row["events_json"]), "hash": row["hash"]}


def save_pushed(week_start_iso: str, events: list[dict], hash_: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as c:
        c.execute(
            "INSERT INTO pushed_weeks(week_start, events_json, hash, pushed_at) "
            "VALUES(?,?,?,?) "
            "ON CONFLICT(week_start) DO UPDATE SET "
            "events_json=excluded.events_json, "
            "hash=excluded.hash, "
            "pushed_at=excluded.pushed_at",
            (week_start_iso, json.dumps(events, ensure_ascii=False), hash_, now),
        )