import ipaddress
import json
import logging
import math
import os
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


DATABASE = os.getenv("CTA_DB_PATH", "/data/requests.sqlite3")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
ALLOWED_ORIGINS = set(os.getenv("CTA_ALLOWED_ORIGINS", "").split())
AUDIENCES = {"investor": "Инвестор", "owner": "Собственник"}
REQUEST_LIMIT = 12_288
REQUEST_INTERVAL = 60
LOGGER = logging.getLogger("cta")


@contextmanager
def database():
    connection = sqlite3.connect(DATABASE, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize():
    with database() as connection:
        connection.executescript("""
            PRAGMA journal_mode = WAL;
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY,
                created_at INTEGER NOT NULL,
                audience TEXT NOT NULL,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                client_email TEXT NOT NULL,
                message TEXT NOT NULL,
                consent INTEGER NOT NULL CHECK (consent = 1),
                attempts INTEGER NOT NULL DEFAULT 0,
                last_attempt_at INTEGER,
                next_attempt_at INTEGER NOT NULL DEFAULT 0,
                sent_at INTEGER,
                telegram_message_id INTEGER,
                last_error TEXT
            );
            CREATE INDEX IF NOT EXISTS requests_pending
                ON requests (next_attempt_at, id) WHERE sent_at IS NULL;
            CREATE TABLE IF NOT EXISTS rate_limits (
                ip TEXT PRIMARY KEY,
                expires_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS rate_limits_expiration ON rate_limits (expires_at);
        """)


def validate(payload):
    if not isinstance(payload, dict) or payload.get("consent") is not True:
        raise ValueError("Подтвердите согласие на обработку данных.")
    audience = payload.get("audience")
    if not isinstance(audience, str) or audience not in AUDIENCES:
        raise ValueError("Укажите тип заявки.")

    fields = {}
    for field, max_length in (("name", 150), ("phone", 40), ("client_email", 254), ("message", 1200)):
        value = payload.get(field, "")
        if not isinstance(value, str) or len(value) > max_length:
            raise ValueError("Проверьте длину полей формы.")
        if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", value):
            raise ValueError("Проверьте символы в полях формы.")
        fields[field] = value.strip()
    phone = fields["phone"]
    if not re.fullmatch(r"[+0-9() .-]+", phone) or not 7 <= sum(c.isdigit() for c in phone) <= 15:
        raise ValueError("Укажите корректный телефон.")
    if fields["client_email"] and not re.fullmatch(r"[^\s@]+@[^\s@]+", fields["client_email"]):
        raise ValueError("Укажите корректную электронную почту.")
    return audience, fields["name"], phone, fields["client_email"], fields["message"]


def save_request(ip, fields):
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        now = time.time()
        connection.execute("DELETE FROM rate_limits WHERE expires_at <= ?", (now,))
        previous = connection.execute(
            "SELECT expires_at FROM rate_limits WHERE ip = ?", (ip,)
        ).fetchone()
        if previous:
            return None, math.ceil(previous["expires_at"] - now)
        connection.execute("INSERT INTO rate_limits VALUES (?, ?)", (ip, now + REQUEST_INTERVAL))
        request = connection.execute(
            """INSERT INTO requests (created_at, audience, name, phone, client_email, message, consent)
               VALUES (?, ?, ?, ?, ?, ?, 1)""",
            (int(now), *fields),
        )
        return request.lastrowid, None


def notify_telegram(row):
    name = escape(row["name"] or "Имя не указано", quote=False)
    phone = escape(row["phone"], quote=False)
    email = escape(row["client_email"] or "Почта не указана", quote=False)
    summary = escape(row["message"] or "Комментарий не указан", quote=False)
    text = (
        f"<b>Новая заявка · {AUDIENCES[row['audience']]}</b>\n\n"
        f"<b>{name}</b>\n"
        f"{phone} · {email}\n\n"
        f"<i>{summary}</i>"
    )
    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
    }
    request = Request(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=10) as response:
        result = json.load(response)
    if not result.get("ok"):
        raise ValueError("telegram_response")
    return result["result"]["message_id"]


def deliver_pending():
    now = int(time.time())
    with database() as connection:
        row = connection.execute(
            """SELECT * FROM requests WHERE sent_at IS NULL AND next_attempt_at <= ?
               ORDER BY next_attempt_at, id LIMIT 1""",
            (now,),
        ).fetchone()
        if row is None:
            return False
        attempts = row["attempts"] + 1
        retry_in = min(3600, 15 * 2 ** min(attempts - 1, 8))
        connection.execute(
            "UPDATE requests SET attempts = ?, last_attempt_at = ?, next_attempt_at = ? WHERE id = ?",
            (attempts, now, now + retry_in, row["id"]),
        )

    try:
        message_id = notify_telegram(row)
    except (HTTPError, URLError, OSError, ValueError, KeyError, TypeError) as error:
        label = f"HTTP {error.code}" if isinstance(error, HTTPError) else type(error).__name__
        if isinstance(error, HTTPError) and error.code == 429:
            try:
                retry_in = max(retry_in, int(json.load(error)["parameters"]["retry_after"]))
            except (ValueError, KeyError, TypeError, OSError):
                pass
        with database() as connection:
            connection.execute(
                "UPDATE requests SET last_error = ?, next_attempt_at = ? WHERE id = ?",
                (label, int(time.time()) + retry_in, row["id"]),
            )
        LOGGER.warning("Telegram delivery failed for request %s (%s)", row["id"], label)
    else:
        with database() as connection:
            connection.execute(
                """UPDATE requests SET sent_at = ?, telegram_message_id = ?, last_error = NULL
                   WHERE id = ?""",
                (int(time.time()), message_id, row["id"]),
            )
        LOGGER.info("Telegram delivery recorded for request %s", row["id"])
    return True


def delivery_worker():
    while True:
        try:
            if deliver_pending():
                continue
        except sqlite3.Error:
            LOGGER.error("Database unavailable during delivery")
        time.sleep(2)


class API(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def log_message(self, _format, *_args):
        pass

    def origin_allowed(self):
        origin = self.headers.get("Origin")
        if origin is None or origin in ALLOWED_ORIGINS:
            return True
        host = self.headers.get("X-Forwarded-Host")
        return host is not None and origin == f"https://{host}"

    def reply(self, status, payload=None, retry_after=None):
        body = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else b""
        self.send_response(status)
        self.send_header("Vary", "Origin")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if self.headers.get("Origin") and self.origin_allowed():
            self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Expose-Headers", "Retry-After")
        if retry_after is not None:
            self.send_header("Retry-After", str(retry_after))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def check_form_route(self):
        if urlsplit(self.path).path != "/api/cta":
            self.reply(404)
            return False
        if not self.origin_allowed():
            self.reply(403)
            return False
        return True

    def do_GET(self):
        if self.path == "/healthz":
            self.reply(200, {"ok": True, "telegram_configured": bool(BOT_TOKEN and CHAT_ID)})
        else:
            self.reply(404)

    def do_OPTIONS(self):
        if self.check_form_route():
            self.reply(204)

    def do_POST(self):
        if not self.check_form_route():
            return
        if not BOT_TOKEN or not CHAT_ID:
            self.reply(503, {"error": "Отправка заявок временно недоступна."})
            return
        if self.headers.get_content_type() != "application/json":
            self.reply(415)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.reply(400)
            return
        if length > REQUEST_LIMIT:
            self.reply(413)
            return
        if length < 1:
            self.reply(400)
            return
        try:
            payload = json.loads(self.rfile.read(length))
            ip = str(ipaddress.ip_address(self.headers.get("X-Real-IP", self.client_address[0])))
        except (ValueError, TimeoutError):
            self.reply(400)
            return
        try:
            fields = validate(payload)
        except ValueError as error:
            self.reply(400, {"error": str(error)})
            return
        try:
            request_id, retry_after = save_request(ip, fields)
        except sqlite3.Error:
            LOGGER.error("Database unavailable during submission")
            self.reply(503, {"error": "Не удалось принять заявку. Попробуйте позже."})
            return
        if retry_after is not None:
            self.reply(429, {"error": "Подождите минуту перед повторной отправкой."}, retry_after)
            return
        LOGGER.info("Accepted request %s", request_id)
        self.reply(202, {"ok": True})


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    initialize()
    if BOT_TOKEN and CHAT_ID:
        threading.Thread(target=delivery_worker, daemon=True).start()
    else:
        LOGGER.info("Telegram credentials pending")
    ThreadingHTTPServer(("0.0.0.0", 8000), API).serve_forever()


if __name__ == "__main__":
    main()
