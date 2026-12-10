import json
from pathlib import Path

from src.dedup import DuplicateTracker


def test_new_update_is_not_duplicate(tmp_path: Path):
    tracker = DuplicateTracker(tmp_path / "state.json")
    assert tracker.is_duplicate(42) is False


def test_marked_update_is_detected_as_duplicate(tmp_path: Path):
    tracker = DuplicateTracker(tmp_path / "state.json")
    tracker.mark_processed(42)
    assert tracker.is_duplicate(42) is True


def test_state_persists_across_instances(tmp_path: Path):
    state_file = tmp_path / "state.json"
    tracker1 = DuplicateTracker(state_file)
    tracker1.mark_processed(1)
    tracker1.mark_processed(2)

    tracker2 = DuplicateTracker(state_file)
    assert tracker2.is_duplicate(1) is True
    assert tracker2.is_duplicate(2) is True
    assert tracker2.is_duplicate(3) is False


def test_state_file_never_contains_message_content(tmp_path: Path):
    state_file = tmp_path / "state.json"
    tracker = DuplicateTracker(state_file)
    tracker.mark_processed(99)

    raw = json.loads(state_file.read_text())
    assert raw == {"processed_update_ids": [99]}


def test_max_remembered_ids_is_capped(tmp_path: Path):
    tracker = DuplicateTracker(tmp_path / "state.json", max_remembered=3)
    for update_id in [1, 2, 3, 4]:
        tracker.mark_processed(update_id)

    # Oldest (1) should have been evicted.
    assert tracker.is_duplicate(1) is False
    assert tracker.is_duplicate(4) is True


def test_corrupt_state_file_does_not_crash(tmp_path: Path):
    state_file = tmp_path / "state.json"
    state_file.write_text("not valid json{{{")
    tracker = DuplicateTracker(state_file)
    assert tracker.is_duplicate(1) is False
