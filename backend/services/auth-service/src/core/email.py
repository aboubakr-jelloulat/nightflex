import logging
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid, parseaddr

import aiosmtplib

from src.core.config import settings

# Inherit Uvicorn's configured handler so successful sends are visible too.
logger = logging.getLogger("uvicorn.error").getChild(__name__)


def login_email_available() -> bool:
    return bool(settings.EMAIL_ENABLED and settings.SMTP_HOST and settings.SMTP_FROM
                and (settings.ENVIRONMENT in {"development", "test"} or settings.SMTP_USE_TLS))


async def send_login_code(to: str, code: str, purpose: str) -> bool:
    """A rejected/ambiguous delivery never authorizes a login or security action."""
    if not login_email_available():
        return False
    labels = {"registration": "complete your registration", "login": "sign in", "deletion": "delete your account",
              "connection": "update your Google connection", "email_change": "change your email",
              "email_new": "verify your new email", "enrollment": "enable email verification",
              "disable": "disable two-step verification"}
    message = EmailMessage()
    message["From"] = settings.SMTP_FROM
    message["To"] = to
    message["Subject"] = "Your Nightflex verification code"
    message["Date"] = formatdate(localtime=False, usegmt=True)
    message["Message-ID"] = make_msgid()
    message.set_content(f"Your Nightflex code to {labels[purpose]} is:\n\n{code}\n\n"
        f"This code expires in {settings.EMAIL_CODE_TTL_SECONDS // 60} minutes and can be used once.\n"
        "Never share this code. If you did not request it, do not use it and secure your account.")
    try:
        refused, _ = await aiosmtplib.send(message, hostname=settings.SMTP_HOST, port=settings.SMTP_PORT,
            username=settings.SMTP_USERNAME or None, password=settings.SMTP_PASSWORD or None,
            start_tls=settings.SMTP_USE_TLS and settings.SMTP_PORT != 465,
            use_tls=settings.SMTP_USE_TLS and settings.SMTP_PORT == 465, timeout=15)
        logger.info("login_code_email status=%s purpose=%s", "failed" if refused else "accepted", purpose)
        return not refused
    except (aiosmtplib.SMTPException, OSError, ValueError) as exc:
        logger.error("login_code_email status=failed purpose=%s error_type=%s", purpose, type(exc).__name__)
        return False


async def send_security_email(to: str, event: str) -> None:
    """Post-commit notification; delivery failures never reverse a security change."""
    if not settings.EMAIL_ENABLED:
        logger.info("security_email status=skipped event=%s", event)
        return
    message = EmailMessage()
    message["From"] = settings.SMTP_FROM
    message["To"] = to
    message["Subject"] = "Nightflex account security update"
    message["Date"] = formatdate(localtime=False, usegmt=True)
    message["Message-ID"] = make_msgid()
    descriptions = {
        "two_factor_enabled": "Two-factor authentication was enabled.",
        "two_factor_replaced": "Your verification method was changed to email.",
        "two_factor_disabled": "Two-factor authentication was disabled.",
        "email_changed": "Your account email address was changed.",
    }
    message.set_content(descriptions.get(event, "Your account security settings changed.") +
                        "\n\nIf you did not make this change, secure your Nightflex account immediately.")
    try:
        refused, _ = await aiosmtplib.send(message, hostname=settings.SMTP_HOST, port=settings.SMTP_PORT,
            username=settings.SMTP_USERNAME or None, password=settings.SMTP_PASSWORD or None,
            start_tls=settings.SMTP_USE_TLS and settings.SMTP_PORT != 465,
            use_tls=settings.SMTP_USE_TLS and settings.SMTP_PORT == 465, timeout=15)
        logger.info("security_email status=%s event=%s", "failed" if refused else "accepted", event)
    except (aiosmtplib.SMTPException, OSError, ValueError) as exc:
        logger.error("security_email status=failed event=%s error_type=%s", event, type(exc).__name__)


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


async def send_password_reset_email(to: str, token: str) -> bool:
    if not login_email_available():
        logger.info("password_reset_email status=skipped reason=email_unavailable")
        return False
    reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password#token={token}"
    message = _build_reset_message(to, reset_url)
    try:
        refused, _ = await aiosmtplib.send(
            message,
            hostname=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            username=settings.SMTP_USERNAME or None,
            password=settings.SMTP_PASSWORD or None,
            start_tls=settings.SMTP_USE_TLS and settings.SMTP_PORT != 465,
            use_tls=settings.SMTP_USE_TLS and settings.SMTP_PORT == 465,
            timeout=15,
        )
    except (aiosmtplib.SMTPException, OSError, ValueError) as exc:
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
        return False
    if refused:
        for response in refused.values():
            logger.error(
                "password_reset_email status=failed message_id=%s error_type=SMTPRecipientRefused smtp_code=%s",
                message["Message-ID"], response.code,
            )
        return False
    logger.info("password_reset_email status=accepted message_id=%s", message["Message-ID"])
    return True
