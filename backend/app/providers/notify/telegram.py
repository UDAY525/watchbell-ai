"""Telegram Bot HTTPS notification helper (Phase 3)."""

from __future__ import annotations

import logging

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


async def send_telegram_alert(
    *,
    chat_id: str,
    headline: str,
    summary: str,
    evidence_quote: str,
    source_url: str,
    confidence: float,
) -> bool:
    settings = get_settings()
    if not settings.telegram_bot_token or not chat_id:
        return False
    pct = int(round(confidence * 100))
    text = (
        f"🔔 *WatchBell Alert* ({pct}%)\n"
        f"*{headline}*\n\n"
        f"{summary}\n\n"
        f"_{evidence_quote}_\n\n"
        f"Source: {source_url}"
    )
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                url,
                json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
            )
        return resp.status_code < 400
    except Exception as exc:
        logger.warning("Telegram alert failed: %s", exc)
        return False
