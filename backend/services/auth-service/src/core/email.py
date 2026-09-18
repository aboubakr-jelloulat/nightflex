import logging
import uuid
from email.message import EmailMessage

import aiosmtplib

from src.core.config import settings

logger = logging.getLogger(__name__)


def _build_reset_message(to: str, reset_url: str) -> EmailMessage:
    minutes = settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES
    message = EmailMessage()
    message["From"] = settings.SMTP_FROM
    message["To"] = to
    message["Subject"] = "Reset your Nightflex password"
    message["Message-ID"] = f"<{uuid.uuid4()}@auth-service>"
    message["X-Mailer"] = "nightflex-auth-service"
    message["List-Unsubscribe"] = f"<mailto:{settings.SMTP_FROM}>"
    message["Reply-To"] = settings.SMTP_FROM
    message.set_content(
        "We received a request to reset your Nightflex password.\n\n"
        f"{reset_url}\n\n"
        f"This link expires in {minutes} minutes and can be used once.\n\n"
        "If you did not request this, ignore this email."
    )
    message.add_alternative(
        "<p>We received a request to reset your Nightflex password.</p>"
        f'<p><a href="{reset_url}">Reset password</a></p>'
        f"<p>This link expires in {minutes} minutes and can be used once.</p>"
        "<p>If you did not request this, ignore this email.</p>",
        subtype="html",
    )
    return message


async def send_password_reset_email(to: str, token: str) -> None:
    if not settings.EMAIL_ENABLED:
        return
    reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={token}"
    try:
        await aiosmtplib.send(
            _build_reset_message(to, reset_url),
            hostname=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            username=settings.SMTP_USERNAME,
            password=settings.SMTP_PASSWORD,
            start_tls=settings.SMTP_USE_TLS and settings.SMTP_PORT == 587,
            use_tls=settings.SMTP_USE_TLS and settings.SMTP_PORT == 465,
        )
    except (aiosmtplib.SMTPException, OSError):
        logger.exception("password reset email delivery failed")