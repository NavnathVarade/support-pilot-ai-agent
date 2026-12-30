import logging
import smtplib
import uuid
from email.message import EmailMessage

from app.core.config import get_settings

log = logging.getLogger(__name__)


def send_email(to: str, subject: str, body: str) -> None:
    """SMTP when configured; otherwise a local outbox file (development only)."""
    settings = get_settings()
    if settings.smtp_host:
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = settings.smtp_from, to, subject
        message.set_content(body)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            smtp.starttls()
            if settings.smtp_user and settings.smtp_password:
                smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            smtp.send_message(message)
        return
    if settings.environment == "production":
        log.error("email not sent: SMTP_HOST is not configured")
        return
    settings.outbox_dir.mkdir(parents=True, exist_ok=True)
    (settings.outbox_dir / f"{uuid.uuid4()}.txt").write_text(f"To: {to}\nSubject: {subject}\n\n{body}\n")
