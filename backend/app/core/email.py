"""Email delivery via Resend (Phase 17 Step 1).

Three transactional emails, each bilingual (Bangla first, then
English) in a single message: the membership-approval email with
the one-time temporary password and login link, the approval email
for a student who already has a linked account (no password in
it — Batch 1), and the password-reset email with the reset link.

Sending is best-effort and never raises: when no Resend API
key is configured (development, tests) the call logs a warning
and returns False, so local flows keep working. A failed send
in production is logged the same way — the caller decides
whether the flow can continue without the email (approval:
yes, the admin still sees the password once; password reset:
no, the token is never returned in production).
No new dependency: Resend's REST API is called with httpx.
"""

import logging

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

RESEND_API_URL = "https://api.resend.com/emails"


def send_email(to: str, subject: str, html: str) -> bool:
    """Send one email through Resend; False when not configured/failing."""
    settings = get_settings()
    if not settings.resend_configured:
        logger.warning("Email not sent to %s: RESEND_API_KEY is not set.", to)
        return False
    try:
        response = httpx.post(
            RESEND_API_URL,
            headers={
                "Authorization": f"Bearer {settings.resend_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "from": settings.email_from,
                "to": [to],
                "subject": subject,
                "html": html,
            },
            timeout=30,
            trust_env=False,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("Email to %s failed: %s", to, exc)
        return False
    return True


def approval_email(
    *, name: str, membership_number: str, temp_password: str, login_url: str
) -> tuple[str, str]:
    """Subject + bilingual HTML for a membership approval."""
    subject = f"SDA সদস্যপদ অনুমোদিত — Membership Approved ({membership_number})"
    html = f"""<p>প্রিয় {name},</p>
<p>আপনার সদস্যপদ আবেদন অনুমোদিত হয়েছে। আপনার সদস্যপদ নম্বর:
<strong>{membership_number}</strong></p>
<p>প্রথমবার লগইন করতে এই অস্থায়ী পাসওয়ার্ডটি ব্যবহার করুন:
<strong>{temp_password}</strong></p>
<p>লগইন করুন: <a href="{login_url}">{login_url}</a></p>
<p>প্রথম লগইনে আপনাকে পাসওয়ার্ড পরিবর্তন করতে হবে।
অস্থায়ী পাসওয়ার্ডটি কাউকে দেবেন না।</p>
<hr>
<p>Dear {name},</p>
<p>Your membership application has been approved. Your membership
number is: <strong>{membership_number}</strong></p>
<p>Use this one-time temporary password for your first login:
<strong>{temp_password}</strong></p>
<p>Log in here: <a href="{login_url}">{login_url}</a></p>
<p>You will be asked to change your password at first login.
Do not share the temporary password with anyone.</p>
<p>— Sylhet Divisional Association, JKKNIU</p>"""
    return subject, html


def approval_email_existing_account(
    *, name: str, membership_number: str, login_url: str, reset_url: str
) -> tuple[str, str]:
    """Subject + bilingual HTML for an approval on a linked account.

    No new password is created for these members — the email must
    never contain a password (Batch 1 fix: the old code passed
    ``None`` as the temporary password here, so the email literally
    said "None"). It tells the member to log in with the password
    they already have, and points at Forgot password if forgotten.
    """
    subject = f"SDA সদস্যপদ অনুমোদিত — Membership Approved ({membership_number})"
    html = f"""<p>প্রিয় {name},</p>
<p>আপনার সদস্যপদ আবেদন অনুমোদিত হয়েছে। আপনার সদস্যপদ নম্বর:
<strong>{membership_number}</strong></p>
<p>আপনার আগের অ্যাকাউন্টটি এখনো চালু আছে — একই পাসওয়ার্ড দিয়ে
লগইন করুন: <a href="{login_url}">{login_url}</a></p>
<p>পাসওয়ার্ড ভুলে গেলে এখান থেকে রিসেট করুন:
<a href="{reset_url}">{reset_url}</a></p>
<hr>
<p>Dear {name},</p>
<p>Your membership application has been approved. Your membership
number is: <strong>{membership_number}</strong></p>
<p>Your existing account still works — log in with your current
password here: <a href="{login_url}">{login_url}</a></p>
<p>If you forgot your password, reset it here:
<a href="{reset_url}">{reset_url}</a></p>
<p>— Sylhet Divisional Association, JKKNIU</p>"""
    return subject, html


def password_reset_email(*, name: str, reset_url: str) -> tuple[str, str]:
    """Subject + bilingual HTML for a password-reset request."""
    subject = "SDA পাসওয়ার্ড রিসেট — Password Reset"
    html = f"""<p>প্রিয় {name},</p>
<p>আপনার অ্যাকাউন্টের পাসওয়ার্ড রিসেট করতে এই লিংকে ক্লিক করুন:
<a href="{reset_url}">{reset_url}</a></p>
<p>লিংকটি ১ ঘণ্টা কার্যকর থাকবে এবং একবারই ব্যবহার করা যাবে।
আপনি এই অনুরোধ না করে থাকলে এই ইমেইলটি উপেক্ষা করুন।</p>
<hr>
<p>Dear {name},</p>
<p>To reset your account password, click this link:
<a href="{reset_url}">{reset_url}</a></p>
<p>The link is valid for 1 hour and can be used only once.
If you did not request this, please ignore this email.</p>
<p>— Sylhet Divisional Association, JKKNIU</p>"""
    return subject, html
