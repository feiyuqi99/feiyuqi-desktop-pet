from __future__ import annotations

import json
import threading

import pet.app as app_module
from pet.app import PetApp
from pet.config import Config
from pet.memory import Memory


class _Window:
    def __init__(self, x: int, y: int) -> None:
        self._x = x
        self._y = y

    def x(self) -> int:
        return self._x

    def y(self) -> int:
        return self._y


class _Companion:
    phase = "idle"
    ends_at = None


def _bare_app() -> PetApp:
    app = PetApp.__new__(PetApp)
    app._save_lock = threading.Lock()
    app.config = Config()
    app.memory = Memory()
    app.window = _Window(12, 34)
    app.companion = _Companion()
    return app


def test_blocked_snapshots_leave_files_untouched(tmp_path, monkeypatch):
    config_path = tmp_path / "config.json"
    memory_path = tmp_path / "memory.json"
    config_path.write_text('{"outfit": "casual"}', encoding="utf-8")
    memory_path.write_text('{"affection": 7}', encoding="utf-8")
    monkeypatch.setattr(app_module, "CONFIG_PATH", config_path)
    monkeypatch.setattr(app_module, "MEMORY_PATH", memory_path)

    app = _bare_app()
    app._writes_blocked = {"config", "memory"}
    app._save_state_sync()

    assert json.loads(config_path.read_text(encoding="utf-8")) == {"outfit": "casual"}
    assert json.loads(memory_path.read_text(encoding="utf-8")) == {"affection": 7}


def test_only_unreadable_file_skips_its_write(tmp_path, monkeypatch):
    config_path = tmp_path / "config.json"
    memory_path = tmp_path / "memory.json"
    memory_path.write_text('{"affection": 7}', encoding="utf-8")
    monkeypatch.setattr(app_module, "CONFIG_PATH", config_path)
    monkeypatch.setattr(app_module, "MEMORY_PATH", memory_path)

    app = _bare_app()
    app._writes_blocked = {"memory"}
    app._save_state_sync()

    written = json.loads(config_path.read_text(encoding="utf-8"))
    assert written["x"] == 12
    assert json.loads(memory_path.read_text(encoding="utf-8")) == {"affection": 7}
