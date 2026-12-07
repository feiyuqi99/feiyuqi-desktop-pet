from __future__ import annotations

import json
import logging
import math
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .care import CareState
from .outfits import available_ids
from .sizes import DEFAULT_PET_SIZE, pet_size_kind

BASE_DIR = Path(__file__).resolve().parent.parent
_PORTABLE_DATA_DIR = BASE_DIR / "data"


def _writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write-test"
        probe.write_text("", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def _migrate_data(source: Path, target: Path) -> None:
    """便携目录不可写时，把已有配置/记忆复制到用户数据目录。"""
    import shutil

    for name in ("config.json", "memory.json"):
        old = source / name
        new = target / name
        if old.is_file() and not new.exists():
            try:
                shutil.copy2(old, new)
            except OSError:
                logging.warning("data migration failed: %s -> %s", old, new)


def _resolve_data_dir() -> Path:
    override = os.environ.get("CLAUDE_PET_DATA_DIR") or os.environ.get(
        "PET_DATA_DIR"
    )
    if override:
        return Path(override).expanduser()
    if _writable_dir(_PORTABLE_DATA_DIR):
        return _PORTABLE_DATA_DIR
    local = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
    if local:
        fallback = Path(local) / "ClaudePet"
        if _writable_dir(fallback):
            _migrate_data(_PORTABLE_DATA_DIR, fallback)
            return fallback
    return _PORTABLE_DATA_DIR


DATA_DIR = _resolve_data_dir()
CONFIG_PATH = DATA_DIR / "config.json"
MEMORY_PATH = DATA_DIR / "memory.json"
LOG_PATH = DATA_DIR / "pet.log"

OUTFITS = available_ids()
CHATTINESS = ("quiet", "normal", "chatty")


class StorageUnavailable(OSError):
    """文件存在，但这次读不出来（被占用、权限不足、IO 错误）。

    必须与"内容损坏"区分开：损坏可以备份后回退默认值，读不出来时若同样
    回退默认值，随后 60 秒一次的自动保存就会拿默认值覆盖真实文件。调用方
    应保留内存中的当前状态，并跳过本次写盘。
    """


@dataclass
class Settings:
    sit_reminder: bool = True
    hourly_chime: bool = True
    always_on_top: bool = True
    perception: bool = True
    chattiness: str = "normal"
    throwable: bool = True
    music: bool = True
    autostart: bool = False
    care_greet: bool = True
    care_eyes: bool = True
    care_water: bool = True
    care_meal: bool = True
    pet_size: str = DEFAULT_PET_SIZE


@dataclass
class Pomodoro:
    phase: str = "idle"
    ends_at: float | None = None


@dataclass
class Config:
    version: int = 1
    x: int | None = None
    y: int | None = None
    home_x: int | None = None
    home_y: int | None = None
    outfit: str = "maid"
    mood: int = 70
    mood_updated_at: float = field(default_factory=time.time)
    quiet_until: float = 0.0
    settings: Settings = field(default_factory=Settings)
    pomodoro: Pomodoro = field(default_factory=Pomodoro)
    care: CareState = field(default_factory=CareState)


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        last_error: OSError | None = None
        for attempt in range(4):
            try:
                os.replace(temp, path)
                return
            except PermissionError as error:
                last_error = error
                time.sleep(0.08 * (attempt + 1))
        raise last_error  # type: ignore[misc]
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def backup_corrupt(path: Path) -> Path | None:
    """把损坏文件改名留档，返回新路径；失败时返回 None。

    文件名带时间戳，同一秒内连续损坏会追加序号，绝不覆盖既有备份。
    """
    if not path.exists():
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target: Path | None = None
    for attempt in range(100):
        suffix = "" if attempt == 0 else f"-{attempt}"
        candidate = path.with_name(f"{path.stem}.bad-{stamp}{suffix}{path.suffix}")
        if not candidate.exists():
            target = candidate
            break
    if target is None:
        logging.warning("corrupt backup skipped (too many backups): %s", path)
        return None
    try:
        os.replace(path, target)
    except OSError:
        logging.warning("corrupt backup failed: %s", path, exc_info=True)
        return None
    return target


def _clamp(value: int, low: int = 0, high: int = 100) -> int:
    return max(low, min(high, value))


def _finite_float(value: Any) -> float | None:
    """只接受有限数值；bool、字符串、NaN、inf 一律返回 None。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _coerce_bool(value: Any, default: bool) -> bool:
    """只把明确的真假值转成 bool，其余（含 "false" 之外的乱写）保留默认值。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "1"):
            return True
        if lowered in ("false", "0"):
            return False
    return default


_BOOL_SETTINGS = (
    "sit_reminder",
    "hourly_chime",
    "always_on_top",
    "perception",
    "throwable",
    "music",
    "autostart",
    "care_greet",
    "care_eyes",
    "care_water",
    "care_meal",
)


def _load_settings(raw: Any) -> Settings:
    settings = Settings()
    if isinstance(raw, dict):
        for key in _BOOL_SETTINGS:
            if key in raw:
                setattr(settings, key, _coerce_bool(raw[key], getattr(settings, key)))
        if raw.get("chattiness") in CHATTINESS:
            settings.chattiness = raw["chattiness"]
        if "pet_size" in raw:
            settings.pet_size = pet_size_kind(raw["pet_size"])
    return settings


def _load_care(raw: Any) -> CareState:
    state = CareState()
    if isinstance(raw, dict):
        day = raw.get("day")
        if isinstance(day, str):
            state.day = day
        for key in ("greeted", "meals"):
            values = raw.get(key)
            if isinstance(values, list):
                setattr(state, key, [value for value in values if isinstance(value, str)])
        for key in ("next_eye_at", "next_water_at"):
            value = _finite_float(raw.get(key))
            if value is not None and value >= 0:
                setattr(state, key, value)
    return state


def _load_pomodoro(raw: Any) -> Pomodoro:
    pomodoro = Pomodoro()
    if isinstance(raw, dict):
        phase = raw.get("phase", "idle")
        if phase in ("idle", "focus", "break"):
            pomodoro.phase = phase
        ends_at = _finite_float(raw.get("ends_at"))
        pomodoro.ends_at = ends_at if ends_at is not None and ends_at > 0 else None
    if pomodoro.phase == "idle":
        pomodoro.ends_at = None
    return pomodoro


def load_config(path: Path = CONFIG_PATH) -> Config:
    config = Config()
    if not path.exists():
        return config
    try:
        with path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except FileNotFoundError:
        return config
    except OSError as error:
        raise StorageUnavailable(str(path)) from error
    except (UnicodeDecodeError, json.JSONDecodeError):
        if backup_corrupt(path) is None:
            raise StorageUnavailable(str(path))
        return config
    if not isinstance(raw, dict):
        if backup_corrupt(path) is None:
            raise StorageUnavailable(str(path))
        return config

    coordinate = raw.get("x")
    if isinstance(coordinate, int) and not isinstance(coordinate, bool):
        config.x = coordinate
    coordinate = raw.get("y")
    if isinstance(coordinate, int) and not isinstance(coordinate, bool):
        config.y = coordinate
    coordinate = raw.get("home_x")
    if isinstance(coordinate, int) and not isinstance(coordinate, bool):
        config.home_x = coordinate
    coordinate = raw.get("home_y")
    if isinstance(coordinate, int) and not isinstance(coordinate, bool):
        config.home_y = coordinate
    if raw.get("outfit") in OUTFITS:
        config.outfit = raw["outfit"]
    mood = _finite_float(raw.get("mood"))
    if mood is not None:
        config.mood = _clamp(int(mood))
    updated_at = _finite_float(raw.get("mood_updated_at"))
    if updated_at is not None and updated_at >= 0:
        config.mood_updated_at = updated_at
    quiet_until = _finite_float(raw.get("quiet_until"))
    if quiet_until is not None and quiet_until >= 0:
        config.quiet_until = quiet_until
    version = raw.get("version")
    if isinstance(version, int) and not isinstance(version, bool) and version >= 1:
        config.version = version
    config.settings = _load_settings(raw.get("settings"))
    config.pomodoro = _load_pomodoro(raw.get("pomodoro"))
    config.care = _load_care(raw.get("care"))
    return config


def save_config(config: Config, path: Path = CONFIG_PATH) -> None:
    atomic_write_json(path, asdict(config))
