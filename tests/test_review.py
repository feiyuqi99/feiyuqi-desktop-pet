from __future__ import annotations

import json
import os
import time
from datetime import datetime, time as clock_time, timedelta
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtGui import QFont, QFontMetricsF, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pet.app import PetApp  # noqa: E402
from pet.bubble import FONT_FAMILY  # noqa: E402
from pet.lines import review as review_lines  # noqa: E402
from pet.memory import DAY_KEEP, DayStats, Memory, load_memory, save_memory  # noqa: E402
from pet.review import (  # noqa: E402
    CARD_HEIGHT,
    CARD_WIDTH,
    ReviewCard,
    fit_text,
    summarize,
)

_APP = QApplication.instance() or QApplication([])


def bare_app(memory: Memory, visible: bool = True) -> PetApp:
    """只装需要的那几个属性，绕开托盘与单实例服务。"""
    app = PetApp.__new__(PetApp)
    app.memory = memory
    app.window = SimpleNamespace(isVisible=lambda: visible)
    return app


def today_key() -> str:
    return datetime.fromtimestamp(time.time()).date().isoformat()


def test_add_seconds_splits_days_at_midnight() -> None:
    memory = Memory()
    today = datetime.fromtimestamp(time.time()).date()
    first = datetime.combine(today, clock_time(23, 59, 30)).timestamp()
    memory.add_seconds(first, 30.0)
    memory.add_seconds(first + 60, 30.0)
    assert memory.daily[today.isoformat()].seconds == 30.0
    assert memory.daily[(today + timedelta(days=1)).isoformat()].seconds == 30.0


def test_hidden_window_pauses_companion_seconds() -> None:
    memory = Memory()
    app = bare_app(memory, visible=False)
    now = time.time()
    app._track_companion(now, 1.5)
    assert memory.day(now).seconds == 0.0
    app.window = SimpleNamespace(isVisible=lambda: True)
    app._track_companion(now, 1.5)
    assert memory.day(now).seconds == 1.5


def test_focus_counts_only_completed_rounds() -> None:
    memory = Memory()
    app = bare_app(memory)
    now = time.time()
    for kind in ("pomo_end", "pomo_break_end", "pomo_missed", "pomo_end"):
        app._track_alert(SimpleNamespace(kind=kind), now)
    assert memory.day(now).focus == 2


def test_pat_and_poke_split_by_part() -> None:
    memory = Memory()
    app = bare_app(memory)
    now = time.time()
    app._track_click(now, "head")
    app._track_click(now, "head")
    app._track_click(now, "skirt")
    app._track_click(now, "body")
    stats = memory.day(now)
    assert (stats.pats, stats.pokes) == (2, 2)


def test_speech_counts_only_when_bubble_shows() -> None:
    memory = Memory()
    app = bare_app(memory, visible=False)
    app.bubble = SimpleNamespace(enqueue=lambda *args, **kwargs: None)
    app._followup_token = 0
    speech = SimpleNamespace(text="嗯。", delay_ms=0, followup=None)
    app._handle_speech(speech)
    assert memory.day(time.time()).chats == 0
    app.window = SimpleNamespace(isVisible=lambda: True)
    app._handle_speech(speech)
    assert memory.day(time.time()).chats == 1


def test_daily_keeps_thirty_days_and_drops_garbage(tmp_path) -> None:
    today = datetime.fromtimestamp(time.time()).date()
    daily: dict[str, object] = {}
    for offset in range(35):
        key = (today - timedelta(days=offset)).isoformat()
        daily[key] = {"seconds": 60.0, "pats": 1, "pokes": 0, "chats": 0, "focus": 0}
    daily["not-a-date"] = {"seconds": 60.0}
    daily["2026-13-40"] = {"seconds": 60.0}
    daily[(today - timedelta(days=3)).isoformat()] = 7
    daily[(today - timedelta(days=5)).isoformat()] = {
        "seconds": -5,
        "pats": True,
        "chats": "x",
    }
    path = tmp_path / "memory.json"
    path.write_text(json.dumps({"version": 1, "daily": daily}), encoding="utf-8")

    memory = load_memory(path)

    assert len(memory.daily) == 30
    assert memory.daily[today.isoformat()].seconds == 60.0
    assert (today - timedelta(days=1)).isoformat() in memory.daily
    assert (today - timedelta(days=30)).isoformat() in memory.daily
    assert "not-a-date" not in memory.daily
    assert "2026-13-40" not in memory.daily
    assert (today - timedelta(days=3)).isoformat() not in memory.daily
    assert (today - timedelta(days=34)).isoformat() not in memory.daily
    broken = memory.daily[(today - timedelta(days=5)).isoformat()]
    assert (broken.seconds, broken.pats, broken.chats) == (0.0, 0, 0)


def test_prune_daily_drops_expired_days() -> None:
    now = time.time()
    today = datetime.fromtimestamp(now).date()
    memory = Memory()
    memory.daily[(today - timedelta(days=DAY_KEEP)).isoformat()] = DayStats(seconds=5.0)
    memory.daily[today.isoformat()] = DayStats(seconds=7.0)
    memory.prune_daily(now)
    assert list(memory.daily) == [today.isoformat()]
    assert memory.daily[today.isoformat()].seconds == 7.0


def test_old_memory_without_daily_loads_and_roundtrips(tmp_path) -> None:
    path = tmp_path / "memory.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "pet_name": "小橘",
                "user_name": "阿岚",
                "affection": 42,
                "days_seen": ["2026-11-01"],
                "events": [{"at": "2026-11-01T10:00", "kind": "greet", "note": ""}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    memory = load_memory(path)

    assert memory.version == 2
    assert memory.daily == {}
    assert memory.affection == 42
    assert memory.user_name == "阿岚"
    assert len(memory.events) == 1

    save_memory(memory, path)
    again = load_memory(path)

    assert again.version == 2
    assert again.affection == 42
    assert again.user_name == "阿岚"
    assert again.daily == {}


def test_corrupt_daily_does_not_block_saving(tmp_path) -> None:
    path = tmp_path / "memory.json"
    path.write_text(json.dumps({"version": 1, "daily": "oops", "affection": 12}), encoding="utf-8")

    memory = load_memory(path)

    assert memory.daily == {}
    assert memory.affection == 12

    save_memory(memory, path)

    assert load_memory(path).affection == 12


def test_summarize_zero_state_does_not_divide() -> None:
    data = summarize(Memory(), time.time())

    assert data.empty is True
    assert data.minutes == 0
    assert data.week_total_minutes == 0
    assert len(data.week_minutes) == 7
    assert data.week_line == "7 天：还没有记录"
    assert data.opening and len(data.opening) <= 30
    assert data.closing
    assert data.relationship == "初识"


def test_summarize_today_numbers_and_week() -> None:
    now = time.time()
    today = datetime.fromtimestamp(now).date()
    yesterday = (today - timedelta(days=1)).isoformat()
    memory = Memory(affection=40)
    memory.touch_session(now)
    memory.days_seen = [yesterday, today.isoformat()]
    stats = memory.day(now)
    stats.seconds = 83 * 60 + 20
    stats.pats, stats.pokes, stats.chats, stats.focus = 3, 1, 4, 2
    memory.daily[yesterday] = DayStats(seconds=40 * 60, pats=1, pokes=2, chats=2, focus=1)

    data = summarize(memory, now)

    assert data.minutes == 83
    assert data.minutes_label == "1时23"
    assert (data.pats, data.pokes, data.chats, data.focus) == (3, 1, 4, 2)
    assert data.affection == 40
    assert data.days_known == 2
    assert data.streak == 2
    assert data.week_minutes[-1] == 83
    assert data.week_minutes[-2] == 40
    assert data.week_total_minutes == 123
    assert data.week_pats == 4
    assert data.week_average == 61


def test_card_renders_mostly_opaque() -> None:
    now = time.time()
    memory = Memory(affection=66)
    memory.touch_session(now)
    memory.day(now).seconds = 3000
    card = ReviewCard()
    card.show_review(summarize(memory, now))

    image = QImage(CARD_WIDTH, CARD_HEIGHT, QImage.Format_ARGB32)
    image.fill(0)
    card.render(image)

    opaque = 0
    total = 0
    for y in range(0, CARD_HEIGHT, 4):
        for x in range(0, CARD_WIDTH, 4):
            total += 1
            if image.pixelColor(x, y).alpha() > 0:
                opaque += 1
    card.hide()

    assert opaque / total > 0.6


def test_card_move_near_stays_on_screen() -> None:
    card = ReviewCard()
    screen = QRect(0, 0, 1280, 720)

    card.move_near(QRect(1000, 500, 248, 216), screen)
    geometry = card.geometry()
    assert geometry.left() >= screen.left()
    assert geometry.right() <= screen.right()
    assert geometry.top() >= screen.top()
    assert geometry.bottom() <= screen.bottom()

    card.move_near(QRect(20, 10, 248, 216), screen)
    geometry = card.geometry()
    assert geometry.top() >= screen.top()
    assert geometry.left() >= screen.left()


def test_open_review_toggles_card() -> None:
    app = PetApp.__new__(PetApp)
    app.memory = Memory()
    app.review = ReviewCard()
    app.bubble = SimpleNamespace(enqueue=lambda *args, **kwargs: None)
    app.window = SimpleNamespace(
        isVisible=lambda: True, frameGeometry=lambda: QRect(900, 500, 248, 216)
    )

    app._open_review()
    assert app.review.isVisible() is True

    app._open_review()
    assert app.review.isVisible() is False


def test_fit_text_never_exceeds_width() -> None:
    texts = (
        "认识第 12345 天 · 连续 678 天",
        "7 天：2 小时 13 分钟 · 摸头 12 次 · 戳 3 次 · 专注 2 次",
        "今天：陪我 1 小时 23 分钟 · 摸头 3 次 · 戳 1 次 · 对话 4 次 · 专注 2 次",
    )
    font = QFont(FONT_FAMILY)
    font.setPointSizeF(8.5)
    metrics = QFontMetricsF(font)
    for text in texts:
        assert metrics.horizontalAdvance(fit_text(text, 8.5, 284)) <= 284.5


def test_review_lines_are_short_and_stable() -> None:
    noon = datetime(2026, 11, 8, 12, 0).timestamp()
    fresh = DayStats()
    assert review_lines.opening(fresh, noon) == review_lines.opening(fresh, noon)
    assert review_lines.closing(fresh, noon) == review_lines.closing(fresh, noon)
    assert len(review_lines.opening(fresh, noon)) <= 30

    busy = DayStats(seconds=3 * 3600, pats=8, chats=5, focus=3)
    assert len(review_lines.opening(busy, noon)) <= 30
    assert len(review_lines.closing(busy, noon)) <= 30
    assert review_lines.is_fresh(fresh) is True
    assert review_lines.is_fresh(busy) is False
