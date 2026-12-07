"""整身动作帧：有些装扮的分层手臂切图会有硬接缝，直接用整身帧更干净。

播放规则（2026-12 修「动作一块一块」）：
- 元数据里的 ``fps`` 是素材的真实帧率，播放必须按它走；以前按动作时长均分
  8 帧，挥手 2 秒 = 4fps、呼吸 3.6 秒 = 2.2fps，看起来就是幻灯片。
- ``loop=true``（呼吸）按 fps 一直循环；``loop=false``（挥手/鼓掌）按 fps
  跑完整数轮，跑完停在最后一帧（那一帧就是收手/中性姿态）。挥手 2 秒正好
  两轮，鼓掌 2.2 秒两轮多一点，多出的时间落在末帧上，不会僵在半举手的姿势。
- 每帧末尾 40% 的时间里，把下一帧以最多 35% 的不透明度叠上来，把 8fps 的
  硬切磨成连续过渡；当前帧保持不透明，两张图重叠处不会因为半透明而透底。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter, QPixmap

FRAME_ROOT = Path(__file__).resolve().parent.parent / "assets" / "sprites"
DEFAULT_FPS = 8.0
# 帧尾用于混合的比例，以及最多叠多浓的下一帧。
BLEND_TAIL = 0.40
BLEND_MAX = 0.35


def _frame_order(path: Path) -> tuple[int, str]:
    """按文件名里的数字排序，兼容 1.png 与 frame_01.png，避免 10 排在 2 前面。"""
    match = re.search(r"(\d+)", path.stem)
    number = int(match.group(1)) if match else 10**9
    return number, path.name


@dataclass(frozen=True)
class FrameSample:
    frame: QPixmap
    next_frame: QPixmap | None = None
    mix: float = 0.0
    index: int = 0


class ActionFrames:
    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root or FRAME_ROOT)
        self._cache: dict[tuple[str, str], list[QPixmap]] = {}
        self._meta: dict[tuple[str, str], dict] = {}

    def frames(self, outfit: str, action: str) -> list[QPixmap]:
        key = (outfit, action)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        folder = self.root / outfit / "actions" / action
        frames: list[QPixmap] = []
        if folder.is_dir():
            for path in sorted(folder.glob("*.png"), key=_frame_order):
                pixmap = QPixmap(str(path))
                if not pixmap.isNull():
                    frames.append(pixmap)
        self._cache[key] = frames
        return frames

    def meta(self, outfit: str, action: str) -> dict:
        key = (outfit, action)
        cached = self._meta.get(key)
        if cached is not None:
            return cached
        meta: dict = {}
        path = self.root / outfit / "actions" / action / "meta.json"
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                meta = raw
        except (OSError, ValueError):
            meta = {}
        self._meta[key] = meta
        return meta

    def available(self, outfit: str, action: str) -> bool:
        return bool(self.frames(outfit, action))

    def fps(self, outfit: str, action: str) -> float:
        try:
            value = float(self.meta(outfit, action).get("fps", DEFAULT_FPS))
        except (TypeError, ValueError):
            value = DEFAULT_FPS
        return value if value > 0.5 else DEFAULT_FPS

    def loops(self, outfit: str, action: str) -> bool:
        return bool(self.meta(outfit, action).get("loop", False))

    def sample(
        self,
        outfit: str,
        action: str,
        progress: float,
        duration: float,
    ) -> FrameSample | None:
        frames = self.frames(outfit, action)
        if not frames:
            return None
        count = len(frames)
        progress = max(0.0, min(1.0, progress))
        fps = self.fps(outfit, action)
        elapsed = max(0.0, duration) * progress
        if duration <= 0:
            position = progress * count
        elif self.loops(outfit, action):
            position = (elapsed * fps) % count
        else:
            native = count / fps
            cycles = max(1, round(duration / native))
            if elapsed >= native * cycles:
                position = count - 1e-6  # 跑完停在中性末帧
            else:
                position = min(count - 1e-6, (elapsed * fps) % count)
        position = min(count - 1e-6, max(0.0, position))
        index = int(position)
        frac = position - index
        if frac > 1.0 - BLEND_TAIL:
            mix = ((frac - (1.0 - BLEND_TAIL)) / BLEND_TAIL) * BLEND_MAX
            following = index + 1
            if following < count:
                return FrameSample(frames[index], frames[following], mix, index)
            if self.loops(outfit, action) and count > 1:
                return FrameSample(frames[index], frames[0], mix, index)
        return FrameSample(frames[index], None, 0.0, index)

    def pixmap(self, outfit: str, action: str, progress: float) -> QPixmap | None:
        """兼容旧调用：只要当前帧，不做过渡。"""
        sample = self.sample(outfit, action, progress, 0.0)
        return sample.frame if sample is not None else None

    @staticmethod
    def draw(painter: QPainter, slot: QRectF, pixmap: QPixmap) -> None:
        painter.drawPixmap(slot, pixmap, QRectF(0, 0, pixmap.width(), pixmap.height()))
