"""
ReviveAI - Email delivery
--------------------------
By default (SMTP_ENABLED=False) ReviveAI *simulates* sending emails:
it prints the message to the console and writes a copy to
/logs/sent_emails/ so you can see exactly what would have gone out,
with zero setup and no risk of accidentally emailing anyone during a demo.

Set SMTP_ENABLED=True and fill in the SMTP_* variables in .env to send
real emails via smtplib (stdlib - no extra package required).
"""

import os
import smtplib
import re
from email.mime.text import MIMEText
from datetime import datetime

from config import config


def _safe_filename(text):
    return re.sub(r"[^a-zA-Z0-9_-]", "_", text)[:60]


def _simulate_send(to_email, subject, body):
    os.makedirs(os.path.join(config.LOG_DIR, "sent_emails"), exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = f"{timestamp}_{_safe_filename(to_email)}.txt"
    path = os.path.join(config.LOG_DIR, "sent_emails", filename)

    with open(path, "w", encoding="utf-8") as f:
        f.write(f"To: {to_email}\n")
        f.write(f"From: {config.SENDER_NAME}\n")
        f.write(f"Subject: {subject}\n")
        f.write("-" * 60 + "\n")
        f.write(body + "\n")

    print("\n" + "=" * 60)
    print(f"[ReviveAI] SIMULATED EMAIL -> {to_email}")
    print(f"Subject: {subject}")
    print("-" * 60)
    print(body)
    print("=" * 60 + "\n")
    return True, path


def _real_send(to_email, subject, body):
    if not config.SMTP_USER or not config.SMTP_PASSWORD:
        raise RuntimeError(
            "SMTP_ENABLED is True but SMTP_USER / SMTP_PASSWORD are not set in .env"
        )

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = config.SMTP_USER
    msg["To"] = to_email

    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as server:
        server.starttls()
        server.login(config.SMTP_USER, config.SMTP_PASSWORD)
        server.sendmail(config.SMTP_USER, [to_email], msg.as_string())

    return True, None


def send_email(to_email, subject, body):
    """
    Sends (or simulates) an email. Always returns (success: bool, detail).
    Never raises - failures are caught and reported so the recovery loop
    keeps running even if a single send fails.
    """
    try:
        if config.SMTP_ENABLED:
            return _real_send(to_email, subject, body)
        return _simulate_send(to_email, subject, body)
    except Exception as exc:
        print(f"[ReviveAI] Email send failed for {to_email}: {exc}")
        return False, str(exc)
