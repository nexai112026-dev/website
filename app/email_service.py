from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr
import html
import logging
import smtplib
from urllib.parse import urlencode

from app.config import Settings, get_settings

logger = logging.getLogger("nexai.email")


@dataclass(frozen=True)
class EnrollmentEmailPayload:
    enrollment_code: str
    full_name: str
    email: str
    phone: str
    college_or_org: str
    qualification: str
    graduation_year: str
    city: str
    program_type: str
    course_track: str
    learning_mode: str
    preferred_batch: str
    goals_notes: str
    referral_source: str = "Website"
    status: str = "New"


def _render_details_text(payload: EnrollmentEmailPayload, *, include_referral: bool = False) -> str:
    lines = [
        f"Reference ID: {payload.enrollment_code}",
        f"Full Name: {payload.full_name}",
        f"Email: {payload.email}",
        f"Phone: {payload.phone}",
        f"College / Organization: {payload.college_or_org or '-'}",
        f"Qualification: {payload.qualification or '-'} ({payload.graduation_year or '-'})",
        f"City: {payload.city}",
        f"Program Type: {payload.program_type}",
        f"Course Track: {payload.course_track}",
        f"Learning Mode: {payload.learning_mode}",
        f"Preferred Batch: {payload.preferred_batch}",
        f"Status: {payload.status}",
    ]
    if include_referral:
        lines.append(f"Referral Source: {payload.referral_source or 'Website'}")
    lines.append(f"Notes / Goals: {payload.goals_notes or '-'}")
    return "\n".join(lines)


def _render_details_rows(payload: EnrollmentEmailPayload, *, include_referral: bool = False) -> str:
    e = html.escape
    qual_text = e(payload.qualification or "-")
    if payload.graduation_year:
        qual_text += f" ({e(payload.graduation_year)})"

    rows = [
        ("Reference ID", f"<strong>{e(payload.enrollment_code)}</strong>"),
        ("Candidate Name", e(payload.full_name)),
        ("Email &amp; Mobile", f"{e(payload.email)} &middot; {e(payload.phone)}"),
        ("College / Organization", e(payload.college_or_org or "-")),
        ("Qualification", qual_text),
        ("City", e(payload.city)),
        ("Program Type", e(payload.program_type)),
        ("Course Track", f"<strong>{e(payload.course_track)}</strong>"),
        ("Mode &amp; Batch", f"{e(payload.learning_mode)} &middot; {e(payload.preferred_batch)}"),
        ("Application Status", e(payload.status)),
    ]
    if include_referral:
        rows.append(("Referral Source", e(payload.referral_source or "Website")))
    if payload.goals_notes:
        rows.append(("Goals / Notes", e(payload.goals_notes)))

    return "".join(
        f"<tr><th style='text-align:left;padding:10px 12px;border-bottom:1px solid #e2e8f5;color:#475569;width:38%;'>{label}</th>"
        f"<td style='padding:10px 12px;border-bottom:1px solid #e2e8f5;'>{value}</td></tr>"
        for label, value in rows
    )


def _wrap_html_card(*, title: str, subtitle_html: str, intro_html: str, rows_html: str, cta_url: str, cta_label: str) -> str:
    e = html.escape
    return f"""\
<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:24px;background:#f6f8fd;font-family:Inter,Arial,sans-serif;color:#0f172a;">
  <div style="max-width:620px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f5;border-radius:16px;overflow:hidden;">
    <div style="background:linear-gradient(135deg,#04102b 0%,#0c328c 55%,#1a66f0 100%);padding:28px 30px;color:#ffffff;">
      <div style="font-size:12px;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;color:#ffd447;">NexAi Technologies &middot; Chrompet, Chennai</div>
      <h1 style="margin:8px 0 4px;font-size:22px;line-height:1.25;">{e(title)}</h1>
      <p style="margin:0;color:#dbe8ff;font-size:14px;">{subtitle_html}</p>
    </div>
    <div style="padding:26px 30px;">
      {intro_html}
      <table style="width:100%;border-collapse:collapse;font-size:14px;border:1px solid #e2e8f5;border-radius:10px;">
        <tbody>{rows_html}</tbody>
      </table>
      <div style="margin:24px 0 8px;">
        <a href="{e(cta_url)}" style="display:inline-block;background:#1a66f0;color:#ffffff;text-decoration:none;font-weight:700;font-size:14px;padding:12px 20px;border-radius:10px;">
          {e(cta_label)}
        </a>
      </div>
    </div>
    <div style="background:#f8faff;border-top:1px solid #e2e8f5;padding:16px 30px;font-size:12px;color:#64748b;">
      NexAi Technologies &middot; Flat No. 18, 14th Cross Extension, Ezhumalai Nagar New Colony, Chrompet, Chennai &ndash; 600044<br>
      Phone: +91 9360278446 &middot; Email: inquiries@nexaiedu.in
    </div>
  </div>
</body>
</html>
"""


def build_enrollment_email(payload: EnrollmentEmailPayload, settings: Settings) -> EmailMessage:
    """Build a multipart plain-text + HTML confirmation email for the enrolled student."""
    base_url = settings.PUBLIC_BASE_URL.rstrip("/")
    track_query = urlencode({"code": payload.enrollment_code, "contact": payload.email})
    track_url = f"{base_url}/track?{track_query}"

    msg = EmailMessage()
    msg["Subject"] = f"NexAi Enrollment Confirmed – {payload.enrollment_code} ({payload.course_track})"
    msg["From"] = formataddr((settings.SMTP_FROM_NAME, settings.SMTP_FROM_EMAIL))
    msg["To"] = payload.email

    text_body = (
        f"Hi {payload.full_name},\n\n"
        f"Thank you for enrolling with NexAi Technologies!\n"
        f"Your registration has been recorded with the following details:\n\n"
        f"{_render_details_text(payload)}\n\n"
        f"Track your application status anytime:\n{track_url}\n\n"
        f"Our admissions team will reach out shortly.\n"
        f"NexAi Technologies | Chrompet, Chennai – 600044\n"
        f"Phone: +91 9360278446 | Email: inquiries@nexaiedu.in\n"
    )

    e = html.escape
    html_body = _wrap_html_card(
        title="Candidate Enrollment Confirmed",
        subtitle_html=f"Reference ID: <strong style='color:#ffd447;'>{e(payload.enrollment_code)}</strong>",
        intro_html=(
            f"<p style='margin:0 0 16px;font-size:15px;'>Hi <strong>{e(payload.full_name)}</strong>,</p>"
            f"<p style='margin:0 0 20px;font-size:14px;color:#334155;'>"
            f"Thank you for registering with <strong>NexAi Technologies</strong>. Below is a copy of your enrollment details for your records.</p>"
        ),
        rows_html=_render_details_rows(payload),
        cta_url=track_url,
        cta_label="Track Application Status ->",
    )

    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    return msg


def build_inquiries_notification_email(payload: EnrollmentEmailPayload, settings: Settings) -> EmailMessage:
    """Build an internal notification email for inquiries@nexaiedu.in."""
    base_url = settings.PUBLIC_BASE_URL.rstrip("/")
    portal_url = f"{base_url}/portal"

    msg = EmailMessage()
    msg["Subject"] = f"New Enrollment: {payload.enrollment_code} – {payload.full_name} ({payload.course_track})"
    msg["From"] = formataddr((settings.SMTP_FROM_NAME, settings.SMTP_FROM_EMAIL))
    msg["To"] = settings.INQUIRIES_EMAIL.strip()
    msg["Reply-To"] = payload.email

    text_body = (
        f"A new candidate has enrolled via the NexAi website:\n\n"
        f"{_render_details_text(payload, include_referral=True)}\n\n"
        f"Open Staff Portal:\n{portal_url}\n"
    )

    e = html.escape
    html_body = _wrap_html_card(
        title="New Candidate Enrollment Received",
        subtitle_html=f"{e(payload.full_name)} &middot; <strong style='color:#ffd447;'>{e(payload.enrollment_code)}</strong>",
        intro_html=(
            f"<p style='margin:0 0 20px;font-size:14px;color:#334155;'>"
            f"A new candidate registered on the website. Reply directly to this email to reach <strong>{e(payload.full_name)}</strong> ({e(payload.email)}), or open the Staff Portal to assign a counselor.</p>"
        ),
        rows_html=_render_details_rows(payload, include_referral=True),
        cta_url=portal_url,
        cta_label="Open Staff Portal ->",
    )

    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    return msg


def send_enrollment_confirmation_email(payload: EnrollmentEmailPayload) -> bool:
    """Send enrollment details to the student and to inquiries@nexaiedu.in via SMTP."""
    settings = get_settings()
    if not settings.email_enabled:
        logger.info(
            "SMTP_HOST is not configured; skipped enrollment emails for %s (%s).",
            payload.enrollment_code,
            payload.email,
        )
        return False

    messages = [build_enrollment_email(payload, settings)]
    inquiries_to = settings.INQUIRIES_EMAIL.strip()
    if inquiries_to:
        messages.append(build_inquiries_notification_email(payload, settings))

    try:
        if settings.SMTP_USE_SSL:
            with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                if settings.SMTP_USERNAME:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                for msg in messages:
                    server.send_message(msg)
        else:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                if settings.SMTP_USE_TLS:
                    server.starttls()
                if settings.SMTP_USERNAME:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                for msg in messages:
                    server.send_message(msg)

        logger.info(
            "Sent enrollment emails for %s to %s (inquiries=%s)",
            payload.enrollment_code,
            payload.email,
            inquiries_to or "disabled",
        )
        return True
    except Exception:
        logger.exception(
            "Failed to send enrollment emails for %s to %s",
            payload.enrollment_code,
            payload.email,
        )
        return False
