import smtplib
from email.message import EmailMessage
from typing import Optional
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import NotificationEvent

settings = get_settings()


def create_notification(
    db: Session,
    organization_id: str,
    category: str,
    title: str,
    message: str,
    severity: str = "INFO",
    action_url: str = "/dashboard",
    recipient_user_id: Optional[str] = None,
    recipient_email: Optional[str] = None,
) -> NotificationEvent:
    email_sent = False
    if recipient_email and settings.SMTP_HOST:
        try:
            msg = EmailMessage()
            msg["Subject"] = f"[PrivacyGuard] {title}"
            msg["From"] = settings.SMTP_FROM
            msg["To"] = recipient_email
            msg.set_content(message)
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=5) as server:
                server.starttls()
                if settings.SMTP_USER:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
            email_sent = True
        except Exception:
            email_sent = False

    notif = NotificationEvent(
        organization_id=organization_id,
        recipient_user_id=recipient_user_id,
        category=category,
        severity=severity,
        title=title,
        message=message,
        action_url=action_url,
        is_read=False,
        email_dispatched=email_sent,
    )
    db.add(notif)
    db.flush()
    return notif
