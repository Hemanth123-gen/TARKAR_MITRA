"""Sends citizen e-mails: receipt + tracking link, status updates, walk-in PIN.

Real e-mail: set SMTP_HOST / SMTP_PORT / SMTP_USERNAME / SMTP_PASSWORD / MAIL_FROM in .env (e.g. the Takrar Gmail
account: smtp.gmail.com, 587, an app password). With a username set, the connection uses STARTTLS and logs in.
Without a username (local tests only) it goes to the local Mailpit test inbox.
"""
from __future__ import annotations

import asyncio
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from app.config import get_settings


def configured_for_real() -> bool:
    return bool(get_settings().smtp_username)


def _send_sync(to_address: str, subject: str, body: str) -> None:
    s = get_settings()
    msg = EmailMessage()
    msg["From"] = formataddr(("Takrar Mitra", s.mail_from))
    msg["To"], msg["Subject"] = to_address, subject
    msg.set_content(body)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
        if s.smtp_username:  # real mail server: encrypted connection + login
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(s.smtp_username, s.smtp_password.replace(" ", ""))  # Gmail shows it as 4 groups
        smtp.send_message(msg)


async def send(to_address: str, subject: str, body: str) -> None:
    await asyncio.to_thread(_send_sync, to_address, subject, body)
