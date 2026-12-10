from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.auth import Authorizer
from src.bot import UNAUTHORIZED_MESSAGE, DealIntakeBot
from src.dedup import DuplicateTracker
from src.email_sender import EmailSendError

AUTHORIZED_ID = 111
UNAUTHORIZED_ID = 999


def make_bot(tmp_path: Path, gmail_sender=None, max_size_bytes: int = 1024 * 1024) -> DealIntakeBot:
    authorizer = Authorizer(frozenset({AUTHORIZED_ID}))
    dedup_tracker = DuplicateTracker(tmp_path / "state.json")
    if gmail_sender is None:
        gmail_sender = MagicMock()
        gmail_sender.send_email = MagicMock(return_value="msg-id-1")
    return DealIntakeBot(
        authorizer=authorizer,
        dedup_tracker=dedup_tracker,
        gmail_sender=gmail_sender,
        destination_email="dest@example.com",
        temp_dir=tmp_path / "downloads",
        max_attachment_size_bytes=max_size_bytes,
    )


def make_update(
    user_id: int,
    update_id: int = 1,
    text: str | None = None,
    forward_date=None,
    forward_from=None,
    document=None,
    photo=None,
    caption: str | None = None,
):
    update = MagicMock()
    update.update_id = update_id
    update.effective_user.id = user_id

    message = MagicMock()
    message.text = text
    message.caption = caption
    message.forward_date = forward_date
    message.forward_from = forward_from
    message.forward_origin = None
    message.forward_from_chat = None
    message.document = document
    message.photo = photo or []
    message.reply_text = AsyncMock()

    update.effective_message = message
    return update


class DummyContext:
    pass


# ---- authorization ------------------------------------------------------


@pytest.mark.asyncio
async def test_authorized_user_text_message_is_processed(tmp_path: Path):
    bot = make_bot(tmp_path)
    update = make_update(AUTHORIZED_ID, text="New company, raising 3m")

    await bot.handle_text_message(update, DummyContext())

    bot._gmail_sender.send_email.assert_called_once()
    update.effective_message.reply_text.assert_not_called()


@pytest.mark.asyncio
async def test_unauthorized_user_text_message_is_rejected(tmp_path: Path):
    bot = make_bot(tmp_path)
    update = make_update(UNAUTHORIZED_ID, text="Trying to sneak a deal in")

    await bot.handle_text_message(update, DummyContext())

    bot._gmail_sender.send_email.assert_not_called()
    update.effective_message.reply_text.assert_called_once_with(UNAUTHORIZED_MESSAGE)


# ---- text / forwarded messages ------------------------------------------


@pytest.mark.asyncio
async def test_normal_text_message_uses_new_message_subject(tmp_path: Path):
    bot = make_bot(tmp_path)
    update = make_update(AUTHORIZED_ID, text="Hello")

    await bot.handle_text_message(update, DummyContext())

    _, kwargs = bot._gmail_sender.send_email.call_args
    assert kwargs["subject"] == "[Telegram Deal Intake] New Message"


@pytest.mark.asyncio
async def test_forwarded_text_message_uses_forwarded_subject(tmp_path: Path):
    bot = make_bot(tmp_path)
    update = make_update(AUTHORIZED_ID, text="Forwarded deal info", forward_date=123456789)

    await bot.handle_text_message(update, DummyContext())

    _, kwargs = bot._gmail_sender.send_email.call_args
    assert kwargs["subject"] == "[Telegram Deal Intake] Forwarded Message"


# ---- duplicate handling --------------------------------------------------


@pytest.mark.asyncio
async def test_duplicate_update_is_only_processed_once(tmp_path: Path):
    bot = make_bot(tmp_path)
    update = make_update(AUTHORIZED_ID, update_id=42, text="Deal one")

    await bot.handle_text_message(update, DummyContext())
    await bot.handle_text_message(update, DummyContext())

    assert bot._gmail_sender.send_email.call_count == 1


# ---- attachments: documents ----------------------------------------------


def make_document_mock(file_name="deck.pdf", file_size=1000):
    document = MagicMock()
    document.file_name = file_name
    document.file_size = file_size

    tg_file = MagicMock()

    async def _download_to_drive(custom_path):
        Path(custom_path).write_bytes(b"%PDF-1.4 fake pdf bytes")

    tg_file.download_to_drive = AsyncMock(side_effect=_download_to_drive)

    async def _get_file():
        return tg_file

    document.get_file = AsyncMock(side_effect=_get_file)
    return document


@pytest.mark.asyncio
async def test_pdf_attachment_is_emailed_and_cleaned_up(tmp_path: Path):
    bot = make_bot(tmp_path)
    document = make_document_mock()
    update = make_update(AUTHORIZED_ID, document=document, caption="Pitch deck for Acme")

    await bot.handle_document(update, DummyContext())

    bot._gmail_sender.send_email.assert_called_once()
    _, kwargs = bot._gmail_sender.send_email.call_args
    assert kwargs["subject"] == "[Telegram Deal Intake] Document Received"
    assert len(kwargs["attachments"]) == 1

    # temp download directory should be empty afterward (file deleted)
    downloads_dir = tmp_path / "downloads"
    assert list(downloads_dir.glob("*")) == []


@pytest.mark.asyncio
async def test_document_caption_is_included_in_email_body(tmp_path: Path):
    bot = make_bot(tmp_path)
    document = make_document_mock()
    update = make_update(AUTHORIZED_ID, document=document, caption="Series A, 3m raise")

    await bot.handle_document(update, DummyContext())

    _, kwargs = bot._gmail_sender.send_email.call_args
    assert "Series A, 3m raise" in kwargs["body_text"]


@pytest.mark.asyncio
async def test_oversized_document_is_rejected_before_download(tmp_path: Path):
    bot = make_bot(tmp_path, max_size_bytes=500)
    document = make_document_mock(file_size=10_000)
    update = make_update(AUTHORIZED_ID, document=document)

    await bot.handle_document(update, DummyContext())

    bot._gmail_sender.send_email.assert_not_called()
    update.effective_message.reply_text.assert_called_once()


@pytest.mark.asyncio
async def test_unauthorized_user_document_is_ignored(tmp_path: Path):
    bot = make_bot(tmp_path)
    document = make_document_mock()
    update = make_update(UNAUTHORIZED_ID, document=document)

    await bot.handle_document(update, DummyContext())

    bot._gmail_sender.send_email.assert_not_called()
    document.get_file.assert_not_called()


# ---- attachments: photos -------------------------------------------------


def make_photo_mock(file_size=2000):
    photo_size = MagicMock()
    photo_size.file_size = file_size

    tg_file = MagicMock()

    async def _download_to_drive(custom_path):
        Path(custom_path).write_bytes(b"\xff\xd8\xff fake jpeg bytes")

    tg_file.download_to_drive = AsyncMock(side_effect=_download_to_drive)

    async def _get_file():
        return tg_file

    photo_size.get_file = AsyncMock(side_effect=_get_file)
    return [photo_size]


@pytest.mark.asyncio
async def test_photo_is_emailed_with_caption(tmp_path: Path):
    bot = make_bot(tmp_path)
    photos = make_photo_mock()
    update = make_update(AUTHORIZED_ID, photo=photos, caption="Founder photo")

    await bot.handle_photo(update, DummyContext())

    bot._gmail_sender.send_email.assert_called_once()
    _, kwargs = bot._gmail_sender.send_email.call_args
    assert kwargs["subject"] == "[Telegram Deal Intake] Image Received"
    assert "Founder photo" in kwargs["body_text"]
    assert len(kwargs["attachments"]) == 1


@pytest.mark.asyncio
async def test_photo_temp_file_cleaned_up_after_send(tmp_path: Path):
    bot = make_bot(tmp_path)
    photos = make_photo_mock()
    update = make_update(AUTHORIZED_ID, photo=photos)

    await bot.handle_photo(update, DummyContext())

    downloads_dir = tmp_path / "downloads"
    assert list(downloads_dir.glob("*")) == []


# ---- failure handling -----------------------------------------------------


@pytest.mark.asyncio
async def test_email_failure_notifies_user_without_crashing(tmp_path: Path):
    gmail_sender = MagicMock()
    gmail_sender.send_email = MagicMock(side_effect=EmailSendError("Gmail API send failed (HTTP 500)"))
    bot = make_bot(tmp_path, gmail_sender=gmail_sender)
    update = make_update(AUTHORIZED_ID, text="Deal info")

    await bot.handle_text_message(update, DummyContext())

    update.effective_message.reply_text.assert_called_once()


@pytest.mark.asyncio
async def test_telegram_download_failure_cleans_up_and_notifies(tmp_path: Path):
    bot = make_bot(tmp_path)
    document = make_document_mock()
    document.get_file = AsyncMock(side_effect=RuntimeError("Telegram API unreachable"))
    update = make_update(AUTHORIZED_ID, document=document)

    await bot.handle_document(update, DummyContext())

    bot._gmail_sender.send_email.assert_not_called()
    update.effective_message.reply_text.assert_called_once()
    downloads_dir = tmp_path / "downloads"
    assert list(downloads_dir.glob("*")) == []
