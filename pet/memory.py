from __future__ import annotations

import json
import math
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .config import MEMORY_PATH, StorageUnavailable, atomic_write_json, backup_corrupt


DAY_KEEP = 30


def _date_key(now: float) -> str:
    return datetime.fromtimestamp(now).date().isoformat()


def streak_count(days: Iterable[str], now: float) -> int:
    """从今天（今天没有记录就从昨天）往回数连续出现的日期。"""
    known = set(days)
    cursor = datetime.fromtimestamp(now).date()
    if cursor.isoformat() not in known:
        cursor -= timedelta(days=1)
    count = 0
    while cursor.isoformat() in known:
        count += 1
        cursor -= timedelta(days=1)
    return count


@dataclass
class DayStats:
    """一天之内的陪伴账本。只记数字，不记内容。"""

    seconds: float = 0.0
    pats: int = 0
    pokes: int = 0
    chats: int = 0
    focus: int = 0
    affection: int = 0


@dataclass
class Memory:
    version: int = 2
    pet_name: str = "小橘"
    user_name: str = ""
    first_seen: float = 0.0
    last_seen: float = 0.0
    days_seen: list[str] = field(default_factory=list)
    # days_seen 只保留最近 400 天；这个计数器记录“认识以来的活跃天数”，
    # 不会被裁掉，用于“认识第 N 天”和纪念日。
    days_known_total: int = 0
    total_interactions: int = 0
    affection: int = 0
    last_lines: dict[str, list[str]] = field(default_factory=dict)
    active_hours: dict[str, int] = field(default_factory=dict)
    late_night_days: list[str] = field(default_factory=list)
    coding_days: int = 0
    last_coding_day: str = ""
    events: list[dict[str, str]] = field(default_factory=list)
    # 长期一次性事实（问过名字、纪念日等）。events 只保留 20 条/30 天，
    # 不能用来表达“一年内只问一次”。
    flags: dict[str, str] = field(default_factory=dict)
    daily: dict[str, DayStats] = field(default_factory=dict)
    greeted_today: str = ""
    last_activity: str = "other"

    @property
    def is_new(self) -> bool:
        return self.first_seen <= 0

    @property
    def days_known(self) -> int:
        return max(1, self.days_known_total, len(set(self.days_seen)))

    @property
    def relationship(self) -> str:
        days = self.days_known
        if self.affection >= 60 and days >= 5:
            return "close"
        if self.affection >= 20 or days >= 3:
            return "familiar"
        return "new"

    @property
    def relationship_label(self) -> str:
        return {"new": "初识", "familiar": "熟悉", "close": "亲近"}[self.relationship]

    def _note_day(self, day: str) -> None:
        if not day or day in self.days_seen:
            return
        self.days_seen.append(day)
        self.days_seen = self.days_seen[-400:]
        self.days_known_total = max(
            self.days_known_total + 1, len(set(self.days_seen))
        )

    def touch_session(self, now: float) -> float:
        gap = 0.0 if self.last_seen <= 0 else max(0.0, now - self.last_seen)
        if self.first_seen <= 0:
            self.first_seen = now
        self._note_day(_date_key(now))
        self.last_seen = now
        return gap

    def roll(self, now: float) -> None:
        """把跨天和“最近一次出现”记账从启动时扩展到运行中。

        桌宠可能连续开几天不退出；只在 __init__ 调 touch_session 会让
        days_seen/last_seen 冻结，导致认识天数、连续天数和重启问候选错。
        """
        if now <= 0:
            return
        self._note_day(_date_key(now))
        self.last_seen = max(self.last_seen, now)

    def add_interaction(self, count: int = 1) -> None:
        self.total_interactions += max(0, count)

    def bump_affection(self, delta: int) -> None:
        self.affection = max(0, min(100, self.affection + delta))

    def note_line(self, event: str, text: str) -> None:
        lines = self.last_lines.setdefault(event, [])
        lines.append(text)
        del lines[:-12]

    def record_event(self, kind: str, now: float, note: str = "") -> None:
        self.events.append(
            {"at": datetime.fromtimestamp(now).isoformat(timespec="minutes"), "kind": kind, "note": note}
        )
        self.events = self.events[-20:]
        cutoff = datetime.fromtimestamp(now).date() - timedelta(days=30)
        kept = []
        for event in self.events:
            try:
                if date.fromisoformat(event["at"][:10]) >= cutoff:
                    kept.append(event)
            except (KeyError, ValueError):
                continue
        self.events = kept

    def has_event(self, kind: str, within_days: int, now: float) -> bool:
        cutoff = datetime.fromtimestamp(now).date() - timedelta(days=within_days)
        for event in self.events:
            if event.get("kind") != kind:
                continue
            try:
                if date.fromisoformat(event["at"][:10]) >= cutoff:
                    return True
            except (KeyError, ValueError):
                continue
        return False

    def has_once(self, kind: str, within_days: int, now: float) -> bool:
        """长期一次性事实：优先看 flags，兼容旧版本写在 events 里的记录。"""
        stamp = self.flags.get(kind)
        if stamp:
            try:
                if date.fromisoformat(stamp[:10]) >= (
                    datetime.fromtimestamp(now).date() - timedelta(days=within_days)
                ):
                    return True
            except ValueError:
                pass
        return self.has_event(kind, within_days, now)

    def mark_once(self, kind: str, now: float) -> None:
        self.flags[kind] = datetime.fromtimestamp(now).isoformat(timespec="minutes")
        # 控制文件体积；正常只有名字/纪念日等少数条目。
        if len(self.flags) > 200:
            self.flags = dict(list(self.flags.items())[-200:])

    def observe(self, activity: str, now: float) -> None:
        self.roll(now)
        moment = datetime.fromtimestamp(now)
        hour_key = str(moment.hour)
        self.active_hours[hour_key] = self.active_hours.get(hour_key, 0) + 1
        today = moment.date().isoformat()
        if moment.hour >= 23 or moment.hour < 2:
            if today not in self.late_night_days:
                self.late_night_days.append(today)
                self.late_night_days = self.late_night_days[-60:]
        if activity == "coding" and self.last_coding_day != today:
            self.coding_days += 1
            self.last_coding_day = today
        self.last_activity = activity

    def late_night_streak(self, now: float) -> int:
        return streak_count(self.late_night_days, now)

    def most_active_hour(self) -> int | None:
        if not self.active_hours:
            return None
        hour, count = max(self.active_hours.items(), key=lambda item: item[1])
        if count < 8:
            return None
        return int(hour)

    def mark_greeted(self, now: float) -> None:
        self.greeted_today = _date_key(now)

    def was_greeted_today(self, now: float) -> bool:
        return self.greeted_today == _date_key(now)

    def day(self, now: float) -> DayStats:
        """今天的账本；没有就地建一份，并顺手裁掉过期日子。"""
        self._note_day(_date_key(now))
        self.last_seen = max(self.last_seen, now)
        key = _date_key(now)
        stats = self.daily.get(key)
        if stats is None:
            stats = DayStats(affection=self.affection)
            self.daily[key] = stats
            self.prune_daily(now)
        return stats

    def add_seconds(self, now: float, seconds: float) -> None:
        if seconds <= 0:
            return
        stats = self.day(now)
        stats.seconds += float(seconds)
        stats.affection = self.affection

    def count_pat(self, now: float) -> None:
        stats = self.day(now)
        stats.pats += 1
        stats.affection = self.affection

    def count_poke(self, now: float) -> None:
        self.day(now).pokes += 1

    def count_chat(self, now: float) -> None:
        self.day(now).chats += 1

    def count_focus(self, now: float) -> None:
        self.day(now).focus += 1

    def prune_daily(self, now: float) -> None:
        cutoff = (datetime.fromtimestamp(now).date() - timedelta(days=DAY_KEEP - 1)).isoformat()
        self.daily = {key: value for key, value in sorted(self.daily.items()) if key >= cutoff}

    def recent_days(self, now: float, days: int = 7) -> list[tuple[str, DayStats]]:
        """最近 N 天（含今天、补空天），按时间从旧到新。"""
        span = max(1, min(DAY_KEEP, int(days)))
        today = datetime.fromtimestamp(now).date()
        return [
            (key, self.daily.get(key, DayStats()))
            for key in (
                (today - timedelta(days=offset)).isoformat()
                for offset in range(span - 1, -1, -1)
            )
        ]


def _finite_float(value: Any, default: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    number = float(value)
    return number if math.isfinite(number) else default


def _non_negative_int(value: Any, default: int) -> int:
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return max(0, value)
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return max(0, int(value))
    return default


def _text(value: Any, default: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        return default
    text = value.strip()
    if not text and not allow_empty:
        return default
    return text


def _date_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return ""


def _date_list(value: Any, limit: int) -> list[str]:
    if not isinstance(value, list):
        return []
    seen: set[str] = set()
    days: list[str] = []
    for item in value:
        day = _date_text(item)
        if not day or day in seen:
            continue
        seen.add(day)
        days.append(day)
    return days[-limit:]


def _events(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []
    events: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        at = item.get("at")
        kind = item.get("kind")
        if not isinstance(at, str) or not isinstance(kind, str) or not kind.strip():
            continue
        if not _date_text(at[:10]):
            continue
        note = item.get("note")
        events.append(
            {
                "at": at[:32],
                "kind": kind.strip()[:32],
                "note": note.strip()[:80] if isinstance(note, str) else "",
            }
        )
    return events[-20:]


def _flags(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    flags: dict[str, str] = {}
    for kind, stamp in value.items():
        if not isinstance(kind, str) or not isinstance(stamp, str):
            continue
        if not _date_text(stamp[:10]):
            continue
        if kind.strip():
            flags[kind.strip()[:32]] = stamp[:32]
    return dict(list(flags.items())[-200:])


def _daily(value: Any) -> dict[str, DayStats]:
    if not isinstance(value, dict):
        return {}
    days: dict[str, DayStats] = {}
    for key, raw in value.items():
        if not isinstance(key, str):
            continue
        day = _date_text(key)
        if not day:
            continue
        stats = _day_stats(raw, 0)
        if stats is not None:
            days[day] = stats
    return dict(sorted(days.items())[-DAY_KEEP:])


def _day_stats(value: Any, fallback_affection: int) -> DayStats | None:
    if not isinstance(value, dict):
        return None
    return DayStats(
        seconds=max(0.0, _finite_float(value.get("seconds"), 0.0)),
        pats=_non_negative_int(value.get("pats"), 0),
        pokes=_non_negative_int(value.get("pokes"), 0),
        chats=_non_negative_int(value.get("chats"), 0),
        focus=_non_negative_int(value.get("focus"), 0),
        affection=max(0, min(100, _non_negative_int(value.get("affection"), fallback_affection))),
    )


def _last_lines(value: Any) -> dict[str, list[str]]:
    if not isinstance(value, dict):
        return {}
    lines_by_event: dict[str, list[str]] = {}
    for event, lines in value.items():
        if not isinstance(event, str) or not event.strip() or not isinstance(lines, list):
            continue
        texts = [line for line in lines if isinstance(line, str)][-12:]
        if texts:
            lines_by_event[event.strip()[:32]] = texts
        if len(lines_by_event) >= 200:
            break
    return lines_by_event


def _active_hours(value: Any) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    hours: dict[str, int] = {}
    for key, count in value.items():
        if not isinstance(key, str):
            continue
        try:
            hour = int(key)
        except ValueError:
            continue
        if not 0 <= hour <= 23:
            continue
        hours[str(hour)] = _non_negative_int(count, 0)
    return hours


def _coerce_memory(raw: dict[str, Any]) -> Memory:
    memory = Memory()
    version = raw.get("version")
    if isinstance(version, int) and not isinstance(version, bool) and version >= 1:
        memory.version = version
    memory.pet_name = _text(raw.get("pet_name"), memory.pet_name)
    memory.user_name = _text(raw.get("user_name"), memory.user_name, allow_empty=True)
    memory.first_seen = _finite_float(raw.get("first_seen"), memory.first_seen)
    memory.last_seen = _finite_float(raw.get("last_seen"), memory.last_seen)
    memory.total_interactions = _non_negative_int(raw.get("total_interactions"), 0)
    memory.affection = max(0, min(100, _non_negative_int(raw.get("affection"), 0)))
    memory.days_seen = _date_list(raw.get("days_seen"), 400)
    memory.days_known_total = _non_negative_int(raw.get("days_known_total"), 0)
    memory.days_known_total = max(memory.days_known_total, len(set(memory.days_seen)))
    memory.late_night_days = _date_list(raw.get("late_night_days"), 60)
    memory.coding_days = _non_negative_int(raw.get("coding_days"), 0)
    memory.last_coding_day = _date_text(raw.get("last_coding_day"))
    memory.events = _events(raw.get("events"))
    memory.flags = _flags(raw.get("flags"))
    memory.daily = _daily(raw.get("daily"))
    memory.last_lines = _last_lines(raw.get("last_lines"))
    memory.active_hours = _active_hours(raw.get("active_hours"))
    memory.greeted_today = _date_text(raw.get("greeted_today"))
    activity = raw.get("last_activity")
    if isinstance(activity, str) and activity.strip():
        memory.last_activity = activity.strip()
    memory.version = max(2, memory.version)
    return memory


def load_memory(path: Path = MEMORY_PATH) -> Memory:
    if not path.exists():
        return Memory()
    try:
        with path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except FileNotFoundError:
        return Memory()
    except OSError as error:
        raise StorageUnavailable(str(path)) from error
    except (UnicodeDecodeError, json.JSONDecodeError):
        if backup_corrupt(path) is None:
            raise StorageUnavailable(str(path))
        return Memory()
    if not isinstance(raw, dict):
        if backup_corrupt(path) is None:
            raise StorageUnavailable(str(path))
        return Memory()
    return _coerce_memory(raw)


def save_memory(memory: Memory, path: Path = MEMORY_PATH) -> None:
    atomic_write_json(path, asdict(memory))
