"""
Configuration loading and validation.

All secrets and settings come from environment variables (loaded from a
local .env file via python-dotenv). Nothing secret is ever hard-coded here.

If a required variable is missing, we fail fast with a clear error message
that does NOT include any secret values.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Load variables from a local .env file if present. This does not overwrite
# variables already set in the real environment.
load_dotenv()


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


def _get_required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(
            f"Missing required environment variable: {name}. "
            f"Set it in your local .env file (see .env.example)."
        )
    return value


def _get_optional(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _parse_user_ids(raw: str) -> frozenset[int]:
    ids: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            ids.add(int(part))
        except ValueError as exc:
            raise ConfigError(
                f"AUTHORIZED_TELEGRAM_USER_IDS contains a non-numeric value: {part!r}"
            ) from exc
    return frozenset(ids)


@dataclass(frozen=True)
class Config:
    telegram_bot_token: str
    authorized_user_ids: frozenset[int]
    destination_email: str
    gmail_client_secret_file: str
    gmail_token_file: str
    max_attachment_size_bytes: int
    temp_dir: Path
    dedup_state_file: Path
    log_level: str

    @staticmethod
    def load() -> "Config":
        telegram_bot_token = _get_required("TELEGRAM_BOT_TOKEN")

        raw_ids = _get_optional("AUTHORIZED_TELEGRAM_USER_IDS")
        authorized_user_ids = _parse_user_ids(raw_ids)
        if not authorized_user_ids:
            raise ConfigError(
                "AUTHORIZED_TELEGRAM_USER_IDS is empty. Add at least one Telegram "
                "numeric user ID before running the bot (use /myid to find yours "
                "first, then restart the bot after adding it)."
            )

        destination_email = _get_required("DESTINATION_EMAIL")

        gmail_client_secret_file = _get_optional(
            "GMAIL_CLIENT_SECRET_FILE", "credentials/client_secret.json"
        )
        gmail_token_file = _get_optional(
            "GMAIL_TOKEN_FILE", "credentials/gmail_token.json"
        )

        max_size_mb_raw = _get_optional("MAX_ATTACHMENT_SIZE_MB", "20")
        try:
            max_attachment_size_bytes = int(float(max_size_mb_raw) * 1024 * 1024)
        except ValueError as exc:
            raise ConfigError(
                f"MAX_ATTACHMENT_SIZE_MB must be a number, got {max_size_mb_raw!r}"
            ) from exc
        if max_attachment_size_bytes <= 0:
            raise ConfigError("MAX_ATTACHMENT_SIZE_MB must be greater than 0")

        temp_dir = Path(_get_optional("TEMP_DIR", "tmp_attachments")).resolve()

        dedup_state_file = Path(
            _get_optional("DEDUP_STATE_FILE", "state/processed_updates.json")
        ).resolve()

        log_level = _get_optional("LOG_LEVEL", "INFO").upper()

        return Config(
            telegram_bot_token=telegram_bot_token,
            authorized_user_ids=authorized_user_ids,
            destination_email=destination_email,
            gmail_client_secret_file=gmail_client_secret_file,
            gmail_token_file=gmail_token_file,
            max_attachment_size_bytes=max_attachment_size_bytes,
            temp_dir=temp_dir,
            dedup_state_file=dedup_state_file,
            log_level=log_level,
        )
