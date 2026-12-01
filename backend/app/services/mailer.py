"""Pengiriman email sederhana via SMTP (dipakai untuk reset password)."""
from __future__ import annotations

import asyncio
import logging
import smtplib
from email.message import EmailMessage

from ..core.config import settings

log = logging.getLogger("depai.mail")


def smtp_configured() -> bool:
    return bool(settings.smtp_host)


def _send(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as s:
        s.starttls()
        if settings.smtp_user:
            s.login(settings.smtp_user, settings.smtp_password)
        s.send_message(msg)


async def send_mail(to: str, subject: str, body: str) -> bool:
    if not smtp_configured():
        return False
    try:
        await asyncio.to_thread(_send, to, subject, body)
        return True
    except Exception as e:  # noqa: BLE001
        log.error("Gagal mengirim email: %s", e)
        return False
