import json
import math
import os
import socket
import ssl
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import ProxyHandler, Request, build_opener, urlopen


SITE_URL = os.getenv("MONITOR_SITE_URL", "https://uk-fidenta.ru/")
DOCKER_SNAPSHOT = Path(os.getenv("MONITOR_DOCKER_SNAPSHOT", "/docker-state/containers.json"))
TIMEOUT = 6
SITE_OPENER = build_opener(ProxyHandler({}))


@dataclass(frozen=True)
class Reading:
    key: str
    title: str
    level: str
    detail: str
    confirm: int = 1


class TelegramError(Exception):
    pass


def describe_error(error):
    if isinstance(error, HTTPError):
        return f"HTTP {error.code}"
    if isinstance(error, URLError):
        return describe_error(error.reason)
    if isinstance(error, ssl.SSLCertVerificationError):
        return "сертификат не прошёл проверку"
    if isinstance(error, TimeoutError):
        return "тайм-аут соединения"
    if isinstance(error, socket.gaierror):
        return "ошибка DNS"
    if isinstance(error, TelegramError):
        return str(error)
    if isinstance(error, OSError):
        return f"сетевая ошибка ({error.errno})" if error.errno else "сетевая ошибка"
    return "некорректный ответ"


def telegram(method, *, query=None, payload=None):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise TelegramError("токен не настроен")
    endpoint = f"https://api.telegram.org/bot{token}/{method}"
    if query:
        endpoint += "?" + urlencode(query)
    if payload is None:
        request = Request(endpoint)
    else:
        request = Request(
            endpoint,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
    with urlopen(request, timeout=TIMEOUT) as response:
        body = json.load(response)
    if not isinstance(body, dict) or body.get("ok") is not True:
        raise TelegramError("Telegram отклонил запрос")
    return body.get("result")


def send_message(text):
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not chat_id:
        raise TelegramError("чат не настроен")
    return telegram("sendMessage", payload={
        "chat_id": chat_id,
        "text": text,
        "link_preview_options": {"is_disabled": True},
    })


def site():
    title = "Доступность сайта"
    try:
        request = Request(SITE_URL, headers={"User-Agent": "Fidenta Monitor"})
        with SITE_OPENER.open(request, timeout=TIMEOUT) as response:
            if response.status != 200 or urlsplit(response.url).scheme != "https":
                return [Reading("site", title, "critical", "Сайт не вернул HTTP 200 по HTTPS.", 3)]
            response.read(1)
    except (OSError, ValueError) as error:
        return [Reading("site", title, "critical", f"{SITE_URL} · {describe_error(error)}.", 3)]
    return [Reading("site", title, "ok", f"{SITE_URL} · HTTP 200.")]


def certificate():
    host = urlsplit(SITE_URL).hostname
    title = "SSL сайта"
    try:
        with socket.create_connection((host, 443), timeout=TIMEOUT) as connection:
            with ssl.create_default_context().wrap_socket(connection, server_hostname=host) as tls:
                date = tls.getpeercert()["notAfter"]
                days = math.ceil((ssl.cert_time_to_seconds(date) - time.time()) / 86400)
    except ssl.SSLCertVerificationError as error:
        return [Reading("ssl", title, "critical", f"{host} · {describe_error(error)}.", 2)]
    except (OSError, KeyError, ValueError) as error:
        return [Reading("ssl", title, "critical", f"{host} · {describe_error(error)}.", 3)]

    level = "ok"
    for threshold in (2, 7, 21):
        if days <= threshold:
            level = f"expires_{threshold}"
            break
    return [Reading("ssl", title, level, f"{host} · срок действия истекает через {days} дн. ({date}).")]


def read_snapshot():
    snapshot = json.loads(DOCKER_SNAPSHOT.read_text())
    if time.time() - snapshot["timestamp"] > 120:
        raise ValueError("stale")
    return snapshot


def ssl_check():
    readings = certificate()
    try:
        result = read_snapshot().get("certbot_result")
    except (OSError, ValueError, TypeError, KeyError):
        return readings
    title = "Продление SSL через Certbot"
    if result == "success":
        readings.append(Reading("certbot", title, "ok", "Последний запуск Certbot завершился успешно."))
    elif result:
        readings.append(Reading("certbot", title, "critical", f"Ошибка последнего запуска: {result}."))
    return readings


def telegram_check():
    title = "Доступ VPS к Telegram"
    try:
        telegram("getMe")
        chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        if not chat_id:
            raise TelegramError("чат не настроен")
        telegram("getChat", query={"chat_id": chat_id})
    except HTTPError as error:
        meanings = {400: "чат недоступен", 401: "токен отклонён", 403: "боту запрещён доступ"}
        detail = meanings.get(error.code, describe_error(error))
        return [Reading("telegram", title, "critical", f"Bot API · {detail}.", 3)]
    except (OSError, ValueError, TelegramError) as error:
        return [Reading("telegram", title, "critical", f"Bot API · {describe_error(error)}.", 3)]
    return [Reading("telegram", title, "ok", "Bot API и чат доступны.")]


def containers():
    title = "Мониторинг контейнеров"
    try:
        records = read_snapshot()["containers"]
    except (OSError, ValueError, TypeError, KeyError):
        return [Reading("docker-snapshot", title, "critical", "VPS не обновляет данные Docker.", 3)]

    readings = [Reading("docker-snapshot", title, "ok", "Данные Docker обновляются.")]
    for name, state in sorted(records.items()):
        key = f"container:{name}"
        title = f"Контейнер {name}"
        if state["status"] != "running" or state["health"] not in ("healthy", "none"):
            detail = f"Состояние {state['status']}, healthcheck {state['health']}."
            readings.append(Reading(key, title, "critical", detail, 3))
        elif state["recent_restarts"] >= 3:
            detail = f"Перезапуски за последние 5 минут: {state['recent_restarts']}."
            readings.append(Reading(key, title, "critical", detail))
        else:
            readings.append(Reading(key, title, "ok", "Контейнер запущен, проверка состояния пройдена."))
    return readings
