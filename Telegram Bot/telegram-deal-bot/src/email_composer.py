"""
Builds email subject lines and bodies for each Telegram message type.

Kept separate from Telegram-specific and email-sending code so the exact
wording/format can be reviewed and tested in isolation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class ComposedEmail:
    subject: str
    body: str


def compose_text_message(message_text: str) -> ComposedEmail:
    return ComposedEmail(
        subject="[Telegram Deal Intake] New Message",
        body=f"Received from Telegram:\n{message_text}",
    )


def compose_forwarded_message(message_text: str, original_sender_name: Optional[str]) -> ComposedEmail:
    header = "Forwarded message received from Telegram:"
    if original_sender_name:
        header += f"\nOriginally forwarded from: {original_sender_name}"
    return ComposedEmail(
        subject="[Telegram Deal Intake] Forwarded Message",
        body=f"{header}\n\n{message_text}",
    )


def compose_document_message(caption: Optional[str]) -> ComposedEmail:
    body = "A document was received through Telegram."
    body += f"\n\nOriginal message/caption:\n{caption}" if caption else "\n\nOriginal message/caption:\n(none)"
    return ComposedEmail(
        subject="[Telegram Deal Intake] Document Received",
        body=body,
    )


def compose_image_message(caption: Optional[str]) -> ComposedEmail:
    body = "An image was received through Telegram."
    body += f"\n\nCaption:\n{caption}" if caption else "\n\nCaption:\n(none)"
    return ComposedEmail(
        subject="[Telegram Deal Intake] Image Received",
        body=body,
    )
