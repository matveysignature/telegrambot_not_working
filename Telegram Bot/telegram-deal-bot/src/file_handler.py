"""
Secure temporary file handling for Telegram attachments.

Responsibilities:
- Create a private temporary directory for downloads.
- Generate safe, collision-free local filenames (never trust the filename
  Telegram reports - it could contain path traversal sequences or be
  otherwise unsafe).
- Enforce a configurable maximum file size.
- Guarantee cleanup of temporary files, even on error, via a context
  manager.

Nothing here permanently stores attachment content: files are written to
disk only for the brief window between downloading from Telegram and
attaching to the outgoing email, then deleted.
"""

from __future__ import annotations

import logging
import os
import re
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

logger = logging.getLogger(__name__)


class FileTooLargeError(RuntimeError):
    pass


class InvalidFileError(RuntimeError):
    pass


_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9._-]")


def sanitize_filename(original_name: Optional[str], fallback_extension: str = "") -> str:
    """Builds a safe filename with no path components.

    We never reuse the original name as-is (defense against path traversal
    and unsafe characters); instead we extract only a safe extension and a
    safe "stem" and prefix with a random UUID to avoid collisions.
    """
    stem = "attachment"
    extension = fallback_extension

    if original_name:
        # Strip any directory components entirely - only the base name matters.
        base = os.path.basename(original_name)
        name_part, _, ext_part = base.rpartition(".")
        if ext_part and name_part:
            extension = ext_part
            stem = name_part
        elif base:
            stem = base

    stem = _UNSAFE_CHARS.sub("_", stem)[:60] or "attachment"
    extension = _UNSAFE_CHARS.sub("", extension)[:10]

    unique = uuid.uuid4().hex[:12]
    if extension:
        return f"{unique}_{stem}.{extension}"
    return f"{unique}_{stem}"


def ensure_within_directory(path: Path, directory: Path) -> Path:
    """Raises InvalidFileError if `path` would resolve outside `directory`."""
    resolved_dir = directory.resolve()
    resolved_path = (directory / path.name).resolve()
    if resolved_dir not in resolved_path.parents and resolved_path != resolved_dir:
        raise InvalidFileError("Refusing to write file outside the temp directory")
    return resolved_path


@contextmanager
def temporary_download_path(
    temp_dir: Path,
    original_name: Optional[str],
    fallback_extension: str = "",
) -> Iterator[Path]:
    """Yields a safe path to download a file into, and deletes it afterward.

    Deletion happens in a `finally` block, so the temp file is removed even
    if an exception occurs while the caller is downloading or emailing it.
    """
    temp_dir.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_filename(original_name, fallback_extension)
    target_path = ensure_within_directory(Path(safe_name), temp_dir)

    try:
        yield target_path
    finally:
        try:
            if target_path.exists():
                target_path.unlink()
                logger.info("Temporary file deleted")
        except OSError as exc:
            logger.warning("Failed to delete temporary file: %s", exc)


def validate_file_size(size_bytes: Optional[int], max_size_bytes: int) -> None:
    if size_bytes is None:
        # Telegram didn't report a size up front; we still enforce the
        # limit after download by checking the file on disk (see
        # validate_downloaded_file), so this is not fatal on its own.
        return
    if size_bytes > max_size_bytes:
        raise FileTooLargeError(
            f"File size {size_bytes} bytes exceeds maximum allowed "
            f"{max_size_bytes} bytes"
        )


def validate_downloaded_file(path: Path, max_size_bytes: int) -> None:
    """Sanity-checks a file after it has been downloaded to disk."""
    if not path.exists() or not path.is_file():
        raise InvalidFileError("Downloaded file is missing or not a regular file")

    actual_size = path.stat().st_size
    if actual_size == 0:
        raise InvalidFileError("Downloaded file is empty")
    if actual_size > max_size_bytes:
        raise FileTooLargeError(
            f"Downloaded file size {actual_size} bytes exceeds maximum allowed "
            f"{max_size_bytes} bytes"
        )
