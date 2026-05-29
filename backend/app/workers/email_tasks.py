import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.core.config import settings
from app.workers.celery_app import celery_app


def _send_smtp(to_email: str, subject: str, html_body: str) -> None:
    msg = MIMEMultipart("alternative")
    msg["From"] = settings.FROM_EMAIL
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        server.send_message(msg)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def send_verification_email(self, user_email: str, full_name: str, token: str):
    verify_url = f"{settings.FRONTEND_URL}/verify-email?token={token}"

    try:
        _send_smtp(
            to_email=user_email,
            subject="Verify your BuyKaro email",
            html_body=f"""
                <h2>Welcome to BuyKaro, {full_name}!</h2>
                <p>Click the link below to verify your email address:</p>
                <a href="{verify_url}">Verify Email</a>
                <p>This link expires in 24 hours.</p>
            """,
        )
    except Exception as exc:
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def send_password_reset_otp(self, user_email: str, otp: str):
    try:
        _send_smtp(
            to_email=user_email,
            subject="BuyKaro — Password Reset OTP",
            html_body=f"""
                <h2>Your password reset code</h2>
                <p style="font-size:32px;font-weight:bold;letter-spacing:8px">{otp}</p>
                <p>This code expires in <strong>10 minutes</strong>.</p>
                <p>If you didn't request this, ignore this email.</p>
            """,
        )
    except Exception as exc:
        raise self.retry(exc=exc)
