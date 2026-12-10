from pathlib import Path

import pytest

from src.file_handler import (
    FileTooLargeError,
    InvalidFileError,
    sanitize_filename,
    temporary_download_path,
    validate_downloaded_file,
    validate_file_size,
)


def test_sanitize_filename_strips_path_traversal():
    name = sanitize_filename("../../etc/passwd")
    assert "/" not in name
    assert ".." not in name


def test_sanitize_filename_strips_unsafe_characters():
    name = sanitize_filename("weird;name`with$chars.pdf")
    assert name.endswith(".pdf")
    assert ";" not in name and "`" not in name and "$" not in name


def test_sanitize_filename_handles_missing_name():
    name = sanitize_filename(None, fallback_extension="jpg")
    assert name.endswith(".jpg")


def test_sanitize_filename_is_unique_each_call():
    name1 = sanitize_filename("deck.pdf")
    name2 = sanitize_filename("deck.pdf")
    assert name1 != name2


def test_validate_file_size_within_limit_passes():
    validate_file_size(1000, max_size_bytes=2000)  # should not raise


def test_validate_file_size_over_limit_raises():
    with pytest.raises(FileTooLargeError):
        validate_file_size(3000, max_size_bytes=2000)


def test_temporary_download_path_deletes_file_after_success(tmp_path: Path):
    with temporary_download_path(tmp_path, "deck.pdf") as path:
        path.write_bytes(b"fake pdf content")
        assert path.exists()
    assert not path.exists()


def test_temporary_download_path_deletes_file_even_on_error(tmp_path: Path):
    created_path = None
    with pytest.raises(RuntimeError):
        with temporary_download_path(tmp_path, "deck.pdf") as path:
            created_path = path
            path.write_bytes(b"fake pdf content")
            raise RuntimeError("simulated failure")
    assert created_path is not None
    assert not created_path.exists()


def test_temporary_download_path_stays_within_temp_dir(tmp_path: Path):
    with temporary_download_path(tmp_path, "../../evil.pdf") as path:
        assert path.parent == tmp_path.resolve()


def test_validate_downloaded_file_missing_raises(tmp_path: Path):
    with pytest.raises(InvalidFileError):
        validate_downloaded_file(tmp_path / "does_not_exist.pdf", max_size_bytes=1000)


def test_validate_downloaded_file_empty_raises(tmp_path: Path):
    empty_file = tmp_path / "empty.pdf"
    empty_file.write_bytes(b"")
    with pytest.raises(InvalidFileError):
        validate_downloaded_file(empty_file, max_size_bytes=1000)


def test_validate_downloaded_file_too_large_raises(tmp_path: Path):
    big_file = tmp_path / "big.pdf"
    big_file.write_bytes(b"x" * 2000)
    with pytest.raises(FileTooLargeError):
        validate_downloaded_file(big_file, max_size_bytes=1000)


def test_validate_downloaded_file_within_limit_passes(tmp_path: Path):
    ok_file = tmp_path / "ok.pdf"
    ok_file.write_bytes(b"x" * 500)
    validate_downloaded_file(ok_file, max_size_bytes=1000)  # should not raise
