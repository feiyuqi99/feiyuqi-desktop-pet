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
_IDLE_TOTAL = sum(IDLE_DURATIONS)
WALK_STEP = 0.15


class FrameAnimation:
    def __init__(self, folder: Path | None = None) -> None:
        self._folder = folder or FRAME_DIR
        self._idle: list[QPixmap] = []
        self._walk: list[QPixmap] = []
        self._loaded = False
        self._mode = ""
        self._t = 0.0
        self._step = WALK_STEP

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        self._idle = self._load(self._folder, "idle", 2)
        self._walk = self._load(self._folder, "walk", 4)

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
        self._ensure_loaded()
        return bool(self._idle and self._walk)

    def frame_count(self, mode: str) -> int:
        return len(self._frames(mode))

    def _frames(self, mode: str) -> list[QPixmap]:
        self._ensure_loaded()
        return self._walk if mode == "walk" else self._idle

    def mode_for(self, outfit: str, state: PetState) -> str | None:
        if outfit != "casual" or not self.available:
            return None
        if state.ambient:
            return None
        if state.mode in ("sleep", "nap", "drag", "fall"):
            return None
        if state.zzz or state.frame == "happy":
            return None
        # “走两步/踏步”本身就是走路动作，即使 Behavior 给它配了 happy
        # 表情，也应该继续用逐帧走路，避免切回 rig 造成画风跳变。
        if state.action in ("walk", "march"):
            return "walk"
        if state.expression != "neutral":
            return None
        if abs(state.move_speed) > 1.5:
            return "walk"
        if state.action == "":
            return "idle"
        return None

    def reset(self) -> None:
        self._mode = ""
        self._t = 0.0

    def advance(self, dt: float, mode: str, speed: float = 0.0) -> None:
        if mode != self._mode:
            self._mode = mode
            self._t = 0.0
        else:
            self._t += max(0.0, dt)
        if mode == "walk":
            # 迈步频率跟移动速度走，避免慢走时脚步“拖地”、快走时像滑行。
            pace = abs(speed)
            self._step = (
                WALK_STEP
                if pace < 1.0
                else max(0.11, min(0.20, WALK_STEP * 60.0 / pace))
            )

    def _index(self, mode: str) -> int:
        frames = self._frames(mode)
        if not frames:
            return 0
        if mode == "walk":
            return int(self._t / self._step) % len(frames)
        total = _IDLE_TOTAL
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