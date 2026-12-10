from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from googleapiclient.errors import HttpError

from src.email_sender import Attachment, EmailSendError, GmailSender


def _mock_httperror(status: int) -> HttpError:
    resp = MagicMock()
    resp.status = status
    return HttpError(resp, b"error body")


@patch("src.email_sender.build")
def test_send_email_without_attachment_succeeds(mock_build):
    mock_service = MagicMock()
    mock_build.return_value = mock_service
    mock_service.users().messages().send().execute.return_value = {"id": "msg-123"}

    sender = GmailSender(credentials=MagicMock())
    message_id = sender.send_email(
        to_address="dest@example.com",
        subject="Test Subject",
        body_text="Test body",
    )

    assert message_id == "msg-123"
    mock_service.users().messages().send.assert_called()


@patch("src.email_sender.build")
def test_send_email_with_attachment_succeeds(mock_build, tmp_path: Path):
    mock_service = MagicMock()
    mock_build.return_value = mock_service
    mock_service.users().messages().send().execute.return_value = {"id": "msg-456"}

    attachment_path = tmp_path / "deck.pdf"
    attachment_path.write_bytes(b"%PDF-1.4 fake content")

    sender = GmailSender(credentials=MagicMock())
    attachment = Attachment(file_path=attachment_path, display_filename="deck.pdf")

    message_id = sender.send_email(
        to_address="dest@example.com",
        subject="Test Subject",
        body_text="Test body",
        attachments=[attachment],
    )

    assert message_id == "msg-456"


@patch("src.email_sender.build")
def test_send_email_failure_raises_email_send_error(mock_build):
    mock_service = MagicMock()
    mock_build.return_value = mock_service
    mock_service.users().messages().send().execute.side_effect = _mock_httperror(500)

    sender = GmailSender(credentials=MagicMock())

    with pytest.raises(EmailSendError):
        sender.send_email(
            to_address="dest@example.com",
            subject="Test Subject",
            body_text="Test body",
        )


@patch("src.email_sender.build")
def test_send_email_error_does_not_leak_body(mock_build):
    mock_service = MagicMock()
    mock_build.return_value = mock_service
    mock_service.users().messages().send().execute.side_effect = _mock_httperror(403)

    sender = GmailSender(credentials=MagicMock())

    with pytest.raises(EmailSendError) as exc_info:
        sender.send_email(
            to_address="dest@example.com",
            subject="Test Subject",
            body_text="SECRET_DEAL_BODY_CONTENT",
        )

    assert "SECRET_DEAL_BODY_CONTENT" not in str(exc_info.value)
