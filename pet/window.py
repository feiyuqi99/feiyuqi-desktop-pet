from __future__ import annotations

import math
import time
from collections import deque
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import QWidget

from .actionframes import ActionFrames
from .animation import (
    DISPLAY_SCALE,
    FEET_X,
    FEET_Y,
    SPRITE_FEET_X,
    SPRITE_FEET_Y,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
    SpriteLibrary,
    part_at,
)
from .behavior import PetState
from .frameanim import FrameAnimation
from .painting import PaintingMixin
from .rig import RigLibrary, Spring
from .win_effects import apply_clean_window

ICON_PATH = Path(__file__).resolve().parent.parent / "assets" / "icons" / "pet.ico"


# noinspection PyPep8Naming
class PetWindow(PaintingMixin, QWidget):
    clicked = Signal(str)
    double_clicked = Signal()
    drag_started = Signal()
    drag_finished = Signal(float, float)
    interacted = Signal()

    def __init__(self, sprites: SpriteLibrary, menu_factory=None) -> None:
        super().__init__(
            None,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint,
        )
        self.sprites = sprites
        self.menu_factory = menu_factory
        self.state = PetState()
        self.outfit = "maid"
        self._hover_tilt = 0.0
        self._hover_target = 0.0
        self._hover_spring = Spring()
        self._dragging = False
        self._double = False
        self._pending_part = "body"
        self._press_global = QPoint()
        self._drag_offset = QPoint()
        self._moves: deque[tuple[float, QPoint]] = deque()
        self._rig_library = RigLibrary()
        # 初始 rig 由 set_outfit/App 决定；不要在构造函数里固定加载 maid，
        # 否则配置是便服时会白解码一套 rig。
        self._rig = None
        self._frame_anim = FrameAnimation()
        self._action_frames = ActionFrames()
        self._last_paint = time.monotonic()

        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAutoFillBackground(False)
        self.setFocusPolicy(Qt.NoFocus)
        self.setMouseTracking(True)
        # 体型：_ui_scale 是相对基准画布（DISPLAY_SCALE=0.4）的倍率，
        # 绘制时整体按它缩放，脚底落在 _feet_x/_feet_y。
        self._ui_scale = 1.0
        self._feet_x = FEET_X
        self._feet_y = FEET_Y
        self.setFixedSize(WINDOW_WIDTH, WINDOW_HEIGHT)
        self.setWindowTitle("小橘")
        if ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(ICON_PATH)))

        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.timeout.connect(self._emit_click)

    def apply_state(self, state: PetState) -> None:
        self.state = state
        self.update()

    def step_hover(self, dt: float) -> float:
        self._hover_tilt = self._hover_spring.step(
            dt, self._hover_target, stiffness=60.0, damping=12.0, limit=2.5
        )
        return self._hover_tilt

    def set_outfit(self, outfit: str) -> None:
        self.outfit = outfit
        self._rig = self._rig_library.get(outfit)
        self.update()

    def set_always_on_top(self, enabled: bool) -> None:
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, enabled)
        if visible:
            self.show()
            self.raise_()

    def show_pet(self) -> None:
        self.show()
        self.raise_()

    @property
    def ui_scale(self) -> float:
        return self._ui_scale

    def uses_action_frames(self) -> bool:
        """当前是否在播整身逐帧动作（决定要不要临时提刷新率）。"""
        action = self.state.action
        return bool(action) and self._action_frames.available(self.outfit, action)

    @property
    def feet_x(self) -> float:
        return self._feet_x

    @property
    def feet_y(self) -> float:
        """窗口顶边到脚底的像素距离，随体型缩放。"""
        return self._feet_y

    def set_pet_scale(self, scale: float, keep_feet: bool = True) -> None:
        """切换体型。keep_feet=True 时保持脚底在屏幕上的位置不动，只改窗口大小。"""
        scale = max(0.5, min(1.6, float(scale)))
        if abs(scale - self._ui_scale) < 1e-3:
            return
        old_center = self.x() + self.width() / 2.0
        old_feet = self.y() + self._feet_y
        self._ui_scale = scale
        width = max(120, round(WINDOW_WIDTH * scale))
        height = max(120, round(WINDOW_HEIGHT * scale))
        self._feet_x = width / 2.0
        self._feet_y = FEET_Y * scale
        self.setFixedSize(width, height)
        if keep_feet:
            self.move(round(old_center - width / 2.0), round(old_feet - self._feet_y))
        self.update()

    def part_at_position(self, pos: QPointF) -> str | None:
        k = self._ui_scale
        y = pos.y() - self.state.hop * k
        sx = int(round(SPRITE_FEET_X + (pos.x() - self._feet_x) / (DISPLAY_SCALE * k)))
        sy = int(round(SPRITE_FEET_Y + (y - self._feet_y) / (DISPLAY_SCALE * k)))
        if self.sprites.alpha_at(self.outfit, "idle", sx, sy) < 24:
            return None
        return part_at(sx, sy)

    def drag_velocity(self) -> tuple[float, float]:
        now = time.monotonic()
        while self._moves and now - self._moves[0][0] > 0.15:
            self._moves.popleft()
        if len(self._moves) < 2:
            return 0.0, 0.0
        t0, p0 = self._moves[0]
        t1, p1 = self._moves[-1]
        dt = max(0.001, t1 - t0)
        return (p1.x() - p0.x()) / dt, (p1.y() - p0.y()) / dt

    def _emit_click(self) -> None:
        self.clicked.emit(self._pending_part)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._click_timer.stop()
            self._double = False
            self._press_global = event.globalPosition().toPoint()
            self._drag_offset = self._press_global - self.pos()
            self._dragging = False
            self._moves.clear()
            self._moves.append((time.monotonic(), self._press_global))
            self.interacted.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.LeftButton:
            global_pos = event.globalPosition().toPoint()
            if not self._dragging:
                delta = global_pos - self._press_global
                if math.hypot(delta.x(), delta.y()) > 5:
                    self._dragging = True
                    self._hover_target = 0.0
                    self.setCursor(Qt.ClosedHandCursor)
                    self.drag_started.emit()
            if self._dragging:
                target = global_pos - self._drag_offset
                screen = QGuiApplication.screenAt(global_pos) or QGuiApplication.primaryScreen()
                geometry = screen.availableGeometry()
                x = max(geometry.left(), min(target.x(), geometry.right() - self.width()))
                y = max(geometry.top(), min(target.y(), geometry.bottom() - self.height()))
                self.move(x, y)
                self._moves.append((time.monotonic(), global_pos))
                while self._moves and time.monotonic() - self._moves[0][0] > 0.15:
                    self._moves.popleft()
                self.update()
                event.accept()
                return
        else:
            self._hover_target = max(
                -2.5, min(2.5, (event.position().x() - WINDOW_WIDTH / 2) / (WINDOW_WIDTH / 2) * 2.5)
            )
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            if self._dragging:
                vx, vy = self.drag_velocity()
                self._dragging = False
                self.setCursor(Qt.ArrowCursor)
                self.drag_finished.emit(vx, vy)
            elif self._double:
                self._double = False
            else:
                part = self.part_at_position(event.position())
                if part is not None:
                    self._pending_part = part
                    self._click_timer.start(220)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            if self.part_at_position(event.position()) is None:
                event.accept()
                return
            self._click_timer.stop()
            self._double = True
            self.double_clicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event) -> None:
        self.interacted.emit()
        if self.menu_factory is not None:
            menu = self.menu_factory()
            if menu is not None:
                menu.exec(event.globalPos())
            event.accept()
            return
        super().contextMenuEvent(event)

    def enterEvent(self, event) -> None:
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_target = 0.0
        self.update()
        super().leaveEvent(event)

    def closeEvent(self, event) -> None:
        event.ignore()
        self.hide()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_clean_window(int(self.winId()))
