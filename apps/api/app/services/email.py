"""Production email delivery service supporting Resend and SMTP with branded OTP templates."""

import smtplib
from email.message import EmailMessage
from html import escape

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import logger


def _render_otp_html(otp: str, role_label: str, expiry_minutes: int) -> str:
    safe_role = escape(role_label)
    safe_otp = escape(otp)
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>MOMENTRA AI Verification Code</title></head>
<body style="margin:0;padding:0;background:#070B14;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#F8FAFC;">
  <table width="100%" cellpadding="0" cellspacing="0" style="padding:40px 16px;">
    <tr>
      <td align="center">
        <table width="520" cellpadding="0" cellspacing="0" style="background:#0F172A;border:1px solid #1E293B;border-radius:16px;padding:36px;">
          <tr>
            <td>
              <div style="font-size:13px;letter-spacing:2px;font-weight:700;color:#818CF8;text-transform:uppercase;">MOMENTRA AI</div>
              <h1 style="margin:12px 0 8px;font-size:22px;color:#FFFFFF;">Your {safe_role} Verification Code</h1>
              <p style="margin:0 0 24px;font-size:14px;line-height:1.6;color:#94A3B8;">
                Enter the six-digit code below to securely access your MOMENTRA AI workspace. This code expires in {expiry_minutes} minutes.
              </p>
              <div style="background:#070B14;border:1px solid #334155;border-radius:12px;padding:20px;text-align:center;margin-bottom:24px;">
                <span style="font-size:34px;font-weight:800;letter-spacing:10px;color:#38BDF8;font-family:monospace;">{safe_otp}</span>
              </div>
              <p style="margin:0;font-size:12px;line-height:1.6;color:#64748B;">
                If you did not request this verification code, you can safely ignore this email. Never share this code with anyone.
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


class EmailService:
    """Dispatches transactional OTP emails via Resend or SMTP."""

    def send_otp_email(self, recipient_email: str, otp: str, purpose: str) -> str:
        settings = get_settings()
        role_label = (
            "Photographer Studio"
            if purpose == "photographer_auth"
            else "Platform Admin"
            if purpose == "admin_auth"
            else "Attendee"
        )
        expiry_minutes = max(1, settings.otp_expiry_seconds // 60)
        subject = f"{otp} is your MOMENTRA AI verification code"
        html_body = _render_otp_html(otp, role_label, expiry_minutes)
        text_body = (
            f"MOMENTRA AI ({role_label})\n\n"
            f"Your verification code is: {otp}\n"
            f"It expires in {expiry_minutes} minutes.\n"
        )

        if settings.email_webhook_url.strip():
            try:
                import httpx

                headers = {"Content-Type": "application/json"}
                if settings.email_webhook_secret.strip():
                    headers["x-internal-email-secret"] = settings.email_webhook_secret.strip()
                resp = httpx.post(
                    settings.email_webhook_url.strip(),
                    json={
                        "from": settings.email_from,
                        "to": recipient_email,
                        "subject": subject,
                        "html": html_body,
                        "text": text_body,
                    },
                    headers=headers,
                    timeout=15.0,
                )
                if resp.status_code >= 400:
                    raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
                logger.info("Sent OTP email via HTTPS relay to %s", recipient_email)
                return "webhook"
            except Exception as exc:
                logger.exception("Webhook email delivery failed for %s: %s", recipient_email, exc)
                raise AppError(
                    message=f"Email delivery via HTTPS relay failed: {exc}",
                    status_code=502,
                    code="email_delivery_failed",
                )

        use_resend = bool(settings.resend_api_key.strip()) and (
            settings.email_provider == "resend" or not settings.smtp_host.strip()
        )
        if use_resend:
            try:
                import resend

                resend.api_key = settings.resend_api_key.strip()
                resend.Emails.send(
                    {
                        "from": settings.email_from,
                        "to": [recipient_email],
                        "subject": subject,
                        "html": html_body,
                        "text": text_body,
                    }
                )
                logger.info("Sent OTP email via Resend to %s", recipient_email)
                return "resend"
            except Exception as exc:
                logger.exception("Resend delivery failed for %s: %s", recipient_email, exc)
                raise AppError(
                    message=f"Email delivery via Resend failed: {exc}",
                    status_code=502,
                    code="email_delivery_failed",
                )

        if settings.smtp_host.strip():
            try:
                msg = EmailMessage()
                msg["Subject"] = subject
                msg["From"] = settings.email_from
                msg["To"] = recipient_email
                msg.set_content(text_body)
                msg.add_alternative(html_body, subtype="html")

                with smtplib.SMTP(settings.smtp_host.strip(), settings.smtp_port, timeout=15) as server:
                    if settings.smtp_use_tls:
                        server.starttls()
                    if settings.smtp_user.strip() and settings.smtp_password:
                        server.login(settings.smtp_user.strip(), settings.smtp_password)
                    server.send_message(msg)
                logger.info("Sent OTP email via SMTP to %s", recipient_email)
                return "smtp"
            except Exception as exc:
                logger.exception("SMTP delivery failed for %s: %s", recipient_email, exc)
                raise AppError(
                    message=f"Email delivery via SMTP failed: {exc}",
                    status_code=502,
                    code="email_delivery_failed",
                )

        if settings.environment == "development":
            # Development-only console outbox so local testing works before SMTP/Resend keys are added.
            # Never exposed in API responses and disabled in staging/production.
            logger.warning(
                "[DEV EMAIL OUTBOX] To=%s Purpose=%s OTP=%s (Configure RESEND_API_KEY or SMTP_HOST for real email delivery)",
                recipient_email,
                purpose,
                otp,
            )
            return "dev_console"

        raise AppError(
            message="Email delivery provider is not configured. Set RESEND_API_KEY or SMTP_HOST/SMTP_USER/SMTP_PASSWORD.",
            status_code=503,
            code="email_provider_unconfigured",
        )


email_service = EmailService()
