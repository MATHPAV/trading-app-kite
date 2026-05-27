"""
Alerts package — Telegram alerts for trading events.
"""

from alerts.telegram_bot import send_message, is_configured
from alerts.event_alerts import (
    check_entry_alert,
    check_sl_hit,
    check_target_hit,
    format_entry_alert,
    format_sl_alert,
    format_target_alert,
    reset_cooldown,
    EntryAlert,
)
from alerts.scheduled_alerts import (
    format_morning_brief,
    format_evening_summary,
    send_morning_brief,
    send_evening_summary,
)
