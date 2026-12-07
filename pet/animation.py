from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPixmap

from .outfits import available_ids
from .sizes import (  # noqa: F401  重新导出，调用方可以只 import animation
    DEFAULT_PET_SIZE,
    PET_SIZE_LABELS,
    PET_SIZES,
    pet_scale,
    pet_size_kind,
)

SPRITE_DIR = Path(__file__).resolve().parent.parent / "assets" / "sprites"
SPRITE_SIZE = 512
DISPLAY_SCALE = 0.4
DRAW_SIZE = SPRITE_SIZE * DISPLAY_SCALE
# 逐帧走路时人物最高会抬到脚底上方约 231 px（跨步 + 走路图本身头更大），
# 窗口顶部要多留这段空间，否则 walk_1/walk_2 的头发会被窗口上沿切掉。
FRAME_HEAD_ROOM = 40.0
FEET_Y = 500 * DISPLAY_SCALE + FRAME_HEAD_ROOM
WINDOW_WIDTH = 248
WINDOW_HEIGHT = int(FEET_Y) + 16
FEET_X = WINDOW_WIDTH / 2

# 体型档位：定义在 sizes.py（不依赖 Qt），这里重新导出方便调用方只 import animation。
BODY_HEIGHT = 460


def body_height(kind_or_scale: str | float) -> float:
    """该档位下角色在屏幕上的可见身高（像素）。"""
    k = pet_scale(kind_or_scale) if isinstance(kind_or_scale, str) else kind_or_scale
    return BODY_HEIGHT * DISPLAY_SCALE * k


OUTFITS = available_ids()
FRAMES = ("idle", "blink", "happy")

HEAD = "head"
FACE = "face"
BODY = "body"
HAND = "hand"
SKIRT = "skirt"
FEET = "feet"

SPRITE_FEET_X = 256
SPRITE_FEET_Y = 500
# 精灵画布 512x512、脚底在 (256, 500)。painter 空间里把脚底放在原点：精灵像素 p
# 落到 (p - 脚底) * DISPLAY_SCALE，窗口再把原点摆到地面线 FEET_Y。图层、道具、
# 表情、点击判定都按这一份来，别再各自拿 FEET_Y 当画布锚点（会差出 HEAD_ROOM）。
SPRITE_SLOT = QRectF(
    -SPRITE_FEET_X * DISPLAY_SCALE,
    -SPRITE_FEET_Y * DISPLAY_SCALE,
    DRAW_SIZE,
    DRAW_SIZE,
)
HAND_SPOTS = ((174, 330, 30), (338, 330, 30))
# 眨眼帧左眼区域，眨眼帧在这里只会比 idle 多一层闭眼；必须完整盖住每套的左眼。
WINK_BOX = (174, 158, 68, 82)


def part_at(sx: int, sy: int) -> str:
    if sy >= 412:
        return FEET
    for hx, hy, radius in HAND_SPOTS:
        if (sx - hx) ** 2 + (sy - hy) ** 2 <= radius**2:
            return HAND
    if sy >= 345:
        return SKIRT
    if sy >= 248:
        return HAND if abs(sx - 256) > 96 else BODY
    if sy >= 150:
        return FACE if abs(sx - 256) <= 74 else HEAD
    return HEAD


class SpriteLibrary:
    def __init__(self) -> None:
        self._cache: dict[tuple[str, str], QPixmap] = {}
        self._images: dict[tuple[str, str], QImage] = {}
        self._winks: dict[str, tuple[QImage, int, int] | None] = {}
        self.missing: list[str] = []

    def preload(self, outfit: str | None = None) -> None:
        outfits = OUTFITS if outfit is None else (outfit,)
        for current in outfits:
            for frame in FRAMES:
                self.get(current, frame)

    def path_for(self, outfit: str, frame: str) -> Path:
        path = SPRITE_DIR / outfit / f"{frame}.png"
        if not path.exists():
            self.missing.append(str(path))
            logging.warning("sprite missing: %s", path)
            path = SPRITE_DIR / outfit / "idle.png"
        if not path.exists():
            path = SPRITE_DIR / "maid" / "idle.png"
        return path

    def get(self, outfit: str, frame: str) -> QPixmap:
        key = (outfit, frame)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        path = self.path_for(outfit, frame)
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            logging.error("sprite failed to load: %s", path)
            pixmap = QPixmap(int(round(DRAW_SIZE)), int(round(DRAW_SIZE)))
            pixmap.fill(0)
        else:
            pixmap = pixmap.scaled(
                int(round(DRAW_SIZE)),
                int(round(DRAW_SIZE)),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
        self._cache[key] = pixmap
        return pixmap

    def image(self, outfit: str, frame: str) -> QImage:
        key = (outfit, frame)
        cached = self._images.get(key)
        if cached is not None:
            return cached
        image = QImage(str(self.path_for(outfit, frame)))
        if image.isNull():
            image = QImage(SPRITE_SIZE, SPRITE_SIZE, QImage.Format_RGBA8888)
            image.fill(0)
        self._images[key] = image
        return image

    def wink_patch(self, outfit: str) -> tuple[QImage, int, int] | None:
        if outfit in self._winks:
            return self._winks[outfit]
        image = self.image(outfit, "blink")
        x, y, width, height = WINK_BOX
        patch = None
        if not image.isNull():
            patch = (image.copy(x, y, width, height), x, y)
        self._winks[outfit] = patch
        return patch

    def alpha_at(self, outfit: str, frame: str, sx: int, sy: int) -> int:
        if not (0 <= sx < SPRITE_SIZE and 0 <= sy < SPRITE_SIZE):
            return 0
        return self.image(outfit, frame).pixelColor(sx, sy).alpha()
