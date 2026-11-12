from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter, QPixmap

if TYPE_CHECKING:
    from .behavior import PetState

FRAME_DIR = Path(__file__).resolve().parent.parent / "assets" / "sprites" / "casual" / "anim"
# 帧画布几何（见 tools/rebuild_casual_frames.py）：256x298 画布、脚底在 y=282。
# 画布像素 -> 屏幕像素 0.8333，一个画布像素等价于旧 128 画布的半个像素，
# 所以整只宠物在屏幕上的尺寸与旧帧完全一致，只是分辨率翻倍。
FRAME_CANVAS = (256, 298)
FRAME_GROUND = 282
FRAME_SCALE = 200.0 / 240.0
FRAME_RECT = QRectF(
    -FRAME_CANVAS[0] / 2 * FRAME_SCALE,
    -FRAME_GROUND * FRAME_SCALE,
    FRAME_CANVAS[0] * FRAME_SCALE,
    FRAME_CANVAS[1] * FRAME_SCALE,
)
IDLE_DURATIONS = (1.6, 0.45)
WALK_STEP = 0.15


class FrameAnimation:
    def __init__(self, folder: Path | None = None) -> None:
        base = folder or FRAME_DIR
        self._idle = self._load(base, "idle", 2)
        self._walk = self._load(base, "walk", 4)
        self._mode = ""
        self._t = 0.0

    @staticmethod
    def _load(folder: Path, prefix: str, count: int) -> list[QPixmap]:
        frames = []
        for index in range(1, count + 1):
            pixmap = QPixmap(str(folder / f"{prefix}_{index}.png"))
            if not pixmap.isNull():
                frames.append(pixmap)
        return frames

    @property
    def available(self) -> bool:
        return bool(self._idle and self._walk)

    def frame_count(self, mode: str) -> int:
        return len(self._frames(mode))

    def _frames(self, mode: str) -> list[QPixmap]:
        return self._walk if mode == "walk" else self._idle

    def mode_for(self, outfit: str, state: PetState) -> str | None:
        if outfit != "casual" or not self.available:
            return None
        if state.mode in ("sleep", "nap", "drag", "fall"):
            return None
        if state.zzz or state.frame == "happy" or state.expression != "neutral":
            return None
        if state.action in ("walk", "march") or abs(state.move_speed) > 1.5:
            return "walk"
        if state.action == "":
            return "idle"
        return None

    def reset(self) -> None:
        self._mode = ""
        self._t = 0.0

    def advance(self, dt: float, mode: str) -> None:
        if mode != self._mode:
            self._mode = mode
            self._t = 0.0
        else:
            self._t += max(0.0, dt)

    def _index(self, mode: str) -> int:
        frames = self._frames(mode)
        if not frames:
            return 0
        if mode == "walk":
            return int(self._t / WALK_STEP) % len(frames)
        total = sum(IDLE_DURATIONS)
        elapsed = self._t % total
        return min(1 if elapsed >= IDLE_DURATIONS[0] else 0, len(frames) - 1)

    def frame_name(self, mode: str) -> str:
        return f"{mode}_{self._index(mode) + 1}"

    def pixmap(self, mode: str) -> QPixmap:
        frames = self._frames(mode)
        if not frames:
            return QPixmap()
        return frames[self._index(mode)]

    def draw(self, painter: QPainter, mode: str) -> None:
        pixmap = self.pixmap(mode)
        if pixmap.isNull():
            return
        painter.drawPixmap(FRAME_RECT, pixmap, QRectF(0, 0, pixmap.width(), pixmap.height()))