"""
Entry point: run with `python main.py`.

Starts the Telegram bot using long polling (no public webhook, no open
ports). Press Ctrl+C to stop it safely.

If this process is not running, the bot cannot receive or process any new
Telegram messages - Telegram will simply queue nothing and wait until the
bot polls again next time it starts.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
)

from src.auth import Authorizer
from src.bot import DealIntakeBot
from src.config import Config, ConfigError
from src.dedup import DuplicateTracker
from src.email_sender import GmailSender, load_gmail_credentials
from src.logging_setup import setup_logging

logger = logging.getLogger(__name__)


def build_application(config: Config) -> Application:
    authorizer = Authorizer(config.authorized_user_ids)
    dedup_tracker = DuplicateTracker(config.dedup_state_file)

    credentials = load_gmail_credentials(
        Path(config.gmail_client_secret_file), Path(config.gmail_token_file)
    )
    gmail_sender = GmailSender(credentials)

    deal_bot = DealIntakeBot(
        authorizer=authorizer,
        dedup_tracker=dedup_tracker,
        gmail_sender=gmail_sender,
        destination_email=config.destination_email,
        temp_dir=config.temp_dir,
        max_attachment_size_bytes=config.max_attachment_size_bytes,
    )

    application = Application.builder().token(config.telegram_bot_token).build()

    application.add_handler(CommandHandler("start", deal_bot.start_command))
    application.add_handler(CommandHandler("myid", deal_bot.myid_command))
    application.add_handler(CommandHandler("help", deal_bot.help_command))

    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, deal_bot.handle_text_message)
    )
    application.add_handler(MessageHandler(filters.Document.ALL, deal_bot.handle_document))
    application.add_handler(MessageHandler(filters.PHOTO, deal_bot.handle_photo))

    return application


def main() -> None:
    try:
        config = Config.load()
    except ConfigError as exc:
        # Config errors are safe to print in full: they describe *which*
        # variable is missing/invalid, never the value of any secret.
        print(f"Configuration error: {exc}", file=sys.stderr)
        sys.exit(1)

    setup_logging(config.log_level)
    logger.info("Starting Telegram Deal Intake Bot (long polling)")

    application = build_application(config)

    try:
        application.run_polling(allowed_updates=["message"])
    except KeyboardInterrupt:
        pass
    finally:
        logger.info("Bot stopped")


if __name__ == "__main__":
    main()
