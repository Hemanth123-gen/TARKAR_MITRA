"""Demo inbox: SMS / WhatsApp / e-mail go to Mailpit (nothing real is sent).

Real use: replace send() with the government SMS gateway / mail server (one setting).
"""
from __future__ import annotations

import asyncio
import smtplib
from email.message import EmailMessage

from app.config import get_settings


def _send_sync(to_address: str, subject: str, body: str, channel: str) -> None:
    s = get_settings()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.mail_from, to_address, subject
    msg["X-Takrar-Channel"] = channel  # SMS | WHATSAPP | EMAIL (shown in Mailpit)
    msg.set_content(body)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=5) as smtp:
        smtp.send_message(msg)


async def send(to_address: str, subject: str, body: str, channel: str = "SMS") -> None:
    await asyncio.to_thread(_send_sync, to_address, subject, body, channel)


def sms_address(masked_mobile: str) -> str:
    """Mock SMS 'address' shown in Mailpit. Only the last 4 digits are visible."""
    return f"{masked_mobile}@sms.mock"
