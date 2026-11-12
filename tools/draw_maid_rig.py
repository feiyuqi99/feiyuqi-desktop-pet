"""用代码画一套女仆装分层素材（替代手绘 cut-out）。

为什么要有这个：现有 `assets/rig/maid/` 是画家把一张立绘硬切成 6 层，
图层动一下就露出切边（撕裂）。这里改成**程序化建模**——同一套几何参数
分别渲染成 9 张图层，位置天然一致，而且每个图层可以按需画"超出可见范围"的
部分（脖子、肩头、手臂根部），转动时不会露出空档。

输出（512x512、透明底，坐标契约与本目录 rig.json 一致）：
    legs  body  left_arm  side_hair
    head_idle  head_blink  head_happy
    arm_up  arm_up_high
用法：
    .venv/Scripts/python.exe tools/draw_maid_rig.py            # 写 assets/rig/maid_v2/
    .venv/Scripts/python.exe tools/draw_maid_rig.py --preview  # 只出 _out/ 预览
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen

CANVAS = 512
CENTRE = 256.0
# 头：颅骨椭圆（对应原素材 head bbox 131..381 / 40..269）
SKULL = (CENTRE, 152.0, 108.0, 112.0)  # cx, cy, rx, ry
CHIN = 268.0
EYE_Y = 204.0
EYE_DX = 36.0

HAIR = QColor("#F7944A")
HAIR_DARK = QColor("#E27C31")
HAIR_LIGHT = QColor("#FFB478")
SKIN = QColor("#FDEAD5")
SKIN_DARK = QColor("#F5D2B2")
WHITE = QColor("#FCF1E2")
WHITE_SHADE = QColor("#E6D4BC")
DARK = QColor("#3E312B")
DARK_LIGHT = QColor("#57443C")
GOLD = QColor("#E8A33D")
GOLD_DEEP = QColor("#C4801C")
GOLD_LIGHT = QColor("#F7CE7C")
BROWN = QColor("#5A4033")
EYE = QColor("#E0902B")
EYE_DEEP = QColor("#A85C12")
BLUSH = QColor(246, 160, 132, 130)

ROOT = Path(__file__).resolve().parent.parent
DST = ROOT / "assets" / "rig" / "maid_v2"


# ---------------------------------------------------------------- 画图小工具
def canvas() -> QImage:
    image = QImage(CANVAS, CANVAS, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    return image


def painter_on(image: QImage) -> QPainter:
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing, True)
    return p


def pen(width: float = 3.4, color: QColor | None = None) -> QPen:
    qp = QPen(color or BROWN)
    qp.setWidthF(width)
    qp.setJoinStyle(Qt.RoundJoin)
    qp.setCapStyle(Qt.RoundCap)
    return qp


def fill(p: QPainter, path: QPainterPath, color: QColor,
         outline: QColor | None = BROWN, width: float = 3.4) -> None:
    p.setPen(pen(width, outline) if outline else Qt.NoPen)
    p.setBrush(color)
    p.drawPath(path)


def stroke(p: QPainter, path: QPainterPath, color: QColor, width: float = 3.0) -> None:
    p.setPen(pen(width, color))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)


def blob(cx: float, cy: float, rx: float, ry: float) -> QPainterPath:
    path = QPainterPath()
    path.addEllipse(QPointF(cx, cy), rx, ry)
    return path


def skull_point(theta: float, grow: float = 0.0) -> QPointF:
    cx, cy, rx, ry = SKULL
    return QPointF(cx + math.cos(theta) * (rx + grow), cy - math.sin(theta) * (ry + grow))


# ---------------------------------------------------------------- 头
def face_path() -> QPainterPath:
    """脸：上缘藏在刘海里，两侧收到下巴。"""
    path = QPainterPath()
    path.moveTo(CENTRE, 96)
    path.cubicTo(199, 96, 175, 130, 174, 178)
    path.cubicTo(173, 222, 200, 252, CENTRE, CHIN)
    path.cubicTo(312, 252, 339, 222, 338, 178)
    path.cubicTo(337, 130, 313, 96, CENTRE, 96)
    path.closeSubpath()
    return path


def back_hair_path() -> QPainterPath:
    """颅后头发：比脸大一圈的椭圆 + 两撮垂在颈侧的尖角。"""
    cx, cy, rx, ry = SKULL
    path = QPainterPath()
    path.addEllipse(QPointF(cx, cy + 4), rx + 4, ry + 4)
    # 颈侧两撮（藏在身体后面，头转开时兜底）
    for sign in (-1, 1):
        tip = QPainterPath()
        base_x = CENTRE + sign * 96
        tip.moveTo(base_x, 214)
        tip.cubicTo(base_x + sign * 14, 244, base_x + sign * 6, 268, base_x - sign * 6, 280)
        tip.cubicTo(base_x - sign * 20, 262, base_x - sign * 22, 236, base_x - sign * 14, 214)
        tip.closeSubpath()
        path = path.united(tip)
    return path


def bangs_path() -> QPainterPath:
    """刘海：沿颅顶弧盖到眉上，下缘三处尖。"""
    path = QPainterPath()
    points = [skull_point(math.radians(a), -4) for a in (168, 140, 112, 84, 56, 28, 12)]
    path.moveTo(points[0])
    for pt in points[1:]:
        path.lineTo(pt)
    path.lineTo(352, 176)                      # 右侧鬓角
    path.cubicTo(338, 150, 330, 138, 320, 132)
    path.cubicTo(310, 170, 298, 178, 288, 176)  # 右尖
    path.cubicTo(280, 158, 272, 142, 266, 136)
    path.cubicTo(258, 168, 246, 184, 236, 186)  # 中尖
    path.cubicTo(228, 160, 220, 144, 212, 138)
    path.cubicTo(202, 172, 190, 182, 178, 180)  # 左尖
    path.cubicTo(170, 156, 166, 140, 164, 132)
    path.cubicTo(160, 150, 160, 166, 164, 180)
    path.closeSubpath()
    return path


def headband_path() -> QPainterPath:
    """白色荷叶边头饰：一道贴颅顶的弧带（细节在 draw_headband 里用圆齿拼）。"""
    cx, cy, rx, ry = SKULL
    path = QPainterPath()
    start = skull_point(math.radians(150), -10)
    path.moveTo(start)
    path.arcTo(QRectF(cx - rx + 10, cy - ry + 10, (rx - 10) * 2, (ry - 10) * 2),
               120.0, -60.0)
    path.arcTo(QRectF(cx - rx + 34, cy - ry + 34, (rx - 34) * 2, (ry - 34) * 2),
               60.0, 120.0)
    path.closeSubpath()
    return path


def draw_headband(p: QPainter) -> None:
    cx, cy, rx, ry = SKULL
    band = headband_path()
    fill(p, band, WHITE, BROWN, 3.0)
    # 外侧一圈圆齿（荷叶边）
    for i in range(6):
        theta = math.radians(146 - 33 * i)
        pt = QPointF(cx + math.cos(theta) * (rx - 8), cy - math.sin(theta) * (ry - 8))
        fill(p, blob(pt.x(), pt.y(), 15, 15), WHITE, WHITE_SHADE, 2.2)
    # 内缘压一道浅影
    inner = QPainterPath()
    inner.moveTo(skull_point(math.radians(146), -36))
    inner.arcTo(QRectF(cx - rx + 36, cy - ry + 36, (rx - 36) * 2, (ry - 36) * 2),
                124.0, -68.0)
    stroke(p, inner, WHITE_SHADE, 2.4)


def draw_flower(p: QPainter, cx: float, cy: float, scale: float = 1.0) -> None:
    for i in range(12):
        angle = i * math.pi / 6
        px = cx + math.cos(angle) * 19 * scale
        py = cy + math.sin(angle) * 19 * scale
        fill(p, blob(px, py, 11 * scale, 8 * scale), GOLD,
             GOLD_DEEP if i % 2 else None, 2.0)
    fill(p, blob(cx, cy, 12.5 * scale, 12.5 * scale), GOLD_DEEP, BROWN, 2.4)
    p.setPen(pen(1.8, GOLD_LIGHT))
    for i in range(5):
        a = i * math.pi * 2 / 5
        p.drawPoint(QPointF(cx + math.cos(a) * 5.5 * scale, cy + math.sin(a) * 5.5 * scale))


def draw_ribbon(p: QPainter) -> None:
    """右侧黑蝴蝶结 + 垂下的白色荷叶边飘带。"""
    for dx in (-6.0, 12.0):
        top_x = 346.0 + dx
        tail = QPainterPath()
        tail.moveTo(top_x, 156)
        tail.cubicTo(top_x + 12, 196, top_x + 16, 232, top_x + 4, 268)
        tail.cubicTo(top_x - 4, 240, top_x - 10, 198, top_x - 8, 158)
        tail.closeSubpath()
        fill(p, tail, WHITE, WHITE_SHADE, 2.4)
    for sign in (-1, 1):
        loop = QPainterPath()
        loop.moveTo(352, 140)
        loop.cubicTo(352 + sign * 26, 118, 352 + sign * 32, 150, 352, 154)
        loop.closeSubpath()
        fill(p, loop, DARK, BROWN, 2.8)
    fill(p, blob(352, 147, 8, 8), DARK_LIGHT, BROWN, 2.6)


def draw_eye(p: QPainter, cx: float, cy: float, mode: str) -> None:
    if mode == "blink":
        curve = QPainterPath()
        curve.moveTo(cx - 19, cy - 2)
        curve.quadTo(cx, cy + 13, cx + 19, cy - 2)
        stroke(p, curve, BROWN, 5.0)
        lash = QPainterPath()
        lash.moveTo(cx + 17, cy - 5)
        lash.quadTo(cx + 26, cy - 11, cx + 27, cy - 17)
        stroke(p, lash, BROWN, 4.0)
        return
    if mode == "happy":
        curve = QPainterPath()
        curve.moveTo(cx - 19, cy + 7)
        curve.quadTo(cx, cy - 17, cx + 19, cy + 7)
        stroke(p, curve, BROWN, 5.0)
        return
    fill(p, blob(cx, cy, 20, 23), QColor("#FFF9F2"), BROWN, 3.0)
    fill(p, blob(cx, cy + 2, 14, 17), EYE, None, 0)
    fill(p, blob(cx, cy + 3, 8, 10.5), EYE_DEEP, None, 0)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 235))
    p.drawEllipse(QPointF(cx - 5, cy - 8), 6.0, 7.0)
    p.setBrush(QColor(255, 255, 255, 170))
    p.drawEllipse(QPointF(cx + 6, cy + 8), 3.0, 3.2)


def draw_face(p: QPainter, mode: str) -> None:
    fill(p, face_path(), SKIN, BROWN, 3.4)
    p.setPen(Qt.NoPen)
    p.setBrush(BLUSH)
    p.drawEllipse(QPointF(196, 238), 19, 11)
    p.drawEllipse(QPointF(316, 238), 19, 11)
    for cx in (CENTRE - EYE_DX, CENTRE + EYE_DX):
        brow = QPainterPath()
        brow.moveTo(cx - 16, 172)
        brow.quadTo(cx, 162, cx + 16, 172)
        stroke(p, brow, HAIR_DARK, 3.0)
        draw_eye(p, cx, EYE_Y, mode)
    mouth = QPainterPath()
    mouth.moveTo(247, 246)
    mouth.quadTo(CENTRE, 254, 265, 246)
    stroke(p, mouth, BROWN, 3.0)


def draw_head(mode: str) -> QImage:
    image = canvas()
    p = painter_on(image)
    fill(p, back_hair_path(), HAIR_DARK, BROWN, 3.6)
    draw_face(p, mode)
    fill(p, bangs_path(), HAIR, BROWN, 3.4)
    # 刘海分缝与高光
    for x0, x1, y0 in ((206, 196, 118), (256, 252, 108), (306, 314, 116)):
        hl = QPainterPath()
        hl.moveTo(x0, y0)
        hl.quadTo((x0 + x1) / 2, y0 + 26, x1, y0 + 46)
        stroke(p, hl, HAIR_LIGHT, 4.0)
    draw_headband(p)
    draw_flower(p, 318, 96, 1.0)
    draw_ribbon(p)
    p.end()
    return image


# ---------------------------------------------------------------- 身体
def draw_body() -> QImage:
    image = canvas()
    p = painter_on(image)

    # 脖子（画全，头转开时才有像素兜底）
    neck = QPainterPath()
    neck.addRoundedRect(QRectF(236, 240, 40, 56), 12, 12)
    fill(p, neck, SKIN_DARK, BROWN, 3.0)

    # 连衣裙上身
    bodice = QPainterPath()
    bodice.moveTo(190, 296)
    bodice.cubicTo(184, 332, 194, 362, 206, 382)
    bodice.lineTo(306, 382)
    bodice.cubicTo(318, 362, 328, 332, 322, 296)
    bodice.closeSubpath()
    fill(p, bodice, DARK, BROWN, 3.4)

    # 泡泡袖（两侧都画满，抬手时不露空）
    for cx in (192.0, 320.0):
        fill(p, blob(cx, 302, 26, 28), DARK, BROWN, 3.4)

    # 裙摆
    skirt = QPainterPath()
    skirt.moveTo(206, 376)
    skirt.cubicTo(178, 396, 152, 418, 142, 434)
    skirt.lineTo(370, 434)
    skirt.cubicTo(360, 418, 334, 396, 306, 376)
    skirt.closeSubpath()
    fill(p, skirt, DARK, BROWN, 3.4)

    # 裙摆荷叶边
    p.setPen(Qt.NoPen)
    p.setBrush(WHITE)
    for i in range(9):
        cx = 150 + i * 26.5
        p.drawEllipse(QPointF(cx, 428), 15, 12)
    hem = QPainterPath()
    hem.moveTo(144, 422)
    hem.quadTo(CENTRE, 446, 368, 422)
    stroke(p, hem, WHITE_SHADE, 2.4)

    # 围裙
    apron = QPainterPath()
    apron.moveTo(226, 348)
    apron.cubicTo(212, 384, 196, 412, 190, 430)
    apron.lineTo(322, 430)
    apron.cubicTo(316, 412, 300, 384, 286, 348)
    apron.closeSubpath()
    fill(p, apron, WHITE, BROWN, 3.2)
    for y in (404, 416):
        line = QPainterPath()
        line.moveTo(198, y)
        line.quadTo(CENTRE, y + 9, 314, y)
        stroke(p, line, WHITE_SHADE, 2.2)

    # 围裙上沿荷叶边
    for sign in (-1, 1):
        ruff = QPainterPath()
        ruff.moveTo(CENTRE, 338)
        ruff.cubicTo(CENTRE + sign * 28, 328, CENTRE + sign * 50, 346,
                     CENTRE + sign * 56, 374)
        ruff.cubicTo(CENTRE + sign * 38, 368, CENTRE + sign * 18, 358, CENTRE, 350)
        ruff.closeSubpath()
        fill(p, ruff, WHITE, WHITE_SHADE, 2.6)

    # 胸口小花
    for i in range(5):
        angle = i * math.pi * 2 / 5 - math.pi / 2
        fill(p, blob(CENTRE + math.cos(angle) * 10, 316 + math.sin(angle) * 10, 6.5, 6.5),
             GOLD, GOLD_DEEP, 2.0)
    fill(p, blob(CENTRE, 316, 6.0, 6.0), GOLD_DEEP, BROWN, 2.2)

    # 披在肩前的两缕头发（窄一些，别把围裙盖住）
    for sign in (-1, 1):
        base = CENTRE + sign * 84
        strand = QPainterPath()
        strand.moveTo(base - sign * 10, 258)
        strand.cubicTo(base - sign * 24, 300, base - sign * 26, 346, base - sign * 16, 384)
        strand.cubicTo(base - sign * 4, 372, base + sign * 2, 320, base + sign * 4, 262)
        strand.closeSubpath()
        fill(p, strand, HAIR_DARK, BROWN, 3.2)

    p.end()
    return image


def draw_legs() -> QImage:
    image = canvas()
    p = painter_on(image)
    for cx in (234.0, 278.0):
        thigh = QPainterPath()
        thigh.addRoundedRect(QRectF(cx - 15, 420, 30, 66), 13, 13)
        fill(p, thigh, DARK, BROWN, 3.0)
        foot = QPainterPath()
        foot.addRoundedRect(QRectF(cx - 16, 476, 32, 24), 10, 9)
        fill(p, foot, DARK_LIGHT, BROWN, 3.0)
    p.end()
    return image


def draw_side_hair() -> QImage:
    image = canvas()
    p = painter_on(image)
    for sign in (-1, 1):
        base = CENTRE + sign * 96
        strand = QPainterPath()
        strand.moveTo(base - sign * 6, 232)
        strand.cubicTo(base - sign * 26, 300, base - sign * 30, 396, base - sign * 18, 466)
        strand.cubicTo(base - sign * 6, 480, base + sign * 8, 468, base + sign * 10, 440)
        strand.cubicTo(base + sign * 6, 372, base + sign * 4, 296, base + sign * 8, 236)
        strand.closeSubpath()
        fill(p, strand, HAIR, BROWN, 3.2)
        inner = QPainterPath()
        inner.moveTo(base - sign * 6, 300)
        inner.cubicTo(base - sign * 16, 350, base - sign * 16, 404, base - sign * 10, 438)
        stroke(p, inner, HAIR_LIGHT, 3.0)
    p.end()
    return image


def draw_arm_hanging() -> QImage:
    """垂着的手（画面左侧）。上端画进肩膀里，抬手时不露空。"""
    image = canvas()
    p = painter_on(image)
    sleeve = QPainterPath()
    sleeve.moveTo(198, 270)
    sleeve.cubicTo(180, 296, 174, 342, 178, 382)
    sleeve.lineTo(212, 382)
    sleeve.cubicTo(214, 336, 214, 296, 216, 270)
    sleeve.closeSubpath()
    fill(p, sleeve, DARK, BROWN, 3.2)
    cuff = QPainterPath()
    cuff.addRoundedRect(QRectF(174, 376, 42, 20), 8, 8)
    fill(p, cuff, WHITE, BROWN, 2.8)
    hand = QPainterPath()
    hand.addRoundedRect(QRectF(178, 392, 36, 34), 15, 15)
    fill(p, hand, SKIN, BROWN, 3.0)
    for i in range(3):
        y = 400 + i * 9
        line = QPainterPath()
        line.moveTo(186, y)
        line.quadTo(196, y + 5, 206, y)
        stroke(p, line, SKIN_DARK, 2.2)
    p.end()
    return image


def draw_arm_up(high: bool) -> QImage:
    """抬起的手（画面左侧），手掌张开在脸侧。"""
    image = canvas()
    p = painter_on(image)
    hand_y = 196.0 if high else 224.0
    shoulder = QPointF(206.0, 288.0)
    elbow = QPointF(178.0, 250.0)

    upper = QPainterPath()
    upper.moveTo(shoulder.x() + 8, shoulder.y())
    upper.cubicTo(196, 274, 186, 262, elbow.x() + 2, elbow.y() + 6)
    upper.lineTo(elbow.x() + 22, elbow.y() - 6)
    upper.cubicTo(206, 262, 216, 276, 220, 292)
    upper.closeSubpath()
    fill(p, upper, DARK, BROWN, 3.2)

    forearm = QPainterPath()
    forearm.moveTo(elbow.x() + 4, elbow.y() + 4)
    forearm.cubicTo(166, 238, 158, 224, 152, hand_y + 14)
    forearm.lineTo(170, hand_y + 22)
    forearm.cubicTo(178, hand_y + 6, 190, elbow.y() - 2, elbow.x() + 22, elbow.y() - 6)
    forearm.closeSubpath()
    fill(p, forearm, SKIN, BROWN, 3.2)

    cuff = QPainterPath()
    cuff.addRoundedRect(QRectF(elbow.x() + 2, elbow.y() - 4, 26, 22), 8, 8)
    fill(p, cuff, WHITE, BROWN, 2.6)

    palm = QPainterPath()
    palm.addRoundedRect(QRectF(140, hand_y + 4, 32, 34), 14, 14)
    fill(p, palm, SKIN, BROWN, 3.0)
    for i in range(3):
        finger = QPainterPath()
        finger.addRoundedRect(QRectF(142 + i * 9, hand_y - 14, 8, 22), 4, 4)
        fill(p, finger, SKIN, BROWN, 2.4)
    p.end()
    return image


# ---------------------------------------------------------------- 主流程
LAYERS = {
    "legs": draw_legs,
    "body": draw_body,
    "left_arm": draw_arm_hanging,
    "side_hair": draw_side_hair,
    "head_idle": lambda: draw_head("idle"),
    "head_blink": lambda: draw_head("blink"),
    "head_happy": lambda: draw_head("happy"),
    "arm_up": lambda: draw_arm_up(False),
    "arm_up_high": lambda: draw_arm_up(True),
}


def preview(images: dict[str, QImage], path: Path) -> None:
    sheet = QImage(CANVAS * 3, CANVAS, QImage.Format_ARGB32)
    sheet.fill(QColor("#F2EFE9"))
    p = painter_on(sheet)
    variants = [
        ["legs", "body", "left_arm", "side_hair", "head_idle"],
        ["legs", "body", "left_arm", "side_hair", "head_blink"],
        ["legs", "body", "side_hair", "head_happy", "arm_up"],
    ]
    for i, stack in enumerate(variants):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#DDEBFA" if i % 2 == 0 else "#F7F3EA"))
        p.drawRect(QRectF(i * CANVAS, 0, CANVAS, CANVAS))
        for name in stack:
            p.drawImage(QPointF(i * CANVAS, 0), images[name])
    p.end()
    sheet.save(str(path))
    print("preview ->", path)


def main() -> int:
    images = {name: build() for name, build in LAYERS.items()}
    out_dir = ROOT / "_out"
    out_dir.mkdir(exist_ok=True)
    preview(images, out_dir / "rig_v2_preview.png")
    if "--preview" in sys.argv:
        return 0
    DST.mkdir(parents=True, exist_ok=True)
    for name, image in images.items():
        image.save(str(DST / f"{name}.png"))
    print("wrote", len(images), "layers ->", DST)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
