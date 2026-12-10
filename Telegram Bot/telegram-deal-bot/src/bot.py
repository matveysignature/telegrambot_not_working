"""
Telegram bot handlers.

This module wires together:
- src.auth (allowlist check)
- src.dedup (duplicate update protection)
- src.file_handler (secure temp file download/cleanup)
- src.email_composer (subject/body text per message type)
- src.email_sender (Gmail API sending)

Design notes:
- Every handler re-checks authorization; unauthorized users never reach the
  email-sending code path.
- We only ever log operational facts (e.g. "text message processed"), never
  message text, captions, or file contents.
- Every attachment download uses a `finally`-guaranteed cleanup via
  `file_handler.temporary_download_path`.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from telegram import Update
from telegram.ext import ContextTypes

from . import email_composer
from .auth import Authorizer
from .dedup import DuplicateTracker
from .email_sender import Attachment, EmailSendError, GmailSender
from .file_handler import (
    FileTooLargeError,
    InvalidFileError,
    temporary_download_path,
    validate_downloaded_file,
    validate_file_size,
)

logger = logging.getLogger(__name__)

UNAUTHORIZED_MESSAGE = "You are not authorized to use this bot."


class DealIntakeBot:
    def __init__(
        self,
        authorizer: Authorizer,
        dedup_tracker: DuplicateTracker,
        gmail_sender: GmailSender,
        destination_email: str,
        temp_dir: Path,
        max_attachment_size_bytes: int,
    ) -> None:
        self._authorizer = authorizer
        self._dedup_tracker = dedup_tracker
        self._gmail_sender = gmail_sender
        self._destination_email = destination_email
        self._temp_dir = temp_dir
        self._max_attachment_size_bytes = max_attachment_size_bytes

    # ---- helpers -----------------------------------------------------

    def _is_authorized_update(self, update: Update) -> bool:
        if update.effective_user is None:
            return False
        return self._authorizer.is_authorized(update.effective_user.id)

    def _is_duplicate(self, update: Update) -> bool:
        return self._dedup_tracker.is_duplicate(update.update_id)

    def _mark_processed(self, update: Update) -> None:
        self._dedup_tracker.mark_processed(update.update_id)

    @staticmethod
    def _is_forwarded(update: Update) -> bool:
        message = update.effective_message
        if message is None:
            return False
        # Newer python-telegram-bot/Bot API versions expose `forward_origin`;
        # older ones expose `forward_date`. Check both for compatibility.
        return bool(getattr(message, "forward_origin", None) or getattr(message, "forward_date", None))

    @staticmethod
    def _forwarded_sender_name(update: Update) -> Optional[str]:
        message = update.effective_message
        if message is None:
            return None
        origin = getattr(message, "forward_origin", None)
        if origin is not None:
            sender_user = getattr(origin, "sender_user", None)
            if sender_user is not None:
                return sender_user.full_name
            sender_chat = getattr(origin, "sender_chat", None)
            if sender_chat is not None:
                return getattr(sender_chat, "title", None)
            return getattr(origin, "sender_user_name", None)
        forward_from = getattr(message, "forward_from", None)
        if forward_from is not None:
            return forward_from.full_name
        forward_from_chat = getattr(message, "forward_from_chat", None)
        if forward_from_chat is not None:
            return getattr(forward_from_chat, "title", None)
        return None

    def _send_email_safely(
        self,
        subject: str,
        body: str,
        attachments: list[Attachment] | None = None,
    ) -> bool:
        try:
            self._gmail_sender.send_email(
                to_address=self._destination_email,
                subject=subject,
                body_text=body,
                attachments=attachments or [],
            )
            return True
        except EmailSendError as exc:
            logger.error("Failed to send email: %s", exc)
            return False

    # ---- command handlers ---------------------------------------------

    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_authorized_update(update):
            await update.effective_message.reply_text(UNAUTHORIZED_MESSAGE)
            logger.info("Unauthorized /start attempt")
            return
        await update.effective_message.reply_text(
            "Send me a deal message, pitch deck, or other file and I will email it automatically."
        )
        logger.info("Handled /start for authorized user")

    async def myid_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        if user is None:
            return
        # Intentionally available to everyone (authorized or not) so the
        # owner can discover their own ID before being added to the
        # allowlist. We do not store or forward this value anywhere.
        await update.effective_message.reply_text(f"Your Telegram user ID is: {user.id}")
        logger.info("Handled /myid request")

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_authorized_update(update):
            await update.effective_message.reply_text(UNAUTHORIZED_MESSAGE)
            logger.info("Unauthorized /help attempt")
            return
        await update.effective_message.reply_text(
            "How to use this bot:\n"
            "- Send any text message and it will be emailed automatically.\n"
            "- Forward a message and it will be emailed with a note that it was forwarded.\n"
            "- Send a document/PDF or a photo, optionally with a caption, and it will be "
            "emailed with the file attached.\n"
            "- Use /myid to see your own Telegram numeric ID.\n"
            "Only approved users can use this bot."
        )
        logger.info("Handled /help for authorized user")

    # ---- message handlers ----------------------------------------------

    async def handle_text_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_authorized_update(update):
            await update.effective_message.reply_text(UNAUTHORIZED_MESSAGE)
            logger.info("Ignored text message from unauthorized user")
            return
        if self._is_duplicate(update):
            logger.info("Ignored duplicate update")
            return

        message_text = update.effective_message.text or ""

        if self._is_forwarded(update):
            composed = email_composer.compose_forwarded_message(
                message_text, self._forwarded_sender_name(update)
            )
        else:
            composed = email_composer.compose_text_message(message_text)

        sent = self._send_email_safely(composed.subject, composed.body)
        self._mark_processed(update)

        if sent:
            logger.info("Text message processed and emailed")
        else:
            await update.effective_message.reply_text(
                "Sorry, something went wrong sending that. Please try again shortly."
            )
            logger.error("Text message processing failed at email stage")

    async def handle_document(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._handle_attachment(update, context, kind="document")

    async def handle_photo(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._handle_attachment(update, context, kind="photo")

    async def _handle_attachment(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE, kind: str
    ) -> None:
        if not self._is_authorized_update(update):
            await update.effective_message.reply_text(UNAUTHORIZED_MESSAGE)
            logger.info("Ignored %s from unauthorized user", kind)
            return
        if self._is_duplicate(update):
            logger.info("Ignored duplicate update")
            return

        message = update.effective_message
        caption = message.caption

        if kind == "document":
            tg_file_obj = message.document
            original_filename = tg_file_obj.file_name
            reported_size = tg_file_obj.file_size
            composed = email_composer.compose_document_message(caption)
        else:
            tg_file_obj = message.photo[-1]  # largest resolution
            original_filename = None
            reported_size = tg_file_obj.file_size
            composed = email_composer.compose_image_message(caption)

        try:
            validate_file_size(reported_size, self._max_attachment_size_bytes)
        except FileTooLargeError as exc:
            logger.warning("Rejected oversized %s before download", kind)
            await message.reply_text(
                "That file is too large for this bot. Please send a smaller file."
            )
            return

        fallback_extension = "jpg" if kind == "photo" else ""

        try:
            with temporary_download_path(
                self._temp_dir, original_filename, fallback_extension
            ) as local_path:
                telegram_file = await tg_file_obj.get_file()
                await telegram_file.download_to_drive(custom_path=str(local_path))

                validate_downloaded_file(local_path, self._max_attachment_size_bytes)

                display_name = original_filename or local_path.name
                attachment = Attachment(file_path=local_path, display_filename=display_name)

                sent = self._send_email_safely(composed.subject, composed.body, [attachment])
        except (FileTooLargeError, InvalidFileError) as exc:
            logger.warning("Rejected invalid/oversized %s after download: %s", kind, type(exc).__name__)
            await message.reply_text(
                "That file could not be processed (it may be too large or invalid)."
            )
            return
        except Exception:
            logger.exception("Unexpected error while processing %s", kind)
            await message.reply_text(
                "Sorry, something went wrong processing that file. Please try again shortly."
            )
            return

        self._mark_processed(update)

        if sent:
            logger.info("%s processed and emailed with attachment", kind.capitalize())
        else:
            await message.reply_text(
                "Sorry, something went wrong sending that. Please try again shortly."
            )
            logger.error("%s processing failed at email stage", kind.capitalize())
