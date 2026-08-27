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
    Automatically chunks messages exceeding Telegram's 4096 character limit.
    """
    token, chat_id = _get_credentials()

    if not token or not chat_id:
        logger.warning("Telegram not configured — token or chat_id missing")
        return False

    url = _BASE_URL.format(token=token)
    max_len = 3900  # Safe buffer below Telegram 4096 char limit

    if len(text) <= max_len:
        chunks = [text]
    else:
        # Split text into chunks at line breaks
        chunks = []
        current_chunk = []
        current_len = 0

        for line in text.split("\n"):
            if current_len + len(line) + 1 > max_len:
                if current_chunk:
                    chunks.append("\n".join(current_chunk))
                current_chunk = [line]
                current_len = len(line)
            else:
                current_chunk.append(line)
                current_len += len(line) + 1

        if current_chunk:
            chunks.append("\n".join(current_chunk))

    overall_success = True
    for chunk in chunks:
        payload = {
            "chat_id": chat_id,
            "text": chunk,
            "parse_mode": "HTML",
        }

        try:
            resp = requests.post(url, json=payload, timeout=_TIMEOUT)
            if resp.status_code == 200 and resp.json().get("ok"):
                continue

            # Fallback: if HTML parsing fails (status=400), send as plain text
            if resp.status_code == 400:
                payload_plain = {
                    "chat_id": chat_id,
                    "text": chunk,
                }
                resp_plain = requests.post(url, json=payload_plain, timeout=_TIMEOUT)
                if resp_plain.status_code == 200 and resp_plain.json().get("ok"):
                    continue

            logger.warning("Telegram send failed: status=%d", resp.status_code)
            overall_success = False
        except Exception as exc:
            logger.warning("Telegram send failed: %s", exc)
            overall_success = False

    return overall_success
