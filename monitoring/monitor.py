import argparse
import logging
import os
import sqlite3
import time
from pathlib import Path

from checks import (
    Reading, TelegramError, containers, describe_error, send_message, site, ssl_check, telegram_check,
)


PROBES = {"site": site, "ssl": ssl_check, "telegram": telegram_check, "containers": containers}
TEST_READINGS = {
    "site": Reading("site", "Доступность сайта", "critical", "uk-fidenta.ru · три проверки подряд без ответа."),
    "ssl": Reading("ssl", "SSL сайта", "expires_7", "uk-fidenta.ru · до окончания сертификата осталось 7 дней."),
    "telegram": Reading("telegram", "Доступ VPS к Telegram", "critical", "Bot API · тайм-аут соединения."),
    "containers": Reading("container:site", "Контейнер сайта", "critical", "Healthcheck не проходит 2 минуты."),
}
STATE_DIR = Path(os.getenv("MONITOR_STATE_DIR", "/data"))
INTERVAL = 60
LOGGER = logging.getLogger("monitor")


def alert_text(reading, *, test=False):
    icon = {"ok": "🟢", "expires_21": "🟡", "expires_7": "🟠"}.get(reading.level, "🔴")
    prefix = "ТЕСТ · " if test else ""
    suffix = " — восстановлено" if reading.level == "ok" else ""
    return f"{icon} {prefix}Fidenta Monitor\n{reading.title}{suffix}\n\n{reading.detail}"


def initialize(connection):
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS states (
            key TEXT PRIMARY KEY,
            level TEXT NOT NULL,
            candidate TEXT NOT NULL,
            samples INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY,
            text TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            sent_at INTEGER
        );
    """)


def remember(connection, readings):
    with connection:
        for reading in readings:
            previous = connection.execute(
                "SELECT level, candidate, samples FROM states WHERE key = ?", (reading.key,)
            ).fetchone()
            level, candidate, samples = previous or ("ok", "ok", 0)
            samples = samples + 1 if candidate == reading.level else 1
            if level != reading.level and samples >= reading.confirm:
                level = reading.level
                connection.execute(
                    "INSERT INTO notifications (text, created_at) VALUES (?, ?)",
                    (alert_text(reading), int(time.time())),
                )
                LOGGER.info("State changed: %s %s", reading.key, level)
            connection.execute(
                "INSERT OR REPLACE INTO states VALUES (?, ?, ?, ?)",
                (reading.key, level, reading.level, min(samples, reading.confirm)),
            )


def deliver(connection, send=send_message):
    pending = connection.execute(
        "SELECT id, text FROM notifications WHERE sent_at IS NULL ORDER BY id LIMIT 5"
    ).fetchall()
    for notification_id, text in pending:
        try:
            send(text)
        except (OSError, ValueError, TelegramError) as error:
            LOGGER.warning("Notification pending: %s", describe_error(error))
            return
        with connection:
            connection.execute(
                "UPDATE notifications SET sent_at = ? WHERE id = ?",
                (int(time.time()), notification_id),
            )


def run(probe):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    heartbeat = STATE_DIR / f"{probe}.heartbeat"
    connection = sqlite3.connect(STATE_DIR / f"{probe}.sqlite3", timeout=5)
    try:
        initialize(connection)
        while True:
            started = time.monotonic()
            remember(connection, PROBES[probe]())
            deliver(connection)
            heartbeat.touch()
            time.sleep(max(0, INTERVAL - (time.monotonic() - started)))
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("probe", nargs="?", choices=PROBES, default=os.getenv("MONITOR_PROBE"))
    parser.add_argument("--test", action="store_true", help="send one sample alert to the configured chat")
    args = parser.parse_args()
    if args.probe not in PROBES:
        parser.error("select a probe or set MONITOR_PROBE")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if args.test:
        try:
            result = send_message(alert_text(TEST_READINGS[args.probe], test=True))
        except (OSError, ValueError, TelegramError) as error:
            parser.exit(1, f"Telegram: {describe_error(error)}\n")
        print(f"{args.probe}: Telegram message {result['message_id']}")
    else:
        run(args.probe)


if __name__ == "__main__":
    main()
