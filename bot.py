"""VK bot: weekly schedule broadcast for Nevskaya Akvarel."""
import asyncio
import hashlib
import json
import logging
import random
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from vkbottle.bot import Bot, Message
from vkbottle.exception_factory import VKAPIError

import config
import formatter
import parser
import storage

logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("bot")

TZ = ZoneInfo(config.TIMEZONE)
SEND_DELAY = 0.1  # 10 msg/sec — well under VK's 20 msg/sec limit


# ------------------------------------------------------------------ helpers

def _current_monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _next_monday(d: date) -> date:
    return _current_monday(d) + timedelta(days=7)


def _hash(events: list[dict]) -> str:
    payload = json.dumps(events, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


async def _send_text(bot: Bot, peer_id: int, text: str) -> None:
    try:
        await bot.api.messages.send(
            peer_id=peer_id,
            message=text,
            random_id=random.getrandbits(31),
        )
    except VKAPIError[901]:
        log.info("peer_id=%s blocked the bot (901) — deactivating", peer_id)
        storage.deactivate(peer_id)
    except VKAPIError[902]:
        log.info("peer_id=%s denied messages (902) — deactivating", peer_id)
        storage.deactivate(peer_id)
    except Exception as e:
        log.exception("send to peer_id=%s failed: %s", peer_id, e)


# --------------------------------------------------------------- core job

async def daily_job(bot: Bot) -> None:
    now = datetime.now(TZ)
    is_sunday = now.weekday() == 6

    if is_sunday:
        week_start = _next_monday(now.date())
        always_push = True
    else:
        week_start = _current_monday(now.date())
        always_push = False

    log.info("Daily run: target week %s (always_push=%s)", week_start, always_push)

    events = parser.fetch_week(week_start)
    new_hash = _hash(events)
    prev = storage.get_pushed(week_start.isoformat())

    if prev is None:
        changed_ids: set[int] = set()
        header = None  # first baseline — no ⚠️
    else:
        if not always_push and prev["hash"] == new_hash:
            log.info("No changes for week %s — silent", week_start)
            return
        changed_ids = formatter.diff_ids(prev["events"], events)
        header = "⚠️ В расписании есть изменения!" if changed_ids else None

    text = formatter.format_week(week_start, events, changed_ids, header)

    subscribers = storage.active_subscribers()

    if config.DRY_RUN:
        log.info("DRY_RUN=1 — message NOT sent. Preview:\n%s", text)
        return

    log.info("Broadcasting week %s to %d subscribers", week_start, len(subscribers))

    subscribers = storage.active_subscribers()
    log.info("Broadcasting week %s to %d subscribers", week_start, len(subscribers))
    for pid in subscribers:
        await _send_text(bot, pid, text)
        await asyncio.sleep(SEND_DELAY)

    storage.save_pushed(week_start.isoformat(), events, new_hash)
    log.info("Push saved for week %s", week_start)


# ---------------------------------------------------------------- message

def _register_handlers(bot: Bot) -> None:
    @bot.on.message()
    async def on_message(message: Message):
        if not message.text:
            return
        peer_id = message.peer_id
        text = message.text.strip().lower()

        if text in {"стоп", "stop", "отписаться", "отписка"}:
            storage.unsubscribe(peer_id)
            await message.answer(
                "Вы отписались от рассылки расписания.\n"
                "Чтобы подписаться снова — напишите любое сообщение."
            )
            return

        is_new = storage.subscribe(peer_id)
        if not is_new:
            return  # already subscribed — stay silent (one-way bot)

        # first-time welcome with current week's schedule
        today = datetime.now(TZ).date()
        week_start = _current_monday(today)
        events = parser.fetch_week(week_start)
        text_msg = formatter.format_week(
            week_start, events,
            header="✅ Вы подписаны на ежедневную рассылку расписания.",
        )
        await message.answer(text_msg)


# -------------------------------------------------------------------- main

# УДАЛИТЬ функцию _resolve_group_id полностью (и импорт httpx, если он больше не нужен)

async def main() -> None:
    storage.init()

    bot = Bot(token=config.VK_TOKEN, group_id=config.VK_GROUP_ID)
    log.info("VK group_id = %s", config.VK_GROUP_ID)

    _register_handlers(bot)

    scheduler = AsyncIOScheduler(timezone=TZ)
    scheduler.add_job(daily_job, "cron", hour=20, minute=0, args=(bot,))
    scheduler.start()
    log.info("Scheduler started — daily check at 20:00 MSK")

    try:
        await bot.run_polling()
    finally:
        scheduler.shutdown(wait=False)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        log.info("Shutdown")