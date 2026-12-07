"""多个渲染类测试共用的离屏画布工具。"""
from __future__ import annotations

from PySide6.QtGui import QImage

from pet.window import PetWindow


def render(window: PetWindow) -> QImage:
    image = QImage(window.width(), window.height(), QImage.Format_ARGB32)
    image.fill(0)
    window.render(image)
    return image


def diff_count(first: QImage, second: QImage) -> int:
    return sum(
        1
        for y in range(first.height())
        for x in range(first.width())
        if first.pixel(x, y) != second.pixel(x, y)
    )
