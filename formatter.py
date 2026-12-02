"""Build Russian-language VK messages."""
from collections import defaultdict
from datetime import date, datetime, timedelta

MONTHS_GEN = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]
DAY_NAMES = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


def _fmt_date_range(start: date, end: date) -> str:
    if start.month == end.month:
        return f"{start.day}–{end.day} {MONTHS_GEN[start.month - 1]}"
    return (
        f"{start.day} {MONTHS_GEN[start.month - 1]} – "
        f"{end.day} {MONTHS_GEN[end.month - 1]}"
    )


def _fmt_day(d: date) -> str:
    return f"{d.day} {MONTHS_GEN[d.month - 1]}"


def diff_ids(old_events: list[dict], new_events: list[dict]) -> set[int]:
    """IDs that were added or modified (deleted events are not marked)."""
    old_map = {e["id"]: e for e in old_events}
    new_map = {e["id"]: e for e in new_events}
    changed: set[int] = set()
    for eid, e in new_map.items():
        o = old_map.get(eid)
        if o is None or (
            o["start"] != e["start"]
            or o["end"] != e["end"]
            or o["title"] != e["title"]
        ):
            changed.add(eid)
    return changed


def format_week(
    week_start: date,
    events: list[dict],
    changed_ids: set[int] | None = None,
    header: str | None = None,
) -> str:
    changed_ids = changed_ids or set()
    week_end = week_start + timedelta(days=6)

    by_day: dict[date, list[dict]] = defaultdict(list)
    for e in events:
        d = datetime.fromisoformat(e["start"]).date()
        if week_start <= d <= week_end:
            by_day[d].append(e)

    lines: list[str] = []
    if header:
        lines.append(header)
        lines.append("")

    lines.append(f"📅 Расписание на неделю {_fmt_date_range(week_start, week_end)}")

    any_events = False
    for i in range(7):
        d = week_start + timedelta(days=i)
        day_events = sorted(by_day.get(d, []), key=lambda e: e["start"])
        if not day_events:
            continue
        any_events = True
        lines.append("")
        lines.append(f"{DAY_NAMES[i]}, {_fmt_day(d)}")
        for e in day_events:
            t_start = e["start"][11:16]
            t_end = e["end"][11:16] if e["end"] else ""
            time_str = f"{t_start}–{t_end}" if t_end else t_start
            mark = " ⚠️" if e["id"] in changed_ids else ""
            lines.append(f"🕐 {time_str} — {e['title']}{mark}")

    if not any_events:
        lines.append("")
        lines.append("На этой неделе занятий нет.")

    lines.append("")
    lines.append("—")
    lines.append("Ансамбль «Невская Акварель»")
    return "\n".join(lines)