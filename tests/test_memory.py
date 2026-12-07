from __future__ import annotations

import json
from datetime import datetime, timedelta

# noinspection PyPackageRequirements
import pytest

from pet.config import StorageUnavailable
from pet.memory import Memory, load_memory, save_memory


def test_touch_session_gap_and_days():
    memory = Memory()
    start = datetime(2026, 1, 1, 10, 0).timestamp()
    assert memory.is_new
    gap = memory.touch_session(start)
    assert gap == 0
    assert memory.first_seen == start
    assert memory.days_known == 1
    gap = memory.touch_session(start + 3600)
    assert gap == 3600
    assert memory.last_seen == start + 3600


def test_affection_clamp_and_relationship():
    memory = Memory()
    memory.bump_affection(20)
    assert memory.affection == 20
    assert memory.relationship == "familiar"
    memory.days_seen = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04", "2026-01-05"]
    memory.bump_affection(100)
    assert memory.affection == 100
    assert memory.relationship == "close"


def test_note_line_trims():
    memory = Memory()
    for index in range(20):
        memory.note_line("click", f"line-{index}")
    assert len(memory.last_lines["click"]) == 12
    assert memory.last_lines["click"][-1] == "line-19"


def test_events_cap_and_streak():
    memory = Memory()
    start = datetime(2026, 1, 1, 23, 30).timestamp()
    for index in range(25):
        memory.record_event("late_night", start + index)
    assert len(memory.events) == 20
    memory.late_night_days = ["2026-01-04", "2026-01-05", "2026-01-06"]
    assert memory.late_night_streak(datetime(2026, 1, 7, 1, 0).timestamp()) == 3
    assert memory.late_night_streak(datetime(2026, 1, 8, 1, 0).timestamp()) == 0


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "memory.json"
    memory = Memory(pet_name="小橘", user_name="阿远", affection=42)
    memory.touch_session(1_700_000_000)
    save_memory(memory, path)
    loaded = load_memory(path)
    assert loaded.pet_name == "小橘"
    assert loaded.user_name == "阿远"
    assert loaded.affection == 42
    assert loaded.first_seen == 1_700_000_000


def test_corrupt_memory_falls_back(tmp_path):
    path = tmp_path / "memory.json"
    path.write_text("{not json", encoding="utf-8")
    memory = load_memory(path)
    assert memory.pet_name == "小橘"
    assert len(list(tmp_path.glob("memory.bad-*.json"))) == 1


def test_unreadable_memory_raises_instead_of_returning_blank(tmp_path):
    unreadable = tmp_path / "memory.json"
    unreadable.mkdir()
    with pytest.raises(StorageUnavailable):
        load_memory(unreadable)


def test_failed_memory_backup_blocks_default_overwrite(tmp_path, monkeypatch):
    import pet.memory as memory_module

    path = tmp_path / "memory.json"
    path.write_text("{bad", encoding="utf-8")
    monkeypatch.setattr(memory_module, "backup_corrupt", lambda target: None)
    with pytest.raises(StorageUnavailable):
        load_memory(path)
    assert path.exists()


def test_hostile_memory_fields_are_sanitized(tmp_path):
    path = tmp_path / "memory.json"
    path.write_text(
        json.dumps(
            {
                "pet_name": None,
                "user_name": 7,
                "first_seen": float("inf"),
                "affection": 999,
                "days_seen": ["2026-01-01", "bad", "2026-01-01", 5],
                "events": [
                    "oops",
                    {"at": "nope", "kind": "click"},
                    {"at": "2026-01-02T10:00:00", "kind": "click", "note": 3},
                ],
                "last_lines": {"click": "line", "nav": [1, "line-1"]},
                "active_hours": {"7": 3, "99": 1, "x": 2},
                "last_activity": 3,
            }
        ),
        encoding="utf-8",
    )
    memory = load_memory(path)
    assert memory.pet_name == "小橘"
    assert memory.user_name == ""
    assert memory.first_seen == 0.0
    assert memory.affection == 100
    assert memory.days_seen == ["2026-01-01"]
    assert memory.events == [{"at": "2026-01-02T10:00:00", "kind": "click", "note": ""}]
    assert memory.last_lines == {"nav": ["line-1"]}
    assert memory.active_hours == {"7": 3}
    assert memory.last_activity == "other"
    assert memory.has_event("click", 30, datetime(2026, 1, 2, 12, 0).timestamp())
    memory.record_event("click", 1_700_000_000)
    memory.note_line("click", "line-2")
    assert memory.last_lines["click"] == ["line-2"]


def test_days_known_keeps_counting_after_recent_list_trims():
    memory = Memory()
    start = datetime(2026, 1, 1, 10, 0)
    for offset in range(450):
        memory.touch_session((start + timedelta(days=offset)).timestamp())
    assert len(memory.days_seen) == 400
    assert memory.days_known == 450


def test_roll_adds_a_new_day_during_a_long_session():
    memory = Memory()
    start = datetime(2026, 1, 1, 23, 50).timestamp()
    memory.touch_session(start)
    memory.roll(start + 20 * 60)
    assert memory.days_known == 2
    assert memory.last_seen == start + 20 * 60


def test_once_survives_event_log_trimming(tmp_path):
    memory = Memory()
    start = datetime(2026, 1, 1, 10, 0).timestamp()
    memory.mark_once("name_asked", start)
    for index in range(25):
        memory.record_event("daily", start + index)
    assert not memory.has_event("name_asked", 3650, start + 60)
    assert memory.has_once("name_asked", 3650, start + 60)

    path = tmp_path / "memory.json"
    save_memory(memory, path)
    assert load_memory(path).has_once("name_asked", 3650, start + 60)
