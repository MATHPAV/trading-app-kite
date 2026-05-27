"""
Telegram Bot — send messages via Telegram Bot API.

Never raises — returns False on any failure.
"""

import logging
import os

import requests

logger = logging.getLogger(__name__)

TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")
_BASE_URL = "https://api.telegram.org/bot{token}/sendMessage"
_TIMEOUT = 5


def is_configured() -> bool:
    """Return True if both token and chat_id are set and non-empty."""
    token = TELEGRAM_BOT_TOKEN or os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = TELEGRAM_CHAT_ID or os.getenv("TELEGRAM_CHAT_ID", "")
    return bool(token) and bool(chat_id)


def send_message(text: str) -> bool:
    """
    Send a message to the configured Telegram chat.

    Returns True on success, False on any failure. Never raises.
    """
    token = TELEGRAM_BOT_TOKEN or os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = TELEGRAM_CHAT_ID or os.getenv("TELEGRAM_CHAT_ID", "")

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
        if resp.status_code == 200:
            data = resp.json()
            if data.get("ok"):
                return True
        logger.warning("Telegram send failed: status=%d", resp.status_code)
        return False
    except Exception as exc:
        logger.warning("Telegram send failed: %s", exc)
        return False
