"""Email dispatch — SMTP in production, stdout dev_link fallback in development."""
import smtplib
import logging
from email.mime.text import MIMEText
from config_defaults.settings import settings

log = logging.getLogger("swapcircle.auth")


def dispatch_email(to: str, subject: str, body: str) -> dict:
    """Send email or return dev_link. Returns {"dev_link": url} or {} in prod."""
    # Log body to stdout so developer can see the link
    log.info("EMAIL to=%s subject=%s\n%s", to, subject, body)

    if settings.environment in ("production", "prod"):
        # Real send via SMTP
        if settings.smtp_user and settings.smtp_password:
            msg = MIMEText(body, "plain")
            msg["Subject"] = subject
            msg["From"] = settings.smtp_from_email or settings.smtp_user
            msg["To"] = to
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as s:
                s.starttls()
                s.login(settings.smtp_user, settings.smtp_password)
                s.sendmail(msg["From"], [to], msg.as_string())
        return {}

    # Dev: extract the link from the body and return it
    for line in body.splitlines():
        if line.startswith("http"):
            return {"dev_link": line.strip()}
    return {}


def send_verification_email(to: str, token: str) -> dict:
    """Send email verification link."""
    link = f"{settings.frontend_url}/auth/verify?token={token}"
    body = f"Verify your SwapCircle account:\n{link}\n\nLink expires in 24 hours."
    return dispatch_email(to, "Verify your SwapCircle email", body)


def send_password_reset_email(to: str, token: str) -> dict:
    """Send password reset link."""
    link = f"{settings.frontend_url}/auth/reset?token={token}"
    body = f"Reset your SwapCircle password:\n{link}\n\nLink expires in 1 hour."
    return dispatch_email(to, "Reset your SwapCircle password", body)
