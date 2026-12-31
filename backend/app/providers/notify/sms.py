"""SMS OTP & alert delivery provider (Twilio HTTPS API or dev mock)."""

from __future__ import annotations

import logging
import re

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

_PHONE_CLEAN_RE = re.compile(r"[^\d+]")


def normalize_phone_e164(raw: str) -> str:
    """Normalize phone number into E.164 format (+countrycode...)."""
    cleaned = _PHONE_CLEAN_RE.sub("", raw.strip())
    if not cleaned:
        raise ValueError("Phone number is required.")
    if not cleaned.startswith("+"):
        # Default 10-digit numbers to India (+91) for convenience, else prepend +
        cleaned = "+91" + cleaned if len(cleaned) == 10 and cleaned.isdigit() else "+" + cleaned
    digits = cleaned[1:]
    if not digits.isdigit() or not (8 <= len(digits) <= 15):
        raise ValueError("Enter a valid phone number with country code (e.g., +919876543210).")
    return "+" + digits


async def send_sms_message(*, to_phone: str, body: str) -> bool:
    settings = get_settings()
    if not (settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_from_number):
        logger.warning("Twilio credentials not configured; SMS not sent to %s", to_phone)
        return False

    url = (
        f"https://api.twilio.com/2010-04-01/Accounts/"
        f"{settings.twilio_account_sid}/Messages.json"
    )
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                auth=(settings.twilio_account_sid, settings.twilio_auth_token),
                data={
                    "From": settings.twilio_from_number,
                    "To": to_phone,
                    "Body": body,
                },
            )
        if resp.status_code >= 400:
            logger.warning("Twilio SMS error %s: %s", resp.status_code, resp.text[:200])
            return False
        return True
    except Exception as exc:
        logger.warning("Twilio SMS request failed: %s", exc)
        return False


async def send_otp_sms(*, to_phone: str, code: str, expire_minutes: int) -> bool:
    return await send_sms_message(
        to_phone=to_phone,
        body=f"Your WatchBell verification code is {code}. It expires in {expire_minutes} minutes.",
    )


async def send_alert_sms(*, to_phone: str, headline: str, source_url: str) -> bool:
    return await send_sms_message(
        to_phone=to_phone,
        body=f"WatchBell Alert: {headline[:110]} — {source_url}",
    )
