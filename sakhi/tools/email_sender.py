"""SMTP email sender — use a Gmail App Password, not your real password."""
from __future__ import annotations

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from config.settings import settings
from utils.logger import log


def send_email(to: str, subject: str, body: str) -> bool:
    if not (settings.email_address and settings.email_password):
        log.warning("Email not configured — EMAIL_ADDRESS / EMAIL_PASSWORD missing.")
        return False

    msg = MIMEMultipart()
    msg["From"] = settings.email_address
    msg["To"] = to
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    try:
        with smtplib.SMTP(settings.smtp_server, settings.smtp_port, timeout=15) as s:
            s.starttls()
            s.login(settings.email_address, settings.email_password)
            s.sendmail(settings.email_address, [to], msg.as_string())
        log.info("Email sent to {}", to)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("send_email failed: {}", exc)
        return False


__all__ = ["send_email"]
