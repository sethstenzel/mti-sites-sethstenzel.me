"""Contact form notifications, sent through the Gmail API with a stored OAuth token."""

import base64
import logging
from email.message import EmailMessage

from django.conf import settings

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/gmail.send"]
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


def gmail_session():
    """An authorized HTTP session, refreshing and saving the token when it has expired."""
    from google.auth.transport.requests import AuthorizedSession, Request
    from google.oauth2.credentials import Credentials

    token_file = settings.GMAIL_TOKEN_FILE
    credentials = Credentials.from_authorized_user_file(str(token_file), SCOPES)
    if not credentials.valid:
        credentials.refresh(Request())
        token_file.write_text(credentials.to_json())
    return AuthorizedSession(credentials)


def build_email(contact):
    email = EmailMessage()
    email["To"] = settings.CONTACT_RECIPIENT_EMAIL
    email["Reply-To"] = contact.email
    email["Subject"] = f"sethstenzel.me message from {' '.join(contact.name.split())}"
    email.set_content(f"From: {contact.name} <{contact.email}>\n\n{contact.message}\n")
    return email


def send_contact_email(contact):
    """Email a saved message. Returns False on failure: the message is still in the admin."""
    if not settings.CONTACT_RECIPIENT_EMAIL or not settings.GMAIL_TOKEN_FILE.exists():
        logger.warning("Contact email is not configured; message %s is only in the admin", contact.pk)
        return False
    try:
        raw = base64.urlsafe_b64encode(build_email(contact).as_bytes()).decode()
        gmail_session().post(SEND_URL, json={"raw": raw}, timeout=10).raise_for_status()
    except Exception:
        logger.exception("Could not email contact message %s", contact.pk)
        return False
    return True
