"""
Telegram Bot — send messages via Telegram Bot API.

Never raises — returns False on any failure.
"""

import logging
import os

import requests

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.telegram.org/bot{token}/sendMessage"
_TIMEOUT = 5


def _get_credentials() -> tuple[str, str]:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        load_dotenv(override=True)
        token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
    return token, chat_id


def is_configured() -> bool:
    """Return True if both token and chat_id are set and non-empty."""
    token, chat_id = _get_credentials()
    return bool(token) and bool(chat_id)


def send_message(text: str) -> bool:
    """
    Send a message to the configured Telegram chat.

    Returns True on success, False on any failure. Never raises.
    Falls back to plain text if HTML parsing fails (HTTP 400).
    """
    token, chat_id = _get_credentials()

    if not token or not chat_id:
        logger.warning("Telegram not configured — token or chat_id missing")
        return False

    url = _BASE_URL.format(token=token)
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }

    try:
        resp = requests.post(url, json=payload, timeout=_TIMEOUT)
        if resp.status_code == 200 and resp.json().get("ok"):
            return True

        # Fallback: if HTML parsing fails (status=400), send as plain text
        if resp.status_code == 400:
            payload_plain = {
                "chat_id": chat_id,
                "text": text,
            }
            resp_plain = requests.post(url, json=payload_plain, timeout=_TIMEOUT)
            if resp_plain.status_code == 200 and resp_plain.json().get("ok"):
                return True

        logger.warning("Telegram send failed: status=%d", resp.status_code)
        return False
    except Exception as exc:
        logger.warning("Telegram send failed: %s", exc)
        return False
