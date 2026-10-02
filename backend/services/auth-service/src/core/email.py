import logging
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid, parseaddr

import aiosmtplib

from src.core.config import settings

# Inherit Uvicorn's configured handler so successful sends are visible too.
logger = logging.getLogger("uvicorn.error").getChild(__name__)


def _build_reset_message(to: str, reset_url: str) -> EmailMessage:
    minutes = settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES
    sender = parseaddr(settings.SMTP_FROM)[1]
    message = EmailMessage()
    message["From"] = formataddr(("Nightflex", sender))
    message["To"] = to
    message["Subject"] = "Reset your Nightflex password"
    message["Date"] = formatdate(localtime=False, usegmt=True)
    message["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[-1])
    message["Reply-To"] = sender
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
        logger.info("password_reset_email status=skipped reason=email_disabled")
        return
    reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={token}"
    message = _build_reset_message(to, reset_url)
    try:
        refused, _ = await aiosmtplib.send(
            message,
            hostname=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            username=settings.SMTP_USERNAME,
            password=settings.SMTP_PASSWORD,
            start_tls=settings.SMTP_USE_TLS and settings.SMTP_PORT == 587,
            use_tls=settings.SMTP_USE_TLS and settings.SMTP_PORT == 465,
            timeout=15,
        )
    except (aiosmtplib.SMTPException, OSError) as exc:
        # SMTP error text/tracebacks can contain recipient addresses or secrets.
        codes = (
            [response.code for response in exc.recipients]
            if isinstance(exc, aiosmtplib.SMTPRecipientsRefused)
            else [getattr(exc, "code", None)]
        )
        for code in codes:
            logger.error(
                "password_reset_email status=failed message_id=%s error_type=%s smtp_code=%s",
                message["Message-ID"], type(exc).__name__, code,
            )
        return
    if refused:
        for response in refused.values():
            logger.error(
                "password_reset_email status=failed message_id=%s error_type=SMTPRecipientRefused smtp_code=%s",
                message["Message-ID"], response.code,
            )
        return
    logger.info("password_reset_email status=accepted message_id=%s", message["Message-ID"])
