"""
Basic duplicate-update protection.

Telegram can occasionally redeliver the same update (e.g. after a network
hiccup during long polling). We keep a minimal local state file containing
ONLY Telegram update IDs (integers) that we have already processed -
never message content, never attachments.

The file is capped at a maximum number of remembered IDs (oldest dropped
first) so it cannot grow without bound.
"""

from __future__ import annotations

import json
import logging
import threading
from collections import deque
from pathlib import Path

logger = logging.getLogger(__name__)

MAX_REMEMBERED_IDS = 2000


class DuplicateTracker:
    """Tracks recently-seen Telegram update IDs to avoid double-processing."""

    def __init__(self, state_file: Path, max_remembered: int = MAX_REMEMBERED_IDS) -> None:
        self._state_file = state_file
        self._max_remembered = max_remembered
        self._lock = threading.Lock()
        self._seen: deque[int] = deque(maxlen=max_remembered)
        self._seen_set: set[int] = set()
        self._load()

    def _load(self) -> None:
        if not self._state_file.exists():
            return
        try:
            data = json.loads(self._state_file.read_text(encoding="utf-8"))
            ids = data.get("processed_update_ids", [])
            for update_id in ids[-self._max_remembered :]:
                if isinstance(update_id, int):
                    self._seen.append(update_id)
                    self._seen_set.add(update_id)
        except (json.JSONDecodeError, OSError) as exc:
            # Corrupt or unreadable state file should never crash the bot;
            # we just start with an empty dedup history.
            logger.warning("Could not read dedup state file, starting fresh: %s", exc)

    def _persist(self) -> None:
        self._state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._state_file.with_suffix(".tmp")
        try:
            tmp_path.write_text(
                json.dumps({"processed_update_ids": list(self._seen)}),
                encoding="utf-8",
            )
            tmp_path.replace(self._state_file)
        except OSError as exc:
            logger.warning("Could not persist dedup state file: %s", exc)

    def is_duplicate(self, update_id: int) -> bool:
        with self._lock:
            return update_id in self._seen_set

    def mark_processed(self, update_id: int) -> None:
        with self._lock:
            if update_id in self._seen_set:
                return
            if len(self._seen) == self._seen.maxlen:
                oldest = self._seen[0]
                self._seen_set.discard(oldest)
            self._seen.append(update_id)
            self._seen_set.add(update_id)
            self._persist()
