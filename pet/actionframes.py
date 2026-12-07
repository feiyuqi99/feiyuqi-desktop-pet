"""整身动作帧：有些装扮的分层手臂切图会有硬接缝，直接用整身帧更干净。"""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter, QPixmap

FRAME_ROOT = Path(__file__).resolve().parent.parent / "assets" / "sprites"


def _frame_order(path: Path) -> tuple[int, str]:
    """按文件名里的数字排序，兼容 1.png 与 frame_01.png，避免 10 排在 2 前面。"""
    match = re.search(r"(\d+)", path.stem)
    number = int(match.group(1)) if match else 10**9
    return number, path.name


class ActionFrames:
    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root or FRAME_ROOT)
        self._cache: dict[tuple[str, str], list[QPixmap]] = {}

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

    def available(self, outfit: str, action: str) -> bool:
        return bool(self.frames(outfit, action))

    def pixmap(self, outfit: str, action: str, progress: float) -> QPixmap | None:
        frames = self.frames(outfit, action)
        if not frames:
            return None
        progress = max(0.0, min(0.999999, progress))
        return frames[int(progress * len(frames))]

    @staticmethod
    def draw(painter: QPainter, slot: QRectF, pixmap: QPixmap) -> None:
        painter.drawPixmap(slot, pixmap, QRectF(0, 0, pixmap.width(), pixmap.height()))
