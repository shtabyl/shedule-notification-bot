"""Fetch schedule from akvarel-dance.ru/action.php and normalise events."""
import logging
from datetime import date, datetime, timedelta

import httpx

from config import ACTION_URL, CALENDAR_INSTANCE

log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 ScheduleBot/1.0"
    ),
    "X-Requested-With": "XMLHttpRequest",
    "Referer": "https://akvarel-dance.ru/raspisanie.html",
}


def _post_get_events(start: date, end: date) -> list[dict]:
    payload = {
        "action": "getEvents",
        "instance": CALENDAR_INSTANCE,
        "start": start.isoformat(),
        "end": end.isoformat(),
    }
    with httpx.Client(timeout=20, headers=HEADERS, follow_redirects=True) as client:
        # прогрев: получаем PHPSESSID (и, возможно, регистрируем инстанс)
        try:
            client.get("https://akvarel-dance.ru/raspisanie.html")
            log.debug("Session warmed up, cookies=%s", dict(client.cookies))
        except Exception:
            log.warning("Session warm-up failed, continuing", exc_info=True)

        r = client.post(ACTION_URL, data=payload)
        r.raise_for_status()
        data = r.json()

    if not isinstance(data, list):
        log.error("Unexpected response: %r", data)
        return []
    return data


def fetch_week(week_start: date) -> list[dict]:
    """Return normalised events for Mon–Sun week starting at week_start."""
    week_end_exclusive = week_start + timedelta(days=7)  # FullCalendar: end exclusive
    raw = _post_get_events(week_start, week_end_exclusive)
    events = [e for e in (_normalize(x) for x in raw) if e]
    events.sort(key=lambda e: e["start"])
    log.info("Fetched %d events for week %s", len(events), week_start)
    return events


def _normalize(raw: dict) -> dict | None:
    """Convert FullCalendar event dict to compact form."""
    try:
        start = datetime.strptime(raw["start"], "%Y-%m-%d %H:%M:%S")
        end_raw = raw.get("end")
        end = (
            datetime.strptime(end_raw, "%Y-%m-%d %H:%M:%S")
            if end_raw and end_raw != "Invalid date"
            else None
        )
    except (KeyError, ValueError):
        log.warning("Bad event, skipping: %r", raw.get("id"))
        return None

    title = (raw.get("title") or "").strip()
    if not title:
        return None

    return {
        "id":    int(raw.get("id", 0)),
        "start": start.isoformat(timespec="minutes"),
        "end":   end.isoformat(timespec="minutes") if end else None,
        "title": title,
    }
