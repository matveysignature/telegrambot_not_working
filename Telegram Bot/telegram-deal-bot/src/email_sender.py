"""
Email sending via the Gmail API using OAuth 2.0.

We deliberately use the Gmail API (not SMTP with a stored password), with
the narrowest possible scope: `gmail.send`. This scope allows sending mail
as the authorized account but does NOT allow reading the mailbox, contacts,
or anything else.

OAuth credentials:
- `client_secret.json` (downloaded from Google Cloud Console) describes the
  OAuth *app* - it is not your personal login. It is still a secret and
  must never be committed to Git.
- `gmail_token.json` is created locally the first time you authorize the
  app in your browser. It stores a refresh token for YOUR Google account.
  Also never commit this to Git.

This module never receives or stores your Gmail password - the whole point
of OAuth is that we never see it.
"""

from __future__ import annotations

import base64
import logging
import mimetypes
from dataclasses import dataclass, field
from email.message import EmailMessage
from pathlib import Path
from typing import Optional, Sequence

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

logger = logging.getLogger(__name__)

# Minimum scope necessary to send email. Does not allow reading mail.
GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"


class EmailSendError(RuntimeError):
    pass


@dataclass
class Attachment:
    file_path: Path
    display_filename: str
    mime_type: Optional[str] = None


def load_gmail_credentials(client_secret_file: Path, token_file: Path) -> Credentials:
    """Loads cached OAuth credentials, refreshing or running the browser
    consent flow only if necessary.

    This function will open a browser window the very first time it runs
    (or whenever the stored token is missing/invalid) so the account owner
    can grant the `gmail.send` permission. After that, the refresh token is
    cached locally in `token_file` and no further browser interaction is
    needed unless access is revoked.
    """
    creds: Optional[Credentials] = None

    if token_file.exists():
        creds = Credentials.from_authorized_user_file(str(token_file), [GMAIL_SEND_SCOPE])

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            _save_credentials(creds, token_file)
            return creds
        except Exception as exc:  # noqa: BLE001 - refresh can fail in many ways
            logger.warning("Gmail token refresh failed, will re-authorize: %s", exc)

    if not client_secret_file.exists():
        raise EmailSendError(
            f"Gmail OAuth client secret file not found at {client_secret_file}. "
            "Download it from Google Cloud Console (OAuth client for a Desktop "
            "app) and place it there. See README.md for exact steps."
        )

    flow = InstalledAppFlow.from_client_secrets_file(
        str(client_secret_file), [GMAIL_SEND_SCOPE]
    )
    # Opens a local browser window for the account owner to grant consent.
    creds = flow.run_local_server(port=0)
    _save_credentials(creds, token_file)
    return creds


def _save_credentials(creds: Credentials, token_file: Path) -> None:
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token_file.write_text(creds.to_json(), encoding="utf-8")
    try:
        token_file.chmod(0o600)
    except OSError:
        pass  # Best-effort on platforms that don't support POSIX permissions.


class GmailSender:
    def __init__(self, credentials: Credentials, sender_email: Optional[str] = None) -> None:
        self._service = build("gmail", "v1", credentials=credentials, cache_discovery=False)
        self._sender_email = sender_email

    def send_email(
        self,
        to_address: str,
        subject: str,
        body_text: str,
        attachments: Sequence[Attachment] = (),
    ) -> str:
        """Sends an email and returns the Gmail API message ID.

        Raises EmailSendError on failure. Never logs the email body.
        """
        message = EmailMessage()
        message["To"] = to_address
        message["Subject"] = subject
        if self._sender_email:
            message["From"] = self._sender_email
        message.set_content(body_text)

        for attachment in attachments:
            self._attach_file(message, attachment)

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")

        try:
            result = (
                self._service.users()
                .messages()
                .send(userId="me", body={"raw": raw})
                .execute()
            )
        except HttpError as exc:
            # Do not include message body/attachments in the error - only
            # the HTTP status, which is safe operational information.
            raise EmailSendError(f"Gmail API send failed (HTTP {exc.status_code})") from exc

        message_id = result.get("id", "unknown")
        logger.info("Email sent successfully (gmail_message_id=%s)", message_id)
        return message_id

    @staticmethod
    def _attach_file(message: EmailMessage, attachment: Attachment) -> None:
        mime_type = attachment.mime_type or mimetypes.guess_type(attachment.display_filename)[0]
        if mime_type:
            maintype, _, subtype = mime_type.partition("/")
        else:
            maintype, subtype = "application", "octet-stream"

        data = attachment.file_path.read_bytes()
        message.add_attachment(
            data,
            maintype=maintype,
            subtype=subtype or "octet-stream",
            filename=attachment.display_filename,
        )
