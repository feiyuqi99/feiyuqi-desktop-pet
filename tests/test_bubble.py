from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

import pet.bubble as bubble_module
from pet.bubble import BubbleManager, SpeechBubble

_APP = QApplication.instance() or QApplication([])


class _FakeBubble:
    def __init__(self) -> None:
        self.shown: list[str] = []
        self.hidden = 0

    def show_message(self, text: str, _hold_ms: int = 4000) -> None:
        self.shown.append(text)

    def hide_now(self) -> None:
        self.hidden += 1


def _manager(monkeypatch):
    calls: list[object] = []
    monkeypatch.setattr(
        bubble_module.QTimer, "singleShot", lambda delay, callback: calls.append(callback)
    )
    manager = BubbleManager()
    fake = _FakeBubble()
    manager.bubble = fake
    return manager, fake, calls


def test_hide_cancels_scheduled_bubble(monkeypatch):
    manager, fake, calls = _manager(monkeypatch)
    manager.enqueue("旧消息", 3000, delay_ms=100)
    manager.hide()
    assert len(calls) == 1
    calls[0]()
    assert fake.shown == []


def test_priority_cancels_pending_delayed_line(monkeypatch):
    manager, fake, calls = _manager(monkeypatch)
    manager.enqueue("旧消息", 3000, delay_ms=100)
    manager.enqueue("提醒", 5000, priority=True)
    calls[0]()
    assert fake.shown == ["提醒"]


def test_delayed_line_still_plays_without_interruption(monkeypatch):
    manager, fake, calls = _manager(monkeypatch)
    manager.enqueue("你好", 3000, delay_ms=50)
    calls[0]()
    assert fake.shown == ["你好"]


def test_empty_text_never_shows_or_crashes():
    bubble = SpeechBubble()
    bubble.show_message("   ")
    manager = BubbleManager()
    fake = _FakeBubble()
    manager.bubble = fake
    manager.enqueue("")
    assert fake.shown == []
