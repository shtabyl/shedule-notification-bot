# schedule-notification-bot

A chatbot that parses the website and notifies about changes in the schedule.

# VK Schedule Bot — Nevskaya Akvarel

## 1. Prepare server

    sudo adduser --system --group --home /opt/schedule-bot botuser
    sudo mkdir -p /opt/schedule-bot
    sudo chown botuser:botuser /opt/schedule-bot

    cd /opt/schedule-bot
    sudo -u botuser python3 -m venv .venv
    sudo -u botuser .venv/bin/pip install -r requirements.txt

## 2. Fill `.env`

Copy `.env` template, insert `VK_TOKEN`.

**Verify `ACTION_URL` and `CALENDAR_INSTANCE`:**

1. Open https://akvarel-dance.ru/raspisanie.html
2. F12 → Network → filter `Fetch/XHR` → reload page
3. Find request with `action=getEvents`
4. Copy **Request URL** → `ACTION_URL`
5. Copy payload field `instance` → `CALENDAR_INSTANCE`

Test manually:

    curl -s -X POST "$ACTION_URL" \
         -d "action=getEvents&instance=$CALENDAR_INSTANCE" | head -c 300

Expect a JSON array.

## 3. Install service

    sudo cp schedule-bot.service /etc/systemd/system/
    sudo systemctl daemon-reload
    sudo systemctl enable --now schedule-bot
    sudo journalctl -u schedule-bot -f

## 4. Logs / memory

    systemctl status schedule-bot
    journalctl -u schedule-bot --since "1 hour ago"

Expected RSS: 80–120 MB.

## 5. Subscriber flow

- User writes **any** message → subscribed + receives current week
- User writes **«стоп»** → unsubscribed
- All other messages: ignored (one-way bot)