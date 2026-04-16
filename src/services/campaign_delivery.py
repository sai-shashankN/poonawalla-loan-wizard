from __future__ import annotations

import base64
from html import escape
from typing import Any

import httpx

from src.config.settings import get_settings
from src.models.database import utc_now_iso


async def send_campaign_email(
    customer_name: str,
    customer_email: str,
    onboarding_url: str,
    campaign_name: str,
) -> dict:
    html = _render_email_html(
        customer_name=customer_name,
        onboarding_url=onboarding_url,
        campaign_name=campaign_name,
    )
    return await send_resend_email(
        to=[customer_email],
        subject="Your Poonawalla Fincorp Loan Application Link",
        html=html,
    )


async def send_resend_email(
    *,
    to: list[str],
    subject: str,
    html: str,
    attachments: list[dict[str, Any]] | None = None,
) -> dict:
    settings = get_settings()
    if not settings.RESEND_API_KEY:
        return {"status": "skipped", "reason": "RESEND_API_KEY not configured"}

    payload: dict[str, Any] = {
        "from": settings.RESEND_FROM_EMAIL,
        "to": to,
        "subject": subject,
        "html": html,
    }
    if attachments:
        payload["attachments"] = [
            {
                "filename": attachment["filename"],
                "content": base64.b64encode(attachment["content"]).decode("ascii"),
                "content_type": attachment.get("content_type", "application/octet-stream"),
            }
            for attachment in attachments
        ]

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                "https://api.resend.com/emails",
                json=payload,
                headers={
                    "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                    "Content-Type": "application/json",
                },
            )
        response.raise_for_status()
        body = response.json()
        return {
            "status": "delivered",
            "message_id": body.get("id") or body.get("message_id"),
            "delivered_at": utc_now_iso(),
        }
    except httpx.HTTPError as exc:
        details = ""
        response = getattr(exc, "response", None)
        if response is not None:
            try:
                details = response.text
            except Exception:
                details = ""
        return {
            "status": "failed",
            "error": details or str(exc),
        }


def _render_email_html(customer_name: str, onboarding_url: str, campaign_name: str) -> str:
    safe_name = escape(customer_name or "Customer")
    safe_url = escape(onboarding_url, quote=True)
    safe_campaign = escape(campaign_name)
    return f"""
    <html>
      <body style="margin:0;background:#eef4ff;font-family:Segoe UI,Trebuchet MS,sans-serif;color:#10213c;">
        <div style="max-width:620px;margin:32px auto;padding:0 16px;">
          <div style="background:#083b87;color:#ffffff;border-radius:24px 24px 0 0;padding:28px 32px;">
            <div style="font-size:14px;letter-spacing:0.08em;text-transform:uppercase;opacity:0.85;">Poonawalla Fincorp</div>
            <h1 style="margin:10px 0 0;font-size:28px;line-height:1.2;">Your loan onboarding link is ready</h1>
          </div>
          <div style="background:#ffffff;border-radius:0 0 24px 24px;padding:32px;box-shadow:0 18px 38px rgba(8,59,135,0.12);">
            <p style="margin:0 0 16px;">Dear {safe_name},</p>
            <p style="margin:0 0 16px;line-height:1.6;">
              Please use the secure link below to continue your Poonawalla Fincorp video-based loan onboarding flow for campaign <strong>{safe_campaign}</strong>.
            </p>
            <p style="margin:24px 0;">
              <a href="{safe_url}" style="display:inline-block;background:#0b4ea2;color:#ffffff;text-decoration:none;padding:14px 22px;border-radius:12px;font-weight:700;">
                Open Secure Application Link
              </a>
            </p>
            <p style="margin:0 0 12px;line-height:1.6;">If the button does not work, copy this URL into your browser:</p>
            <p style="margin:0 0 16px;word-break:break-all;color:#1e63bd;">{safe_url}</p>
            <p style="margin:0;color:#41546f;line-height:1.6;">
              This link is intended only for you. Please do not share it with anyone else.
            </p>
          </div>
        </div>
      </body>
    </html>
    """
