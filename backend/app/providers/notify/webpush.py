"""VAPID Web Push delivery via pywebpush."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Mapping

from app.config import get_settings

logger = logging.getLogger(__name__)


async def send_web_push(
    *,
    endpoint: str,
    p256dh_key: str,
    auth_key: str,
    payload: Mapping[str, object],
) -> bool:
    settings = get_settings()
    if not settings.vapid_private_key or not settings.vapid_public_key:
        logger.debug("VAPID keys not configured; skipping web push.")
        return False

    def _send_sync() -> None:
        from pywebpush import webpush

        webpush(
            subscription_info={
                "endpoint": endpoint,
                "keys": {"p256dh": p256dh_key, "auth": auth_key},
            },
            data=json.dumps(payload),
            vapid_private_key=settings.vapid_private_key,
            vapid_claims={"sub": settings.vapid_claims_sub},
        )

    try:
        await asyncio.to_thread(_send_sync)
        return True
    except Exception as exc:
        logger.warning("Web Push delivery failed: %s", exc)
        return False
