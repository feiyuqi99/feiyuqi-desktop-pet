from __future__ import annotations

# noinspection PyPackageRequirements
import pytest

from pet.care import CareState
from pet.config import Config, Pomodoro, Settings, StorageUnavailable, load_config, save_config


def test_defaults_when_missing(tmp_path):
    config = load_config(tmp_path / "config.json")
    assert config.outfit == "maid"
    assert config.mood == 70
    assert config.settings.chattiness == "normal"
    assert config.settings.autostart is False
    assert config.settings.care_greet is True
    assert config.settings.care_eyes is True
    assert config.settings.care_water is True
    assert config.settings.care_meal is True
    assert config.care == CareState()


def test_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    config = Config(
        x=100,
        y=200,
        home_x=300,
        home_y=400,
        outfit="casual",
        mood=42,
        settings=Settings(
            chattiness="chatty",
            perception=False,
            throwable=False,
            music=False,
            autostart=True,
            care_greet=False,
            care_eyes=False,
        ),
        pomodoro=Pomodoro(phase="focus", ends_at=12345.0),
        care=CareState(
            day="2026-10-31",
            greeted=["morning", "noon"],
            meals=["breakfast"],
        ),
    )
    save_config(config, path)
    loaded = load_config(path)
    assert loaded.x == 100
    assert loaded.y == 200
    assert loaded.home_x == 300
    assert loaded.home_y == 400
    assert loaded.outfit == "casual"
    assert loaded.mood == 42
    assert loaded.settings.chattiness == "chatty"
    assert loaded.settings.perception is False
    assert loaded.settings.throwable is False
    assert loaded.settings.music is False
    assert loaded.settings.autostart is True
    assert loaded.settings.care_greet is False
    assert loaded.settings.care_eyes is False
    assert loaded.settings.care_water is True
    assert loaded.settings.care_meal is True
    assert loaded.pomodoro.phase == "focus"
    assert loaded.pomodoro.ends_at == 12345.0
    assert loaded.care == CareState(
        day="2026-10-31",
        greeted=["morning", "noon"],
        meals=["breakfast"],
    )


def test_bad_care_state_falls_back(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        '{"settings": {"care_greet": false, "care_water": true},'
        ' "care": {"day": 5, "greeted": "morning", "meals": ["lunch", 3]}}',
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.settings.care_greet is False
    assert config.settings.care_eyes is True
    assert config.settings.care_water is True
    assert config.care.day == ""
    assert config.care.greeted == []
    assert config.care.meals == ["lunch"]


def test_corrupt_config_falls_back(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("not json at all", encoding="utf-8")
    config = load_config(path)
    assert config.outfit == "maid"
    assert len(list(tmp_path.glob("config.bad-*.json"))) == 1


def test_corrupt_backups_never_overwrite(tmp_path):
    path = tmp_path / "config.json"
    for payload in ("{bad", "[1, 2]"):
        path.write_text(payload, encoding="utf-8")
        load_config(path)
    backups = list(tmp_path.glob("config.bad-*.json"))
    assert len(backups) == 2
    assert not path.exists()


def test_unreadable_config_raises_instead_of_overwriting(tmp_path):
    unreadable = tmp_path / "config.json"
    unreadable.mkdir()
    with pytest.raises(StorageUnavailable):
        load_config(unreadable)
    assert list(tmp_path.glob("config.bad-*.json")) == []


def test_failed_backup_blocks_default_overwrite(tmp_path, monkeypatch):
    import pet.config as config_module

    path = tmp_path / "config.json"
    path.write_text("{bad", encoding="utf-8")
    monkeypatch.setattr(config_module, "backup_corrupt", lambda target: None)
    with pytest.raises(StorageUnavailable):
        load_config(path)
    assert path.exists()


def test_string_booleans_are_not_truthy(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        '{"settings": {"music": "false", "perception": "0", "throwable": "yes"}}',
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.settings.music is False
    assert config.settings.perception is False
    assert config.settings.throwable is True


def test_nan_and_inf_are_ignored(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"mood": NaN, "quiet_until": Infinity, "mood_updated_at": -5}', encoding="utf-8")
    config = load_config(path)
    assert config.mood == 70
    assert config.quiet_until == 0.0
    assert config.mood_updated_at > 0


def test_invalid_values_are_clamped(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        '{"outfit": "banana", "mood": 999, "settings": {"chattiness": "loud"}, "pomodoro": {"phase": "focus"}}',
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.outfit == "maid"
    assert config.mood == 100
    assert config.settings.chattiness == "normal"
    assert config.pomodoro.ends_at is None
