"""
Authorization: a strict allowlist of Telegram numeric user IDs.

This is intentionally the simplest possible check. Keeping it isolated in
its own module makes it easy to audit: this is the ONLY place that decides
whether a Telegram user is allowed to trigger the email workflow.
"""

from __future__ import annotations


class Authorizer:
    def __init__(self, authorized_user_ids: frozenset[int]) -> None:
        self._authorized_user_ids = authorized_user_ids

    def is_authorized(self, telegram_user_id: int) -> bool:
        return telegram_user_id in self._authorized_user_ids
