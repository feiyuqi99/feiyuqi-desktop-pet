from __future__ import annotations

import logging
import math
import os
import random
import sys
import tempfile
import threading
import time
from dataclasses import asdict
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QIODevice, QObject, QPoint, QTimer, Qt
from PySide6.QtGui import QActionGroup, QFont, QGuiApplication, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QInputDialog, QMenu, QMessageBox, QSystemTrayIcon

from .actions import menu_groups
from .animation import FEET_Y, SpriteLibrary
from .audio import AudioMonitor, MusicState
from .behavior import Behavior, BehaviorContext
from .bubble import BubbleManager
from .care import Care, CareAlert
from .companion import Alert, Companion
from .config import (
    CONFIG_PATH,
    LOG_PATH,
    MEMORY_PATH,
    Config,
    StorageUnavailable,
    atomic_write_json,
    load_config,
)
from .dialogue import DialogueContext, DialogueEngine, Speech
from .lines import LINES
from .memory import Memory, load_memory
from .mood import change, decay, label as mood_label
from .outfits import available_ids, available_outfits
from .perception import Perception, PerceptionState, time_band
from .persona import pet_name
from .review import ReviewCard, summarize
from .window import PetWindow
from .uia import InputScanner
from . import support
from . import autostart
from . import restart
from . import physics

ROOT = Path(__file__).resolve().parent.parent
TRAY_ICON = ROOT / "assets" / "icons" / "tray.png"
SINGLE_NAME = "ClaudePetInstance"
# Windows rounds a coarse 33ms timer up to ~47ms, so she renders at ~21fps. That is
# deliberate: a precise timer at 30fps measured 7.2% of a core against 2.9% here.
TICK_MS = 33
FLIGHT_MS = 16
# A full UIA scan costs ~29ms; the window set barely changes during a throw.
DRAG_SCAN_INTERVAL = 2.0
INPUT_SCAN_INTERVAL = 3.0

PART_MOOD = {
    "head": 3,
    "face": 1,
    "body": 2,
    "hand": 2,
    "skirt": -4,
    "feet": 1,
}

MENU_STYLE = """
QMenu {
    background: #F0EEE6;
    border: 1px solid #D97757;
    padding: 4px;
}
QMenu::item {
    padding: 6px 22px 6px 18px;
    color: #3D3929;
}
QMenu::item:selected {
    background: #E8D8CC;
}
QMenu::item:disabled {
    color: #9A9488;
}
QMenu::separator {
    height: 1px;
    background: #D9CFC3;
    margin: 4px 8px;
}
"""


class PetApp(QObject):
    def __init__(self, qt_app: QApplication) -> None:
        super().__init__()
        self.qt_app = qt_app
        self.aborted = False
        self._server: QLocalServer | None = None
        if not self._acquire_single_instance():
            self.aborted = True
            return

        self._writes_blocked: set[str] = set()
        self.config = Config()
        try:
            self.config = load_config()
        except StorageUnavailable:
            self._writes_blocked.add("config")
            logging.exception("配置读取失败：本次运行使用默认配置且不写盘，避免覆盖原文件")
        if "config" not in self._writes_blocked and not autostart.sync(self.config.settings.autostart):
            logging.warning("autostart sync failed")
        self.memory = Memory()
        try:
            self.memory = load_memory()
        except StorageUnavailable:
            self._writes_blocked.add("memory")
            logging.exception("记忆读取失败：本次运行使用空记忆且不写盘，避免覆盖原文件")
        if self._writes_blocked:
            logging.warning("本次运行已禁用写盘：%s", ", ".join(sorted(self._writes_blocked)))
        self._was_new = self.memory.is_new
        now = time.time()
        self._startup_gap = self.memory.touch_session(now)
        if self._was_new:
            self.memory.mark_greeted(now)
        elif not self.memory.was_greeted_today(now):
            self.memory.bump_affection(1)
            self.memory.mark_greeted(now)
            self.memory.record_event("daily", now)
        self.config.mood, self.config.mood_updated_at = decay(
            self.config.mood, self.config.mood_updated_at, now
        )

        self._started_at = now
        self._last_tick = now
        self._last_idle_try = 0.0
        self._last_greet_try = 0.0
        self._last_anniversary = 0.0
        self._last_observe = 0.0
        self._last_tooltip = 0.0
        self._last_save = now
        self._followup_token = 0
        self._first_greeted = False
        self._error_shown = False
        self._tick_error_count = 0
        self._last_tick_error_log = 0.0
        self._pstate = PerceptionState()
        self._flying = False
        self._vx = 0.0
        self._vy = 0.0
        self._grounded = False
        self._fall_target = 0.0
        self._support_check_at = 0.0
        self._scanner = InputScanner()
        self._scan_at = 0.0
        self._input_host = 0
        self.audio = AudioMonitor()
        self._music = MusicState()
        self._music_was_active = False
        self._music_started_at = 0.0
        self._save_lock = threading.Lock()
        self._pending_lock = threading.Lock()
        self._pending_save: tuple[dict, dict] | None = None
        self._saving = False
        self._quitting = False

        self.sprites = SpriteLibrary()
        self.sprites.preload(self.config.outfit)
        self.window = PetWindow(self.sprites, self.build_context_menu)
        self.window.set_outfit(self.config.outfit)
        self.window.clicked.connect(self._on_clicked)
        self.window.double_clicked.connect(self._on_double_clicked)
        self.window.drag_started.connect(self._on_drag_started)
        self.window.drag_finished.connect(self._on_drag_finished)
        self.window.interacted.connect(self._on_interacted)

        self.bubble = BubbleManager()
        self.review = ReviewCard()
        self.dialogue = DialogueEngine(LINES, self.memory)
        self.behavior = Behavior()
        self.perception = Perception(enabled=self.config.settings.perception)
        self.companion = Companion(
            now,
            sit_enabled=self.config.settings.sit_reminder,
            hourly_enabled=self.config.settings.hourly_chime,
            phase=self.config.pomodoro.phase,
            ends_at=self.config.pomodoro.ends_at,
        )
        self._restored_alert = self.companion.restore(now)
        if self._restored_alert is not None:
            self.config.pomodoro.phase = self.companion.phase
            self.config.pomodoro.ends_at = self.companion.ends_at
        self.care = Care(
            now,
            self.config.care,
            greet=self.config.settings.care_greet,
            eyes=self.config.settings.care_eyes,
            water=self.config.settings.care_water,
            meal=self.config.settings.care_meal,
        )

        self._place_window()
        self.window.show_pet()
        self._request_scan(time.time())
        if self.config.settings.music:
            self.audio.start()

        self.tray = QSystemTrayIcon(QIcon(str(TRAY_ICON)), self.qt_app)
        self._tray_menu = self._build_tray_menu()
        self.tray.setContextMenu(self._tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()
        self._update_tooltip()

        self._tick_timer = QTimer(self)
        self._tick_timer.timeout.connect(self._tick)
        self._tick_timer.start(TICK_MS)

        QTimer.singleShot(700, self._startup_greeting)
        if self._restored_alert is not None:
            QTimer.singleShot(1800, self._show_restored_alert)
        self.qt_app.aboutToQuit.connect(self._on_quit)
        logging.info("pet started; new=%s gap=%.0fs", self._was_new, self._startup_gap)
        if not self._was_new:
            self._save_state()

    def _acquire_single_instance(self) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(SINGLE_NAME, QIODevice.WriteOnly)
        if socket.waitForConnected(250):
            socket.write(b"show")
            socket.waitForBytesWritten(250)
            socket.disconnectFromServer()
            return False
        QLocalServer.removeServer(SINGLE_NAME)
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_new_connection)
        if not self._server.listen(SINGLE_NAME):
            logging.warning("single instance server failed: %s", self._server.errorString())
        return True

    def _on_new_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            connection = self._server.nextPendingConnection()
            if connection is not None:
                connection.waitForReadyRead(50)
                connection.readAll()
                connection.disconnectFromServer()
                connection.deleteLater()
        self.window.show_pet()
        self.window.raise_()
        logging.info("second instance request: show")

    def _place_window(self) -> None:
        screen = None
        if self.config.x is not None and self.config.y is not None:
            screen = QGuiApplication.screenAt(
                QPoint(self.config.x + self.window.width() // 2, self.config.y + self.window.height() // 2)
            )
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        geometry = screen.availableGeometry()
        if self.config.x is None or self.config.y is None:
            x = geometry.right() - self.window.width() - 24
            y = geometry.bottom() - self.window.height() - 12
        else:
            x = max(geometry.left(), min(self.config.x, geometry.right() - self.window.width()))
            y = max(geometry.top(), min(self.config.y, geometry.bottom() - self.window.height()))
        self.window.move(x, y)
        self.config.x = x
        self.config.y = y
        if self.config.home_x is None or self.config.home_y is None:
            self.config.home_x = x
            self.config.home_y = y

    def _screen_geometry(self):
        return self._screen_geometry_at(
            self.window.frameGeometry().center().x(),
            self.window.frameGeometry().center().y(),
        )

    def _screen_geometry_at(self, x: float, y: float):
        screen = QGuiApplication.screenAt(QPoint(int(x), int(y)))
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        return screen.availableGeometry()

    def _dpr(self) -> float:
        """当前宠物所在屏幕的 Qt 逻辑像素 / Win32 物理像素比例。"""
        window = self.window
        try:
            center = window.frameGeometry().center()
        except AttributeError:
            center = QPoint(
                window.x() + window.width() // 2,
                window.y() + window.height() // 2,
            )
        screen = QGuiApplication.screenAt(center)
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        if screen is None:
            return 1.0
        return max(1.0, float(screen.devicePixelRatio()))

    def _context(self, now: float) -> DialogueContext:
        self._pstate = self.perception.poll(now, manual_quiet=now < self.config.quiet_until)
        gap = self._startup_gap if now - self._started_at < 3.0 else 0.0
        return DialogueContext(
            now=now,
            time_band=time_band(now),
            activity=self._pstate.activity,
            idle_seconds=self._pstate.idle_seconds,
            quiet=self._pstate.quiet or now < self.config.quiet_until,
            mood=self.config.mood,
            relationship=self.memory.relationship,
            chattiness=self.config.settings.chattiness,
            gap=gap,
        )

    def _tick(self) -> None:
        try:
            now = time.time()
            dt = max(0.0, min(0.12, now - self._last_tick))
            self._last_tick = now
            self.config.mood, self.config.mood_updated_at = decay(
                self.config.mood, self.config.mood_updated_at, now
            )
            ctx = self._context(now)
            geometry = self._screen_geometry()
            music = self.audio.snapshot()
            self._music = music
            scan_interval, scan_host = self._scan_plan(
                self.behavior.mode, self._flying, self._input_host
            )
            if scan_interval:
                self._request_scan(now, scan_interval, scan_host)
            if self.behavior.mode == "drag":
                vx, vy = self.window.drag_velocity()
                self.behavior.set_drag_motion(vx, vy)
            behavior_ctx = BehaviorContext(
                now=now,
                time_band=ctx.time_band,
                activity=ctx.activity,
                idle_seconds=ctx.idle_seconds,
                quiet=ctx.quiet or not self.window.isVisible(),
                mood=self.config.mood,
                gap=ctx.gap,
                pet_x=self.window.x(),
                screen_left=geometry.left(),
                screen_right=geometry.right() - self.window.width(),
                music_active=music.active,
                music_energy=music.energy,
                music_pulse=music.pulse,
                music_tempo=music.tempo,
            )
            state = self.behavior.tick(behavior_ctx)
            if state.move_speed and self.window.isVisible():
                x = self.window.x() + int(round(state.move_speed * dt))
                x = max(geometry.left(), min(x, geometry.right() - self.window.width()))
                self.window.move(x, self.window.y())
            if self._flying and self.window.isVisible():
                self._step_flight(dt, now, geometry)
            self._check_support(now, geometry)
            self.window.apply_state(state)
            self._track_companion(now, dt)
            if self.window.isVisible():
                self.bubble.follow(self.window.frameGeometry(), geometry)
            elif self.bubble.busy or self.bubble.bubble.isVisible():
                self.bubble.hide()

            for action in self.behavior.drain():
                if action.kind == "speak":
                    held = action.event == "drag_hold" and not ctx.quiet
                    self._speak(action.event, ctx, force=held, priority=held)

            companion_alerts = self.companion.tick(now)
            pomo_due = any(alert.kind.startswith("pomo") for alert in companion_alerts)
            care_alert = None
            if not pomo_due:
                care_alert = self.care.tick(
                    now,
                    idle_seconds=self._pstate.idle_seconds,
                    quiet=(
                        now < self.config.quiet_until
                        or self._pstate.activity == "meeting"
                        or not self.window.isVisible()
                    ),
                )
            if care_alert is not None:
                self._alert_speak(care_alert, ctx)
                self._save_state()
            for alert in companion_alerts:
                if care_alert is not None and not alert.kind.startswith("pomo"):
                    continue
                self._alert_speak(alert, ctx)

            if music.active and not self._music_was_active:
                self._music_was_active = True
                self._music_started_at = now
                self._speak("music_start", ctx)
            elif not music.active and self._music_was_active:
                self._music_was_active = False
                if now - self._music_started_at >= 12:
                    self._speak("music_end", ctx)

            if not self._first_greeted and not ctx.quiet and now - self._last_greet_try > 5:
                self._last_greet_try = now
                self._startup_greeting()

            if now - self._last_observe >= 60:
                self._last_observe = now
                self.memory.observe(ctx.activity, now)

            if now - self._last_idle_try >= 30:
                self._last_idle_try = now
                self._maybe_unsolicited(ctx)

            if now - self._last_anniversary >= 60:
                self._last_anniversary = now
                self._maybe_anniversary(ctx)

            if now - self._last_tooltip >= 5:
                self._last_tooltip = now
                self._update_tooltip()

            if now - self._last_save >= 60:
                self._last_save = now
                self._save_state()

            interval = FLIGHT_MS if self._flying else TICK_MS
            moving = bool(state.move_speed) or state.action in ("walk", "march")
            timer_type = (
                Qt.PreciseTimer
                if self._flying or moving
                else Qt.CoarseTimer
            )
            if self._tick_timer.timerType() != timer_type:
                self._tick_timer.setTimerType(timer_type)
            if self._tick_timer.interval() != interval:
                self._tick_timer.setInterval(interval)
        except Exception:
            self._tick_error_count += 1
            stamp = time.time()
            if (
                self._tick_error_count == 1
                or stamp - self._last_tick_error_log >= 60.0
            ):
                logging.exception(
                    "tick failed (#%d)", self._tick_error_count
                )
                self._last_tick_error_log = stamp
            if not self._error_shown:
                self._error_shown = True
                self._direct_bubble("……我好像卡住了。")

    def _track_companion(self, now: float, dt: float) -> None:
        """只在窗口可见时给今天记时长；隐藏就停表。"""
        if dt > 0 and self.window.isVisible():
            self.memory.add_seconds(now, dt)

    def _track_click(self, now: float, part: str) -> None:
        if part == "head":
            self.memory.count_pat(now)
        else:
            self.memory.count_poke(now)

    def _track_alert(self, alert: Alert | CareAlert, now: float) -> None:
        if alert.kind == "pomo_end":
            self.memory.count_focus(now)

    def _startup_greeting(self) -> None:
        if self._first_greeted:
            return
        now = time.time()
        ctx = self._context(now)
        if ctx.quiet:
            return
        if self._was_new:
            speech = self.dialogue.maybe_speak("greet_first", ctx, allow_silence=False)
            self._first_greeted = True
            if speech is not None:
                self._handle_speech(speech, 5200)
                if self.config.settings.perception:
                    notice = self.dialogue.maybe_speak(
                        "perception_on", ctx, force=True, allow_silence=False
                    )
                    if notice is not None:
                        self._handle_speech(notice, 6500)
                self.memory.record_event("first_meeting", now)
            self._save_state()
            return
        event = (
            "greet_long"
            if self._startup_gap >= 86400
            else "greet_return"
            if self._startup_gap >= 1800
            else "greet"
        )
        speech = self.dialogue.maybe_speak(event, ctx, allow_silence=False)
        self._first_greeted = True
        if speech is not None:
            self._handle_speech(speech, 4200)
            self.memory.record_event("startup", now)
            self._save_state()

    def _show_restored_alert(self) -> None:
        if self._restored_alert is None:
            return
        alert = self._restored_alert
        self._restored_alert = None
        self._alert_speak(alert, self._context(time.time()))

    def _maybe_unsolicited(self, ctx: DialogueContext) -> None:
        if not self._first_greeted or not self.window.isVisible() or ctx.quiet:
            return
        if self.behavior.mode not in ("idle", "wander", "pet", "poke"):
            return
        if ctx.idle_seconds > 300:
            return
        hour = datetime.fromtimestamp(ctx.now).hour
        event = "idle"
        if hour >= 23 or hour < 2:
            event = "late_night"
        elif self.memory.late_night_streak(ctx.now) >= 3 and not self.memory.has_event(
            "late_streak", 1, ctx.now
        ):
            event = "late_streak"
        elif (
            (self.memory.relationship != "new" or self.memory.affection >= 12)
            and ctx.mood >= 55
            and random.random() < 0.15
        ):
            event = "affection"
        elif self._music.active and random.random() < 0.2:
            event = "music"
        elif ctx.activity == "coding":
            event = "coding"
        self._speak(event, ctx)

    def _maybe_anniversary(self, ctx: DialogueContext) -> None:
        if not self._first_greeted:
            return
        days = self.memory.days_known
        if days not in (7, 30, 100):
            return
        event = f"anniversary_{days}"
        if ctx.quiet or self.memory.has_once(event, 3650, ctx.now):
            return
        self.memory.mark_once(event, ctx.now)
        self._speak(event, ctx)

    def _speak(
        self,
        event: str,
        ctx: DialogueContext,
        force: bool = False,
        hold: int = 4200,
        priority: bool = False,
    ):
        speech = self.dialogue.maybe_speak(event, ctx, force=force)
        if speech is None:
            return None
        self._handle_speech(speech, hold, priority)
        if event == "late_streak":
            self.memory.record_event("late_streak", ctx.now)
        if event.startswith("anniversary_"):
            self.memory.record_event(event, ctx.now)
        return speech

    def _handle_speech(self, speech: Speech, hold: int = 4200, priority: bool = False) -> None:
        if not self.window.isVisible():
            return
        self.bubble.enqueue(speech.text, hold, speech.delay_ms, priority)
        self.memory.count_chat(time.time())
        if speech.followup:
            token = self._followup_token
            QTimer.singleShot(
                speech.delay_ms + 1700,
                lambda: self._followup(speech.followup, token),
            )

    def _followup(self, text: str | None, token: int) -> None:
        if text is None or token != self._followup_token:
            return
        if not self.window.isVisible() or self._is_quiet():
            return
        self.bubble.enqueue(text, 3200)

    def _alert_speak(self, alert: Alert | CareAlert, ctx: DialogueContext) -> None:
        if alert.kind in ("water", "meal", "both"):
            self.behavior.express("expect", ctx.now, 2.2)
        if alert.kind in ("water", "both"):
            self.behavior.start_action("drink", ctx.now, quiet=True)
        elif alert.kind == "meal":
            self.behavior.start_action("eat", ctx.now, quiet=True)
        speech = self.dialogue.alert(alert.event, ctx)
        if speech is not None:
            self._handle_speech(speech, 6200, priority=True)
        if alert.kind in ("pomo_end", "pomo_break_end", "pomo_missed"):
            self._beep()
            if not self.window.isVisible():
                message = speech.text if speech is not None else "时间到了。"
                self.tray.showMessage(
                    "小橘", message, QSystemTrayIcon.Information, 6000
                )
        if alert.kind == "pomo_end":
            self.config.mood = change(self.config.mood, 8)
            self.config.mood_updated_at = ctx.now
            self.memory.bump_affection(3)
            self._track_alert(alert, ctx.now)
        if alert.kind.startswith("pomo"):
            self.config.pomodoro.phase = self.companion.phase
            self.config.pomodoro.ends_at = self.companion.ends_at
            self._save_state()

    def _is_quiet(self) -> bool:
        return self._pstate.quiet or time.time() < self.config.quiet_until

    def _beep(self) -> None:
        try:
            import winsound

            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass

    def _on_interacted(self) -> None:
        self._followup_token += 1
        now = time.time()
        self.behavior.interrupt()
        self.behavior.last_input = now
        self.behavior.next_wander = now + 30

    def _on_clicked(self, part: str) -> None:
        now = time.time()
        if self.behavior.mode == "annoyed" and now < self.behavior.annoyed_until:
            return
        self._on_interacted()
        self.behavior.on_click(now, part)
        self.memory.add_interaction()
        self._track_click(now, part)
        self._bump_affection()
        self.config.mood = change(self.config.mood, PART_MOOD.get(part, 2))
        self.config.mood_updated_at = now
        ctx = self._context(now)
        for action in self.behavior.drain():
            if action.kind == "speak":
                self._speak(action.event, ctx)
        self._maybe_name_ask(ctx)

    def _say_something(self) -> None:
        now = time.time()
        self._on_interacted()
        self.behavior.say(now)
        self.memory.add_interaction()
        self._bump_affection()
        self.config.mood = change(self.config.mood, 1)
        self.config.mood_updated_at = now
        ctx = self._context(now)
        for action in self.behavior.drain():
            if action.kind == "speak":
                self._speak(action.event, ctx, force=True, priority=True)

    def _do_action(self, kind: str) -> None:
        now = time.time()
        if not self.behavior.start_action(kind, now):
            return
        self._on_interacted()
        ctx = self._context(now)
        for action in self.behavior.drain():
            if action.kind == "speak":
                self._speak(action.event, ctx, force=True)

    def _on_double_clicked(self) -> None:
        now = time.time()
        if self.behavior.mode == "annoyed" and now < self.behavior.annoyed_until:
            return
        self._on_interacted()
        self.behavior.on_double_click(now)
        self.memory.add_interaction()
        self._bump_affection()
        self.config.mood = change(self.config.mood, 5)
        self.config.mood_updated_at = now
        ctx = self._context(now)
        for action in self.behavior.drain():
            if action.kind == "speak":
                self._speak(action.event, ctx)

    def _on_drag_started(self) -> None:
        now = time.time()
        self._flying = False
        self._grounded = False
        self._input_host = 0
        self._vx = 0.0
        self._vy = 0.0
        self._on_interacted()
        self.behavior.on_drag_start(now)
        self._request_scan(now)
        ctx = self._context(now)
        for action in self.behavior.drain():
            if action.kind == "speak":
                self._speak(action.event, ctx)

    def _on_drag_finished(self, vx: float, vy: float) -> None:
        now = time.time()
        if not self.config.settings.throwable:
            vx = 0.0
            vy = 0.0
        speed = math.hypot(vx, vy)
        self.behavior.on_drag_end(now, speed)
        self.memory.add_interaction()
        self._bump_affection()
        if speed > 1500:
            self.config.mood = change(self.config.mood, -2)
            self.config.mood_updated_at = now
        geometry = self._screen_geometry()
        feet = self.window.y() + FEET_Y
        floor_feet = self._feet_floor(geometry)
        center = self.window.x() + self.window.width() // 2
        inputs = self._inputs()
        scale = self._dpr()
        top = support.support_at(
            center, feet, self._exclude_hwnds(), inputs=inputs, scale=scale
        )
        if top is not None:
            target = float(top)
        else:
            surface = self._surface_below(feet, floor_feet, inputs)
            target = floor_feet if surface is None else float(surface)
        calm = abs(vx) < 80 and abs(vy) < 80
        if calm and top is not None:
            self.window.move(self.window.x(), int(round(target - FEET_Y)))
            self._flying = False
            self._grounded = False
            self._input_host = support.input_host_at(center, top, inputs) or 0
            self._vx = 0.0
            self._vy = 0.0
            self.behavior.land(now)
        else:
            self._flying = True
            self._grounded = False
            self._input_host = 0
            self._vx, self._vy = physics.limit_throw(vx, vy)
            self._fall_target = target
            self.behavior.start_fall(now)
        self._support_check_at = now + 0.4
        self._request_scan(now)
        ctx = self._context(now)
        for action in self.behavior.drain():
            if action.kind == "speak":
                self._speak(action.event, ctx)
        self._save_state()

    def _feet_floor(self, geometry) -> float:
        return geometry.bottom() - (self.window.height() - FEET_Y) + 1

    def _exclude_hwnds(self) -> frozenset[int]:
        handles = {int(self.window.winId())}
        if self.bubble.bubble.isVisible():
            handles.add(int(self.bubble.bubble.winId()))
        return frozenset(handles)

    @staticmethod
    def _scan_plan(mode: str, flying: bool, input_host: int) -> tuple[float, int | None]:
        if mode == "drag" or flying:
            return DRAG_SCAN_INTERVAL, None
        if input_host:
            return INPUT_SCAN_INTERVAL, input_host
        return 0.0, None

    def _request_scan(self, now: float, interval: float = 0.0, host: int | None = None) -> None:
        if now - self._scan_at < interval:
            return
        self._scan_at = now
        self._scanner.request(self._exclude_hwnds(), host, scale=self._dpr())

    def _inputs(self) -> list[tuple[int, int, int, int, int]]:
        return self._scanner.snapshot()

    def _surface_below(
        self,
        feet: float,
        floor_feet: float,
        inputs: list[tuple[int, int, int, int, int]] | None = None,
    ) -> int | None:
        center = self.window.x() + self.window.width() // 2
        if inputs is None:
            inputs = self._inputs()
        return support.surface_below(
            center, feet + 1, floor_feet, self._exclude_hwnds(), inputs, self._dpr()
        )

    def _begin_fall(self, now: float, feet: float, floor_feet: float) -> None:
        surface = self._surface_below(feet, floor_feet)
        self._fall_target = floor_feet if surface is None else float(surface)
        self._flying = True
        self._grounded = False
        self._vy = 0.0
        self.behavior.start_fall(now)

    def _step_flight(self, dt: float, now: float, geometry) -> None:
        dt = min(dt, 0.05)
        x = float(self.window.x())
        y = float(self.window.y())
        left = float(geometry.left())
        right = float(geometry.right() - self.window.width())

        if self._grounded:
            if self._vx:
                x += self._vx * dt
                if x < left:
                    x = left
                    self._vx = physics.reflect_wall(self._vx)
                elif x > right:
                    x = right
                    self._vx = physics.reflect_wall(self._vx)
                self._vx = physics.damp_ground(self._vx, dt)
            lost = False
            if now >= self._support_check_at:
                self._support_check_at = now + 0.12
                feet = y + FEET_Y
                floor_feet = self._feet_floor(geometry)
                if feet >= floor_feet - 2:
                    self._input_host = 0
                else:
                    center = int(round(x)) + self.window.width() // 2
                    inputs = self._inputs()
                    top = support.support_at(
                        center,
                        feet,
                        self._exclude_hwnds(),
                        inputs=inputs,
                        scale=self._dpr(),
                    )
                    host = (
                        support.input_host_at(center, top, inputs)
                        if top is not None
                        else None
                    )
                    self._input_host = host or 0
                    if top is None:
                        lost = True
                        self._grounded = False
                        surface = self._surface_below(feet, floor_feet, inputs)
                        self._fall_target = (
                            floor_feet if surface is None else float(surface)
                        )
                        self.behavior.start_fall(now)
            if not lost and not self._vx:
                self._flying = False
                return
            self.window.move(int(round(x)), int(round(y)))
            return

        previous = self._vy
        result = physics.step_flight(
            x,
            y,
            self._vx,
            self._vy,
            self._fall_target - FEET_Y,
            float(geometry.top()),
            left,
            right,
            dt,
        )
        x, y = result.x, result.y
        self._vx, self._vy = result.vx, result.vy
        if previous < 0.0 <= self._vy:
            surface = self._surface_below(y + FEET_Y, self._feet_floor(geometry))
            if surface is not None:
                self._fall_target = float(surface)
        if result.landed:
            self._grounded = True
            self.behavior.land(now)
            self._support_check_at = now + 0.12
            if not self._vx:
                self._flying = False
        self.window.move(int(round(x)), int(round(y)))

    def _check_support(self, now: float, geometry) -> None:
        if not self.window.isVisible() or self._flying or self.behavior.mode == "drag":
            return
        if now < self._support_check_at:
            return
        self._support_check_at = now + 0.5
        feet = self.window.y() + FEET_Y
        floor_feet = self._feet_floor(geometry)
        if feet >= floor_feet - 2:
            self._input_host = 0
            return
        center = self.window.x() + self.window.width() // 2
        inputs = self._inputs()
        top = support.support_at(
            center,
            feet,
            self._exclude_hwnds(),
            inputs=inputs,
            scale=self._dpr(),
        )
        if top is None:
            self._input_host = 0
            self._begin_fall(now, feet, floor_feet)
        else:
            self._input_host = support.input_host_at(center, top, inputs) or 0

    def _bump_affection(self) -> None:
        if self.memory.total_interactions > 0 and self.memory.total_interactions % 15 == 0:
            self.memory.bump_affection(1)

    def _maybe_name_ask(self, ctx: DialogueContext) -> None:
        if ctx.quiet or self.memory.user_name:
            return
        if self.memory.has_once("name_asked", 3650, ctx.now):
            return
        if self.memory.days_known < 3 and self.memory.total_interactions < 20:
            return
        speech = self.dialogue.alert("name_ask", ctx)
        if speech is not None:
            self._handle_speech(speech, 6500)
            self.memory.mark_once("name_asked", ctx.now)

    def _direct_bubble(self, text: str) -> None:
        if self.window.isVisible():
            self.bubble.enqueue(text, 3000)

    def _hide_review(self) -> None:
        review = getattr(self, "review", None)
        if review is not None:
            review.hide()

    def _open_review(self) -> None:
        if self.review.isVisible():
            self.review.hide()
            return
        now = time.time()
        data = summarize(self.memory, now)
        if self.window.isVisible():
            self.bubble.enqueue(data.opening, 4600, priority=True)
        self.review.show_review(data)
        self.review.move_near(self.window.frameGeometry(), self._screen_geometry())

    def _update_tooltip(self) -> None:
        text = f"{pet_name(self.memory)} · {mood_label(self.config.mood)} · 认识第 {self.memory.days_known} 天"
        if self.companion.phase != "idle":
            remaining = self.companion.remaining(time.time())
            minutes, seconds = divmod(remaining, 60)
            phase = "专注" if self.companion.phase == "focus" else "休息"
            text += f" · {phase} {minutes:02d}:{seconds:02d}"
        self.tray.setToolTip(text)

    def _save_state(self) -> None:
        self._sync_position()
        self._save_snapshots(asdict(self.config), asdict(self.memory))

    def _save_state_sync(self) -> None:
        self._stop_async_saves()
        self._sync_position()
        with self._save_lock:
            self._write_snapshots(asdict(self.config), asdict(self.memory))

    def _write_snapshots(self, config: dict, memory: dict) -> None:
        blocked = getattr(self, "_writes_blocked", ())
        if "config" not in blocked:
            atomic_write_json(CONFIG_PATH, config)
        if "memory" not in blocked:
            atomic_write_json(MEMORY_PATH, memory)

    def _sync_position(self) -> None:
        self.config.x = self.window.x()
        self.config.y = self.window.y()
        self.config.pomodoro.phase = self.companion.phase
        self.config.pomodoro.ends_at = self.companion.ends_at

    def _save_snapshots(self, config: dict, memory: dict) -> None:
        pending_lock = getattr(self, "_pending_lock", None)
        if pending_lock is None:
            # 仅测试里的 __new__ 构造对象会走到这里。
            with self._save_lock:
                self._write_snapshots(config, memory)
            return
        with pending_lock:
            if self._quitting:
                return
            # 只保留最新快照；写线程忙时不再丢这次保存。
            self._pending_save = (config, memory)
            if self._saving:
                return
            self._saving = True
        threading.Thread(target=self._save_worker, daemon=True).start()

    def _save_worker(self) -> None:
        try:
            while True:
                with self._pending_lock:
                    if self._quitting:
                        self._pending_save = None
                        self._saving = False
                        return
                    snapshot = self._pending_save
                    self._pending_save = None
                    if snapshot is None:
                        self._saving = False
                        return
                try:
                    with self._save_lock:
                        self._write_snapshots(*snapshot)
                except Exception:
                    logging.exception("async save failed")
        except Exception:
            logging.exception("save worker failed")
            with self._pending_lock:
                self._saving = False

    def _stop_async_saves(self) -> None:
        pending_lock = getattr(self, "_pending_lock", None)
        if pending_lock is None:
            return
        with pending_lock:
            self._quitting = True
            self._pending_save = None

    def _on_quit(self) -> None:
        try:
            self._save_state_sync()
        except Exception:
            logging.exception("save failed on quit")
        try:
            self._scanner.close()
        except Exception:
            logging.exception("scanner close failed")
        try:
            self.audio.stop()
        except Exception:
            logging.exception("audio stop failed")
        logging.info("pet quit")

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            self._toggle_visibility()

    def _toggle_visibility(self) -> None:
        if self.window.isVisible():
            self._flying = False
            self._grounded = False
            self._vx = 0.0
            self._vy = 0.0
            self.window.hide()
            self.bubble.hide()
            self._hide_review()
        else:
            self.window.show_pet()
            self.window.raise_()

    def _style_menu(self, menu: QMenu) -> None:
        menu.setStyleSheet(MENU_STYLE)

    def _all_actions(self, menu: QMenu):
        for action in menu.actions():
            submenu = action.menu()
            if submenu is not None:
                yield from self._all_actions(submenu)
            else:
                yield action

    def _build_tray_menu(self) -> QMenu:
        menu = QMenu()
        self._style_menu(menu)
        self._populate_menu(menu, full=True)
        menu.aboutToShow.connect(self._sync_menu)
        return menu

    def build_context_menu(self):
        # 右键菜单缓存复用：每次 QMenu(self.window) 都会成为窗口子对象，
        # 不删除会在长时间运行中不断累积。
        menu = getattr(self, "_context_menu", None)
        if menu is not None:
            return menu
        menu = QMenu(self.window)
        self._style_menu(menu)
        self._populate_menu(menu, full=False)
        menu.aboutToShow.connect(lambda: self._sync_menu(menu))
        self._context_menu = menu
        return menu

    def _populate_menu(self, menu: QMenu, full: bool) -> None:
        action = menu.addAction("摸摸头")
        action.triggered.connect(lambda: self._on_clicked("head"))
        action = menu.addAction("说句话")
        action.triggered.connect(self._say_something)
        action = menu.addAction("今天陪得怎么样")
        action.triggered.connect(self._open_review)

        action_menu = menu.addMenu("做点什么")
        self._style_menu(action_menu)
        for group_label, specs in menu_groups():
            group_menu = action_menu.addMenu(group_label)
            self._style_menu(group_menu)
            for spec in specs:
                item = group_menu.addAction(spec.label)
                item.triggered.connect(
                    lambda checked=False, kind=spec.id: self._do_action(kind)
                )

        outfit_menu = menu.addMenu("换衣服")
        self._style_menu(outfit_menu)
        outfit_group = QActionGroup(outfit_menu)
        outfit_group.setExclusive(True)
        for outfit in available_outfits():
            item = outfit_menu.addAction(outfit.label)
            item.setCheckable(True)
            item.setChecked(self.config.outfit == outfit.id)
            item.setData(f"outfit:{outfit.id}")
            outfit_group.addAction(item)
            item.triggered.connect(
                lambda checked=False, value=outfit.id: self._set_outfit(value)
            )

        pomo_menu = menu.addMenu("一起专注")
        self._style_menu(pomo_menu)
        info = pomo_menu.addAction(self._pomo_info_text())
        info.setEnabled(False)
        info.setData("pomo_info")
        pomo_menu.addSeparator()
        item = pomo_menu.addAction("开始专注")
        item.triggered.connect(self._start_focus)
        item = pomo_menu.addAction("休息五分钟")
        item.triggered.connect(self._start_break)
        item = pomo_menu.addAction("停止")
        item.triggered.connect(self._stop_pomodoro)

        action = menu.addAction("安静一会儿（30 分钟）")
        action.triggered.connect(self._quiet_30)
        action = menu.addAction("给我起个名字")
        action.triggered.connect(self._rename)
        action = menu.addAction("记住这个位置")
        action.triggered.connect(self._set_home)
        action = menu.addAction("回到原位")
        action.triggered.connect(self._go_home)

        settings_menu = menu.addMenu("设置")
        self._style_menu(settings_menu)
        self._add_settings_menu(settings_menu)

        if full:
            menu.addSeparator()
            action = menu.addAction("清空记忆")
            action.triggered.connect(self._clear_memory)

        menu.addSeparator()
        action = menu.addAction("隐藏" if self.window.isVisible() else "显示")
        action.setData("toggle")
        action.triggered.connect(self._toggle_visibility)
        action = menu.addAction("重启")
        action.triggered.connect(self._restart)
        action = menu.addAction("先去睡了")
        action.triggered.connect(self._exit)

    def _add_settings_menu(self, menu: QMenu) -> None:
        action = menu.addAction("允许甩抛")
        action.setCheckable(True)
        action.setChecked(self.config.settings.throwable)
        action.setData("throwable")
        action.triggered.connect(lambda checked=False: self._set_throwable(checked))

        action = menu.addAction("随音乐反应")
        action.setCheckable(True)
        action.setChecked(self.config.settings.music)
        action.setData("music")
        action.triggered.connect(lambda checked=False: self._set_music(checked))

        care_menu = menu.addMenu("关怀提醒")
        self._style_menu(care_menu)
        for label, key in (
            ("定时问候", "greet"),
            ("闭眼休息", "eyes"),
            ("喝水", "water"),
            ("吃饭", "meal"),
        ):
            item = care_menu.addAction(label)
            item.setCheckable(True)
            item.setChecked(getattr(self.config.settings, f"care_{key}"))
            item.setData(f"care_{key}")
            item.triggered.connect(lambda checked=False, key=key: self._set_care(key, checked))

        menu.addSeparator()

        action = menu.addAction("久坐提醒")
        action.setCheckable(True)
        action.setChecked(self.config.settings.sit_reminder)
        action.setData("sit")
        action.triggered.connect(lambda checked=False: self._set_sit(checked))

        action = menu.addAction("整点报时")
        action.setCheckable(True)
        action.setChecked(self.config.settings.hourly_chime)
        action.setData("hourly")
        action.triggered.connect(lambda checked=False: self._set_hourly(checked))

        action = menu.addAction("环境感知")
        action.setCheckable(True)
        action.setChecked(self.config.settings.perception)
        action.setData("perception")
        action.triggered.connect(lambda checked=False: self._set_perception(checked))

        action = menu.addAction("始终置顶")
        action.setCheckable(True)
        action.setChecked(self.config.settings.always_on_top)
        action.setData("always_top")
        action.triggered.connect(lambda checked=False: self._set_always_top(checked))

        action = menu.addAction("开机自动启动")
        action.setCheckable(True)
        action.setChecked(self.config.settings.autostart)
        action.setData("autostart")
        action.triggered.connect(lambda checked=False: self._set_autostart(checked))

        chat_menu = menu.addMenu("话多程度")
        self._style_menu(chat_menu)
        chat_group = QActionGroup(chat_menu)
        chat_group.setExclusive(True)
        for label, value in (("安静", "quiet"), ("正常", "normal"), ("话痨", "chatty")):
            item = chat_menu.addAction(label)
            item.setCheckable(True)
            item.setChecked(self.config.settings.chattiness == value)
            item.setData(f"chattiness:{value}")
            chat_group.addAction(item)
            item.triggered.connect(lambda checked=False, value=value: self._set_chattiness(value))

    def _sync_menu(self, menu: QMenu | None = None) -> None:
        menu = menu or self._tray_menu
        for action in self._all_actions(menu):
            data = action.data()
            if data == "sit":
                action.setChecked(self.config.settings.sit_reminder)
            elif data == "hourly":
                action.setChecked(self.config.settings.hourly_chime)
            elif data == "perception":
                action.setChecked(self.config.settings.perception)
            elif data == "always_top":
                action.setChecked(self.config.settings.always_on_top)
            elif data == "throwable":
                action.setChecked(self.config.settings.throwable)
            elif data == "music":
                action.setChecked(self.config.settings.music)
            elif data in ("care_greet", "care_eyes", "care_water", "care_meal"):
                action.setChecked(getattr(self.config.settings, data))
            elif data == "toggle":
                action.setText("隐藏" if self.window.isVisible() else "显示")
            elif isinstance(data, str) and data.startswith("outfit:"):
                action.setChecked(self.config.outfit == data.split(":", 1)[1])
            elif isinstance(data, str) and data.startswith("chattiness:"):
                action.setChecked(self.config.settings.chattiness == data.split(":", 1)[1])
            elif data == "pomo_info":
                action.setText(self._pomo_info_text())

    def _pomo_info_text(self) -> str:
        if self.companion.phase == "idle":
            return "空闲"
        remaining = self.companion.remaining(time.time())
        minutes, seconds = divmod(remaining, 60)
        phase = "专注" if self.companion.phase == "focus" else "休息"
        return f"{phase} · {minutes:02d}:{seconds:02d}"

    def _set_outfit(self, outfit: str) -> None:
        if outfit not in available_ids() or outfit == self.config.outfit:
            return
        self.config.outfit = outfit
        self.window.set_outfit(outfit)
        event = {
            "maid": "outfit_maid",
            "casual": "outfit_casual",
        }.get(outfit, "outfit_change")
        self.behavior.express("sparkle", time.time(), 1.4)
        self._speak(event, self._context(time.time()), force=True)
        self._save_state()

    def _start_focus(self) -> None:
        now = time.time()
        alert = self.companion.start_focus(now)
        self.behavior.start_action("read", now, quiet=True)
        self._alert_speak(alert, self._context(now))
        self._save_state()

    def _start_break(self) -> None:
        now = time.time()
        alert = self.companion.start_break(now)
        self.behavior.start_action("stretch", now, quiet=True)
        self._alert_speak(alert, self._context(now))
        self._save_state()

    def _stop_pomodoro(self) -> None:
        now = time.time()
        self.companion.stop()
        self._alert_speak(Alert("pomo_stop", "pomo_stop"), self._context(now))
        self._save_state()

    def _set_sit(self, checked: bool) -> None:
        self.config.settings.sit_reminder = checked
        self.companion.sit_enabled = checked
        if checked:
            self.companion.reset_sit(time.time())
        self._save_state()
        self._direct_bubble("好，我会记得提醒你。" if checked else "好，那我不提醒了。")

    def _set_hourly(self, checked: bool) -> None:
        self.config.settings.hourly_chime = checked
        self.companion.hourly_enabled = checked
        self._save_state()
        self._direct_bubble("整点我会说一声。" if checked else "好，不报时了。")

    def _set_perception(self, checked: bool) -> None:
        self.config.settings.perception = checked
        self.perception.set_enabled(checked)
        self._save_state()
        event = "perception_on" if checked else "perception_off"
        self._speak(event, self._context(time.time()), force=True)

    def _set_always_top(self, checked: bool) -> None:
        self.config.settings.always_on_top = checked
        self.window.set_always_on_top(checked)
        self._save_state()

    def _set_autostart(self, checked: bool) -> None:
        if not autostart.set_enabled(checked):
            self._direct_bubble("开机启动没设置成功。")
            return
        self.config.settings.autostart = checked
        self._save_state()
        self._direct_bubble(
            "好，开机我会自己出来。" if checked else "好，开机不自动出来了。"
        )

    def _set_throwable(self, checked: bool) -> None:
        self.config.settings.throwable = checked
        self._save_state()
        self._direct_bubble("可以甩了。" if checked else "好，那我不飞了。")

    def _set_music(self, checked: bool) -> None:
        self.config.settings.music = checked
        if checked:
            self.audio.start()
        else:
            self.audio.stop()
            self._music = MusicState()
            self._music_was_active = False
        self._save_state()
        self._direct_bubble("好，放歌吧。" if checked else "那我不晃了。")

    def _set_care(self, key: str, checked: bool) -> None:
        flag = f"care_{key}"
        if not hasattr(self.config.settings, flag):
            return
        setattr(self.config.settings, flag, checked)
        now = time.time()
        if key == "greet":
            self.care.set_greet(checked, now)
        elif key == "eyes":
            self.care.set_eyes(checked, now)
        elif key == "water":
            self.care.set_water(checked, now)
        else:
            self.care.set_meal(checked)
        self._save_state()
        messages = {
            "greet": ("好，到点我会打招呼。", "好，那我不打招呼了。"),
            "eyes": ("每半小时提醒你闭眼。", "好，眼睛你自己看着办。"),
            "water": ("每小时提醒你喝水。", "好，那我不催了。"),
            "meal": ("到饭点我会喊你。", "好，那你自己记得吃。"),
        }
        on, off = messages[key]
        self._direct_bubble(on if checked else off)

    def _set_chattiness(self, value: str) -> None:
        if value not in ("quiet", "normal", "chatty"):
            return
        self.config.settings.chattiness = value
        self._save_state()
        self._speak(f"chattiness_{value}", self._context(time.time()), force=True)

    def _quiet_30(self) -> None:
        self.config.quiet_until = time.time() + 30 * 60
        self._save_state()
        self._speak("quiet", self._context(time.time()), force=True)

    def _set_home(self) -> None:
        self.config.home_x = self.window.x()
        self.config.home_y = self.window.y()
        self._save_state()
        self._direct_bubble("好，这里就是家。")

    def _go_home(self) -> None:
        home_x = self.config.home_x
        home_y = self.config.home_y
        if home_x is not None and home_y is not None:
            # “家”可能在另一块屏幕上，不能用当前窗口所在屏幕去钳制。
            geometry = self._screen_geometry_at(home_x, home_y)
        else:
            geometry = self._screen_geometry()
            home_x = geometry.right() - self.window.width() - 24
            home_y = geometry.bottom() - self.window.height() - 12
        x = max(geometry.left(), min(home_x, geometry.right() - self.window.width()))
        y = max(geometry.top(), min(home_y, geometry.bottom() - self.window.height()))
        self._flying = False
        self._grounded = False
        self._input_host = 0
        self._vx = 0.0
        self._vy = 0.0
        self.window.move(x, y)
        self._support_check_at = 0.0
        self._direct_bubble("回来了。")

    def _rename(self) -> None:
        text, ok = QInputDialog.getText(
            self.window, "给我起个名字", "你想叫我什么？", text=self.memory.pet_name
        )
        if not ok:
            return
        name = text.strip()[:12]
        if not name:
            return
        self.memory.pet_name = name
        self.window.setWindowTitle(name)
        self._save_state()
        self._speak("rename", self._context(time.time()), force=True)
        self._update_tooltip()

    def _clear_memory(self) -> None:
        answer = QMessageBox.question(
            self.window,
            "清空记忆",
            "要清空我们认识以来的记录吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        old_name = self.memory.pet_name
        now = time.time()
        self._hide_review()
        self.memory = Memory(pet_name=old_name)
        self.memory.touch_session(now)
        self.memory.mark_greeted(now)
        self.dialogue = DialogueEngine(LINES, self.memory)
        self._was_new = False
        self._first_greeted = True
        self._save_state()
        self._speak("memory_cleared", self._context(now), force=True)
        self._update_tooltip()

    def _exit(self) -> None:
        self._speak("exit", self._context(time.time()), force=True, hold=2400)
        QTimer.singleShot(3000, self._finish_exit)

    def _finish_exit(self) -> None:
        self._save_state_sync()
        self.bubble.hide()
        self._hide_review()
        self.window.hide()
        self.tray.hide()
        self.qt_app.quit()

    def _restart(self) -> None:
        self._save_state_sync()
        if not restart.spawn(os.getpid()):
            return
        self.bubble.hide()
        self._hide_review()
        self.window.hide()
        self.tray.hide()
        self.qt_app.quit()


def configure_logging() -> None:
    handlers: list[logging.Handler] = []
    targets = [LOG_PATH, Path(tempfile.gettempdir()) / "ClaudePet" / "pet.log"]
    for target in targets:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            handlers.append(
                RotatingFileHandler(
                    target,
                    maxBytes=1_000_000,
                    backupCount=3,
                    encoding="utf-8",
                )
            )
            break
        except OSError:
            continue
    if not handlers:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.INFO,
        handlers=handlers,
        force=True,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _parse_wait_pid(argv: list[str]) -> int | None:
    for index, arg in enumerate(argv):
        if arg == "--wait-pid" and index + 1 < len(argv):
            try:
                return int(argv[index + 1])
            except ValueError:
                return None
    return None


def main() -> int:
    configure_logging()
    wait_pid = _parse_wait_pid(sys.argv)
    if wait_pid is not None:
        restart.wait_for_exit(wait_pid)
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("ClaudePet")
    app.setFont(QFont("Microsoft YaHei UI", 9))

    def excepthook(exc_type, exc_value, exc_tb):
        logging.error("uncaught exception", exc_info=(exc_type, exc_value, exc_tb))

    sys.excepthook = excepthook
    pet = PetApp(app)
    if pet.aborted:
        return 0
    return app.exec()
