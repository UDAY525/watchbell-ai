"""Resend email delivery over HTTPS REST API (port 443).

CRITICAL (Section 9 Lesson #1): Render Free blocks outbound SMTP (25, 465, 587).
Never use smtplib — always POST to https://api.resend.com/emails over port 443!
"""

from __future__ import annotations

import html
import logging

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


def build_alert_email_html(
    *,
    watch_title: str,
    headline: str,
    summary: str,
    evidence_quote: str,
    source_url: str,
    confidence: float,
    watch_closed: bool,
    keep_url: str,
    dismiss_url: str,
) -> str:
    pct = int(round(confidence * 100))
    closing_line = (
        "This watch is now closed automatically. Want me to keep looking for this event next time too?"
        if watch_closed
        else "This recurring watch remains active with cooldown enabled."
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#0f172a;color:#e2e8f0;padding:24px;">
  <div style="max-width:560px;margin:0 auto;background:#1e293b;border-radius:12px;padding:24px;border:1px solid #334155;">
    <p style="margin:0 0 8px;color:#38bdf8;font-size:12px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;">
      WatchBell Alert · {pct}% Confidence
    </p>
    <h1 style="margin:0 0 12px;font-size:20px;color:#f8fafc;">{html.escape(headline)}</h1>
    <p style="margin:0 0 16px;font-size:14px;line-height:1.5;color:#cbd5e1;">{html.escape(summary)}</p>
    <blockquote style="margin:0 0 16px;padding:12px 16px;background:#0f172a;border-left:3px solid #38bdf8;border-radius:4px;font-size:13px;color:#94a3b8;">
      “{html.escape(evidence_quote)}”
    </blockquote>
    <p style="margin:0 0 20px;font-size:13px;">
      <a href="{html.escape(source_url, quote=True)}" style="color:#38bdf8;text-decoration:none;">View verified source &rarr;</a>
      <span style="color:#64748b;"> · Watch: {html.escape(watch_title)}</span>
    </p>
    <hr style="border:none;border-top:1px solid #334155;margin:20px 0;" />
    <p style="margin:0 0 14px;font-size:13px;color:#cbd5e1;">{closing_line}</p>
    <div>
      <a href="{html.escape(keep_url, quote=True)}" style="display:inline-block;padding:10px 18px;background:#0ea5e9;color:#082f49;font-weight:700;font-size:13px;border-radius:8px;text-decoration:none;margin-right:8px;">
        Keep Watching
      </a>
      <a href="{html.escape(dismiss_url, quote=True)}" style="display:inline-block;padding:10px 18px;background:#334155;color:#f1f5f9;font-weight:600;font-size:13px;border-radius:8px;text-decoration:none;">
        Done / Archive
      </a>
    </div>
  </div>
</body>
</html>"""


async def send_alert_email(
    *,
    to_email: str,
    watch_title: str,
    headline: str,
    summary: str,
    evidence_quote: str,
    source_url: str,
    confidence: float,
    watch_closed: bool,
    keep_url: str,
    dismiss_url: str,
) -> bool:
    settings = get_settings()
    if settings.email_provider == "mock" or not settings.resend_api_key:
        logger.info("[mock-email] to=%s headline=%s source=%s", to_email, headline, source_url)
        return True

    html_body = build_alert_email_html(
        watch_title=watch_title,
        headline=headline,
        summary=summary,
        evidence_quote=evidence_quote,
        source_url=source_url,
        confidence=confidence,
        watch_closed=watch_closed,
        keep_url=keep_url,
        dismiss_url=dismiss_url,
    )
    payload = {
        "from": settings.email_from,
        "to": [to_email],
        "subject": f"WatchBell: {headline[:120]}",
        "html": html_body,
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {settings.resend_api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning("Resend HTTPS API error %s: %s", resp.status_code, resp.text[:200])
            return False
        return True
    except Exception as exc:
        logger.warning("Resend HTTPS API call failed: %s", exc)
        return False


async def send_error_email(*, to_email: str, watch_title: str, error_detail: str) -> bool:
    settings = get_settings()
    if settings.email_provider == "mock" or not settings.resend_api_key:
        logger.info("[mock-error-email] to=%s watch=%s", to_email, watch_title)
        return True
    payload = {
        "from": settings.email_from,
        "to": [to_email],
        "subject": f"WatchBell paused '{watch_title[:80]}' after repeated errors",
        "html": (
            f"<p>WatchBell paused your watch <strong>{html.escape(watch_title)}</strong> "
            f"after 5 consecutive check failures.</p>"
            f"<p>Last error: <code>{html.escape(error_detail[:300])}</code></p>"
            f"<p>You can inspect or resume it anytime in your WatchBell dashboard.</p>"
        ),
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {settings.resend_api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        return resp.status_code < 400
    except Exception as exc:
        logger.warning("Resend error notification failed: %s", exc)
        return False
