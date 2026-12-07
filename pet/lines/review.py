"""每日小结的台词。

不进 LINES，也不参与随机闲聊：只在手动打开「今天陪得怎么样」时用一次。
语气跟 persona 卡一致：短句、口语，不解释、不奉承、不制造愧疚。
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from ..memory import DayStats

FRESH: Sequence[str] = (
    "今天才刚碰上，我先记住你。",
    "还没怎么待在一起。",
    "刚坐下，不急。",
)

LATE: Sequence[str] = (
    "又这个点了。",
    "夜里还开着电脑。",
    "这个点，该睡了。",
)

PATS: Sequence[str] = (
    "头被摸了好几次。",
    "头发都快被摸乱了。",
    "摸头……也行吧。",
)

FOCUS: Sequence[str] = (
    "今天专注了好几轮。",
    "你认真的时候，我就在旁边。",
    "今天挺坐得住的。",
)

LONG: Sequence[str] = (
    "今天你坐了挺久。",
    "陪你待了一整天。",
    "起来走两步吧。",
)

SHORT: Sequence[str] = (
    "就待了一小会儿。",
    "今天来得不多。",
    "匆匆一面。",
)

DEFAULT: Sequence[str] = (
    "今天也在。",
    "嗯，今天也一起。",
    "这样待着挺好。",
)

CLOSERS: dict[str, Sequence[str]] = {
    "fresh": ("明天再来吧。", "我在这儿等着。"),
    "late_focus": ("专注归专注，别熬太晚。", "忙完就早点睡。"),
    "pats": ("手是暖的。", "我记着呢。"),
    "long": ("记下了。", "今天辛苦了。"),
    "default": ("这些都记着了。", "明天也一样就好。"),
}


def is_late(now: float) -> bool:
    hour = datetime.fromtimestamp(now).hour
    return hour >= 23 or hour < 3


def is_fresh(stats: DayStats) -> bool:
    """今天几乎什么都没发生：不到一分钟，也没任何互动。"""
    actions = stats.pats + stats.pokes + stats.chats + stats.focus
    return stats.seconds < 60 and actions == 0


def _seed(stats: DayStats, now: float) -> int:
    day = datetime.fromtimestamp(now).toordinal()
    return day + stats.pats * 7 + stats.chats * 13 + stats.focus * 17 + int(stats.seconds // 60)


def _pick(pool: Sequence[str], seed: int) -> str:
    return pool[seed % len(pool)] if pool else ""


def opening(stats: DayStats, now: float) -> str:
    seed = _seed(stats, now)
    if is_fresh(stats):
        return _pick(FRESH, seed)
    if stats.focus >= 2:
        return _pick(FOCUS, seed)
    if stats.pats >= 5:
        return _pick(PATS, seed)
    if is_late(now):
        return _pick(LATE, seed)
    if stats.seconds >= 2 * 3600:
        return _pick(LONG, seed)
    if stats.seconds < 5 * 60:
        return _pick(SHORT, seed)
    return _pick(DEFAULT, seed)


def closing(stats: DayStats, now: float) -> str:
    seed = _seed(stats, now)
    if is_fresh(stats):
        return _pick(CLOSERS["fresh"], seed)
    if stats.focus >= 2 and is_late(now):
        return _pick(CLOSERS["late_focus"], seed)
    if stats.pats >= 3:
        return _pick(CLOSERS["pats"], seed)
    if stats.seconds >= 2 * 3600:
        return _pick(CLOSERS["long"], seed)
    return _pick(CLOSERS["default"], seed)
