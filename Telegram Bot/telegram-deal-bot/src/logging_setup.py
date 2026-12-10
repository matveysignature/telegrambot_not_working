"""
Logging configuration.

Rules enforced by convention throughout the codebase (see SECURITY_AUDIT.md):
- Never log the Telegram bot token.
- Never log Gmail/OAuth credentials or tokens.
- Never log message text, captions, or attachment contents.
- Log only operational events: "message received", "email sent",
  "unauthorized attempt", "error occurred", etc.

This module also installs a small logging Filter as a defense-in-depth
safety net that redacts any log record which happens to mention common
secret-like environment variable values, in case a bug elsewhere tries to
log something it shouldn't.
"""

from __future__ import annotations

import logging
import os
import sys


class SecretRedactionFilter(logging.Filter):
    """Redacts known secret values if they ever appear in a log message."""

    SECRET_ENV_VARS = (
        "TELEGRAM_BOT_TOKEN",
        "GMAIL_CLIENT_SECRET",
        "GOOGLE_CLIENT_SECRET",
    )

    def __init__(self) -> None:
        super().__init__()
        self._secrets = [
            value
            for name in self.SECRET_ENV_VARS
            if (value := os.environ.get(name, "").strip())
        ]

    def filter(self, record: logging.LogRecord) -> bool:
        if not self._secrets:
            return True
        try:
            msg = record.getMessage()
        except Exception:
            return True
        redacted = msg
        for secret in self._secrets:
            if secret and secret in redacted:
                redacted = redacted.replace(secret, "[REDACTED]")
        if redacted != msg:
            record.msg = redacted
            record.args = ()
        return True


def setup_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(level)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    handler.addFilter(SecretRedactionFilter())

    # Avoid duplicate handlers if setup_logging is called more than once.
    root.handlers.clear()
    root.addHandler(handler)

    # Quiet down noisy third-party libraries; they can be verbose and we
    # don't want library internals accidentally including update payloads.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("telegram").setLevel(logging.WARNING)
    logging.getLogger("googleapiclient").setLevel(logging.WARNING)
    logging.getLogger("google_auth_httplib2").setLevel(logging.WARNING)
