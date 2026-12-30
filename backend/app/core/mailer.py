"""Outgoing mail for password resets.

email   SMTP is configured (SOPHIA_SMTP_HOST)
outbox  development only: the message is written to <data dir>/outbox
admin   nothing is sent; users are told to ask an administrator for a link
"""

from __future__ import annotations

import logging
import secrets
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage

from app.core.config import get_settings

log = logging.getLogger(__name__)


def delivery_mode() -> str:
    s = get_settings()
    if s.smtp_host:
        return "email"
    return "admin" if s.environment == "production" else "outbox"


def send(to: str, subject: str, body: str) -> None:
    """Deliver a message. Its text and recipient are never logged."""
    s, mode = get_settings(), delivery_mode()
    if mode == "admin":
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    msg.set_content(body)
    if mode == "outbox":
        box = s.data_dir / "outbox"
        box.mkdir(parents=True, exist_ok=True)
        path = box / f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}.txt"
        path.write_text(f"To: {to}\nSubject: {subject}\n\n{body}\n", encoding="utf-8")
        log.warning("No SMTP server is configured: a message was written to %s instead of being sent", box)
        return
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
            if s.smtp_starttls:
                smtp.starttls(context=ssl.create_default_context())
            if s.smtp_username:
                smtp.login(s.smtp_username, s.smtp_password or "")
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException) as exc:
        log.error("Password reset mail could not be sent: %s", type(exc).__name__)
