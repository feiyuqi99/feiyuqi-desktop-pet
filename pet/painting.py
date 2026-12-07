"""宠物窗口的绘制层：整身帧 / rig、表情、道具与动作特效。

这些方法依赖 ``PetWindow`` 的状态与素材缓存，但和窗口事件、拖拽逻辑无关，
所以拆成 mixin，让 ``window.py`` 只保留窗口行为。
"""
from __future__ import annotations

import math
import time
from collections.abc import Sequence
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen

from .actions import ALL_ACTIONS
from .actionframes import ActionFrames
from .animation import (
    DISPLAY_SCALE,
    SPRITE_FEET_X,
    SPRITE_FEET_Y,
    SPRITE_SLOT,
)
from .behavior import PetState


@lru_cache(maxsize=8)
def _font(size: int) -> QFont:
    """按字号复用 QFont；绘制层每帧都会用到，避免重复构造。"""
    return QFont("Microsoft YaHei UI", size, QFont.Bold)


def _shape(commands) -> QPainterPath:
    path = QPainterPath()
    for command in commands:
        kind, points = command[0], command[1:]
        if kind == "move":
            path.moveTo(*points)
        elif kind == "line":
            path.lineTo(*points)
        elif kind == "quad":
            path.quadTo(*points)
        else:
            path.cubicTo(*points)
    return path


_HEART_PATH = _shape(
    (
        ("move", 0, 4),
        ("cubic", -7, -4, -14, 3, 0, 12),
        ("cubic", 14, 3, 7, -4, 0, 4),
    )
)
_SPARKLE_PATH = _shape(
    (
        ("move", 0, -10),
        ("quad", 2, -2, 10, 0),
        ("quad", 2, 2, 0, 10),
        ("quad", -2, 2, -10, 0),
        ("quad", -2, -2, 0, -10),
    )
)
_DROP_PATH = _shape(
    (
        ("move", 0, -10),
        ("cubic", 7, -1, 8, 6, 0, 9),
        ("cubic", -8, 6, -7, -1, 0, -10),
    )
)
_SPIRAL_PATH = _shape(
    tuple(
        (
            "move" if index == 0 else "line",
            math.cos(index * 0.62) * (0.7 + index * 0.32),
            math.sin(index * 0.62) * (0.7 + index * 0.32),
        )
        for index in range(26)
    )
)
_STAR_PATH = _shape(
    tuple(
        (
            "move" if index == 0 else "line",
            math.cos(-math.pi / 2 + index * math.pi / 5)
            * (17.0 if index % 2 == 0 else 7.4),
            math.sin(-math.pi / 2 + index * math.pi / 5)
            * (17.0 if index % 2 == 0 else 7.4),
        )
        for index in range(10)
    )
)


# noinspection PyPep8Naming
class PaintingMixin:
    # 这些状态由 PetWindow.__init__ 负责赋值；这里给出类型声明，
    # 避免绘制层与窗口初始化顺序耦合时缺少默认值。
    _last_paint: float = 0.0

    # noinspection DuplicatedCode
    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 0))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        state = self.state
        # 体型缩放倍数：窗口、阴影、位移、精灵统一按它放大/缩小。
        k = self.ui_scale
        lift = min(0.5, abs(state.hop) / 70.0)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, int(30 * (1.0 - lift * 0.6))))
        painter.drawEllipse(
            QRectF(
                self.feet_x - 27 * k * (1.0 - lift * 0.4),
                self.feet_y - 5 * k,
                54 * k * (1.0 - lift * 0.4),
                8 * k,
            )
        )

        now = time.monotonic()
        dt = max(0.0, min(0.05, now - self._last_paint))
        self._last_paint = now
        rotation = state.tilt + self.step_hover(dt)

        painter.save()
        painter.translate(self.feet_x, self.feet_y + (state.bob + state.hop) * k)
        painter.scale(k, k)
        painter.rotate(rotation)
        painter.scale(
            state.facing * state.scale * state.squash_x,
            state.scale * state.squash_y,
        )
        anim_mode = self._frame_anim.mode_for(self.outfit, state)
        action_frame = (
            self._action_frames.available(self.outfit, state.action)
            if state.action
            else False
        )
        if action_frame:
            progress = max(0.0, min(1.0, state.action_progress))
            fade = min(1.0, progress / 0.12, (1.0 - progress) / 0.12)
            # 整身帧与 rig 做短暂交叉淡入淡出，避免切换瞬间整只宠物闪一下。
            if self._rig is not None:
                self._rig.draw(
                    painter,
                    state,
                    now,
                    dt,
                    lambda target: None,
                    base_rotation=rotation,
                )
            painter.save()
            spec = ALL_ACTIONS.get(state.action)
            sample = self._action_frames.sample(
                self.outfit,
                state.action,
                progress,
                spec.duration if spec is not None else 0.0,
            )
            if sample is not None:
                painter.setOpacity(fade)
                ActionFrames.draw(painter, SPRITE_SLOT, sample.frame)
                # 帧尾把下一帧淡淡叠上来，8fps 的硬切就不会一格一格跳。
                if sample.next_frame is not None and sample.mix > 0.0:
                    painter.setOpacity(fade * sample.mix)
                    ActionFrames.draw(painter, SPRITE_SLOT, sample.next_frame)
            painter.restore()
            painter.save()
            painter.scale(DISPLAY_SCALE, DISPLAY_SCALE)
            painter.translate(-SPRITE_FEET_X, -SPRITE_FEET_Y)
            self._draw_overlays(painter, state)
            painter.restore()
        elif anim_mode is not None:
            self._frame_anim.advance(dt, anim_mode, state.move_speed)
            self._frame_anim.draw(painter, anim_mode)
            # 特效按 512 sprite 坐标绘制；逐帧画布是另一套坐标，先换回 sprite 空间。
            painter.save()
            painter.scale(DISPLAY_SCALE, DISPLAY_SCALE)
            painter.translate(-SPRITE_FEET_X, -SPRITE_FEET_Y)
            self._draw_action_fx(painter, state)
            painter.restore()
        elif self._rig is not None:
            self._rig.draw(
                painter,
                state,
                now,
                dt,
                lambda target: self._draw_overlays(target, state),
                base_rotation=rotation,
            )
        else:
            pixmap = self.sprites.get(self.outfit, state.frame)
            painter.drawPixmap(
                SPRITE_SLOT,
                pixmap,
                QRectF(0, 0, pixmap.width(), pixmap.height()),
            )
            painter.scale(DISPLAY_SCALE, DISPLAY_SCALE)
            painter.translate(-SPRITE_FEET_X, -SPRITE_FEET_Y)
            self._draw_overlays(painter, state)
        painter.restore()

        if state.zzz:
            painter.setFont(_font(11))
            for index in range(3):
                phase = (now * 0.45 + index * 0.33) % 1.0
                alpha = int(170 * (1.0 - phase))
                painter.setPen(QColor(90, 80, 60, alpha))
                x = 172 + index * 7 + math.sin(now * 2.0 + index) * 2
                y = 58 - phase * 30 - index * 5
                painter.drawText(QPointF(x, y), "z")

        if state.note:
            painter.setFont(_font(13))
            for index in range(2):
                phase = (now * 0.35 + index * 0.5) % 1.0
                alpha = int(205 * (1.0 - phase * 0.7))
                painter.setPen(QColor(217, 119, 87, alpha))
                x = 194 + index * 18 + math.sin(now * 1.6 + index * 1.7) * 4
                y = 62 - phase * 34 - index * 3
                painter.drawText(QPointF(x, y), "♪")

    def _draw_overlays(self, painter: QPainter, state: PetState) -> None:
        self._draw_expression(painter, state)
        if state.action == "yawn":
            painter.save()
            painter.setPen(QPen(QColor(150, 80, 55, 230), 2))
            painter.setBrush(QColor(120, 55, 45, 230))
            painter.drawEllipse(QRectF(249, 215, 17, 19))
            painter.setBrush(QColor(230, 150, 140, 230))
            painter.drawEllipse(QRectF(253, 224, 9, 7))
            painter.restore()
        self._draw_prop(painter, state)
        self._draw_action_fx(painter, state)
        if state.action == "wave":
            hand_x, hand_y = self._hand_anchor()
            painter.save()
            painter.setPen(QPen(QColor(250, 230, 210, 180), 3))
            painter.setBrush(Qt.NoBrush)
            painter.drawArc(QRectF(hand_x - 28, hand_y + 28, 28, 28), 60 * 16, 60 * 16)
            painter.drawArc(QRectF(hand_x - 36, hand_y + 18, 28, 28), 60 * 16, 60 * 16)
            painter.restore()

    def _fx_hand(self) -> tuple[float, float] | None:
        """动作特效的手部锚点；手臂没抬起来时返回 None，让特效回到头部。"""
        if self._rig is None:
            return None
        motion = self._rig.motion
        if motion.arm.value < 0.2 and motion.clip.arm < 0.2:
            return None
        return self._hand_anchor()

    def _fx_mid_hand(self) -> tuple[float, float] | None:
        hand = self._fx_hand()
        second = self._second_hand_anchor()
        if hand is not None and second is not None:
            return (hand[0] + second[0]) / 2.0, (hand[1] + second[1]) / 2.0
        return hand

    def _draw_action_fx(self, painter: QPainter, state: PetState) -> None:
        spec = ALL_ACTIONS.get(state.action)
        if spec is None or not spec.effect:
            return
        now = time.monotonic()
        effect = spec.effect
        progress = max(0.0, min(1.0, state.action_progress))
        alpha = min(1.0, progress / 0.12) * min(1.0, (1.0 - progress) / 0.14)
        if alpha <= 0.01:
            return
        # 表情和动作特效都画同一符号时会叠成两个问号/感叹号/腮红。
        if effect == "question" and state.expression == "confused":
            return
        if effect == "exclaim" and state.expression == "surprised":
            return
        if effect == "blush" and state.expression in ("shy", "blush"):
            return
        bob = math.sin(now * 2.6) * 4.0
        hand = self._fx_hand()
        mid = self._fx_mid_hand()
        head = (306.0, 96.0)
        anchor = mid or hand or head
        painter.save()
        painter.setOpacity(alpha)
        if effect == "heart":
            x, y = anchor
            self._heart(painter, x, y - 28 + bob * 0.4, 46.0, 240)
        elif effect in ("note", "music"):
            x, y = anchor
            for index in range(2):
                note_x = x + 4 + index * 24
                note_y = y - 46 + bob + index * 16
                painter.setPen(QPen(QColor(190, 110, 60, 240), 4))
                painter.setBrush(QColor(215, 135, 70, 240))
                painter.drawEllipse(QRectF(note_x - 10, note_y + 14, 18, 14))
                painter.drawLine(QPointF(note_x + 7, note_y + 16), QPointF(note_x + 7, note_y - 10))
                painter.drawLine(QPointF(note_x + 7, note_y - 10), QPointF(note_x + 22, note_y - 2))
        elif effect == "question":
            self._symbol_question(painter, head[0], 70.0)
        elif effect == "exclaim":
            self._symbol_exclaim(painter, head[0], 66.0)
        elif effect == "drop":
            if state.action == "umbrella":
                for x, y, size in ((214, 124, 15), (290, 146, 11), (326, 112, 9)):
                    self._drop(painter, x, y + bob * 0.3, size, QColor(120, 200, 255, 225))
            elif hand is not None:
                hand_x, hand_y = hand
                self._drop(painter, hand_x - 4, hand_y - 30 + bob * 0.3, 14, QColor(120, 200, 255, 230))
                self._drop(painter, hand_x + 12, hand_y - 16 + bob * 0.2, 9, QColor(150, 215, 255, 205))
            else:
                self._drop(painter, 402, 138 + bob, 16, QColor(120, 200, 255, 230))
                self._drop(painter, 424, 168, 11, QColor(150, 215, 255, 210))
        elif effect == "bubble":
            bubble_x, bubble_y = hand or (300.0, 190.0)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(250, 250, 250, 225))
            for index in range(3):
                phase = (now * 1.4 + index * 0.3) % 1.0
                size = 8 + index * 3
                painter.drawEllipse(
                    QRectF(bubble_x - 8 + index * 10, bubble_y - 18 - phase * 38, size, size)
                )
        elif effect == "dust":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(210, 190, 160, 235))
            # 精灵坐标里脚底在 y=500；尘土要落在脚边，不是胸口。
            for dx, dy, size in ((-46, 468, 8), (46, 476, 10), (-20, 494, 6), (30, 500, 7)):
                painter.drawEllipse(QRectF(256 + dx, dy + bob, size, size))
        elif effect == "dots":
            dot_x, dot_y = hand or head
            painter.setPen(Qt.NoPen)
            for index in range(3):
                alpha = 120 + int(110 * ((now * 2 + index * 0.3) % 1.0))
                painter.setBrush(QColor(120, 90, 66, alpha))
                painter.drawEllipse(QRectF(dot_x - 10 + index * 14, dot_y - 40 + bob, 8, 8))
        elif effect == "arrow":
            if hand is not None:
                hand_x, hand_y = hand
                start = QPointF(hand_x + 14, hand_y - 16)
                tip = QPointF(hand_x + 60, hand_y - 52)
            else:
                start = QPointF(392, 160)
                tip = QPointF(436, 122)
            painter.setPen(QPen(QColor(240, 200, 90, 240), 6))
            painter.setBrush(QColor(240, 200, 90, 240))
            painter.drawLine(start, tip)
            arrow = QPainterPath()
            arrow.moveTo(tip)
            arrow.lineTo(tip.x() - 16, tip.y() + 2)
            arrow.lineTo(tip.x() - 4, tip.y() + 14)
            arrow.closeSubpath()
            painter.drawPath(arrow)
        elif effect == "cloud":
            cloud_x, cloud_y = head[0], 40.0
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(166, 154, 140, 230))
            for index in range(3):
                phase = (now * 0.9 + index * 0.25) % 1.0
                painter.drawEllipse(
                    QRectF(cloud_x - 34 + phase * 42, cloud_y - 8 - phase * 26, 16, 12)
                )
        elif effect == "blush":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(240, 110, 132, 155))
            painter.drawEllipse(QRectF(176, 199, 40, 17))
            painter.drawEllipse(QRectF(296, 199, 40, 17))
        elif effect == "puff":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(240, 110, 132, 155))
            painter.drawEllipse(QRectF(296, 205, 26, 14))
        elif effect == "zzz":
            z_x, z_y = head[0], 52.0
            painter.setPen(QColor(235, 235, 245, 240))
            painter.setFont(_font(30))
            painter.drawText(QPointF(z_x - 6, z_y), "Z")
            painter.setFont(_font(22))
            painter.drawText(QPointF(z_x + 20, z_y - 24 + bob), "z")
            painter.setFont(_font(16))
            painter.drawText(QPointF(z_x + 40, z_y - 48 + bob * 1.4), "z")
        elif effect == "star":
            star_x, star_y = anchor
            self._sparkle(painter, star_x - 26, star_y - 10 + bob, 13.0, 210)
            self._sparkle(painter, star_x + 24, star_y + 8 + bob, 10.0, 180)
            self._star(painter, star_x, star_y + bob)
        elif effect == "sparkle":
            spark_x, spark_y = anchor
            self._sparkle_burst(
                painter,
                spark_x,
                spark_y,
                now,
                ((0, -28, 24.0), (20, -6, 16.0), (-18, -10, 13.0)),
            )
        painter.restore()

    @staticmethod
    def _sparkle_burst(
        painter: QPainter,
        x: float,
        y: float,
        now: float,
        offsets: Sequence[tuple[float, float, float]],
    ) -> None:
        for index, (offset_x, offset_y, size) in enumerate(offsets):
            phase = (now * 1.1 + index * 0.4) % 1.0
            # noinspection PyProtectedMember
            PaintingMixin._sparkle(
                painter,
                x + offset_x + math.sin(now * 2.6 + index) * 3,
                y + offset_y - phase * 8,
                size * (1.0 - phase * 0.15),
                int(240 * (1.0 - phase * 0.4)),
            )

    @staticmethod
    def _star(painter: QPainter, x: float, y: float) -> None:
        painter.save()
        painter.translate(x, y)
        painter.setPen(QPen(QColor(210, 156, 60, 245), 2.2))
        painter.setBrush(QColor(250, 214, 118, 252))
        painter.drawPath(_STAR_PATH)
        painter.restore()

    @staticmethod
    def _symbol_question(painter: QPainter, x: float, y: float) -> None:
        """矢量问号：不依赖系统字体，也不会在不同机器上变成方块。"""
        painter.save()
        painter.translate(x, y)
        path = QPainterPath()
        path.moveTo(-13, -10)
        path.cubicTo(-13, -30, 14, -30, 14, -10)
        path.cubicTo(14, 2, 0, 2, 0, 14)
        for color, width in ((QColor(255, 248, 238, 245), 9), (QColor(216, 154, 62, 250), 5)):
            pen = QPen(color, width)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)
        painter.setPen(QPen(QColor(255, 248, 238, 245), 7))
        painter.setBrush(QColor(216, 154, 62, 250))
        painter.drawEllipse(QRectF(-4, 24, 8, 8))
        painter.restore()

    @staticmethod
    def _symbol_exclaim(painter: QPainter, x: float, y: float) -> None:
        painter.save()
        painter.translate(x, y)
        for color, width in ((QColor(255, 248, 238, 245), 11), (QColor(226, 108, 78, 250), 6)):
            pen = QPen(color, width)
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(0, -26), QPointF(0, 10))
        painter.setPen(QPen(QColor(255, 248, 238, 245), 7))
        painter.setBrush(QColor(226, 108, 78, 250))
        painter.drawEllipse(QRectF(-5, 20, 10, 10))
        painter.restore()

    def _wrist_angle(self, factor: float = 1.0) -> float:
        """当前动作给手臂的额外旋转（度），让手里的道具跟着手腕一起歪。"""
        if self._rig is None:
            return 0.0
        return self._rig.motion.clip.arm_angle * factor

    def _hand_anchor(self) -> tuple[float, float]:
        if self._rig is not None:
            return self._rig.hand_point(self.state, time.monotonic())
        return 150.0, 200.0

    def _raised_hand(self) -> tuple[float, float] | None:
        if self._rig is None:
            return None
        if self._rig.motion.arm.value < 0.5:
            return None
        return self._hand_anchor()

    def _second_hand_anchor(self) -> tuple[float, float] | None:
        """另一只手的手尖；没在画第二只手时返回 None。"""
        if self._rig is None:
            return None
        if self._rig.motion.clip.second_hand <= 0.05:
            return None
        return self._rig.second_hand_point(self.state, time.monotonic())

    def _draw_prop(self, painter: QPainter, state: PetState) -> None:
        prop = state.prop
        if not prop:
            return
        now = time.monotonic()
        bob = math.sin(now * 2.3) * 1.5
        outline = QPen(QColor(120, 70, 40, 230), 2.4)
        outline.setCapStyle(Qt.RoundCap)
        painter.save()
        painter.setPen(outline)
        if prop == "drink":
            hand_x, hand_y = self._hand_anchor()
            painter.translate(hand_x - 12, hand_y - 6 + bob)
            painter.rotate(-8)
            painter.setBrush(QColor(247, 238, 220, 255))
            painter.drawRoundedRect(QRectF(0, 0, 32, 38), 6, 6)
            painter.setBrush(Qt.NoBrush)
            painter.drawArc(QRectF(24, 10, 18, 18), -80 * 16, 200 * 16)
            painter.setPen(QPen(QColor(220, 210, 190, 200), 2))
            painter.drawLine(QPointF(5, 6), QPointF(27, 6))
            painter.setPen(QPen(QColor(250, 250, 250, 180), 2))
            for index in range(2):
                path = QPainterPath()
                path.moveTo(8 + index * 10, -6)
                path.cubicTo(
                    2 + index * 10,
                    -14,
                    14 + index * 10,
                    -18,
                    8 + index * 10,
                    -26,
                )
                painter.drawPath(path)
        elif prop == "eat":
            hand_x, hand_y = self._hand_anchor()
            painter.translate(hand_x + 6, hand_y + 2 + bob)
            painter.setPen(outline)
            painter.setBrush(QColor(214, 160, 92, 255))
            painter.drawEllipse(QRectF(-16, -16, 32, 32))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(110, 65, 40, 255))
            for dx, dy in ((-6, -5), (5, -3), (0, 6), (-8, 4), (7, 6)):
                painter.drawEllipse(QRectF(dx - 2, dy - 2, 4, 4))
            painter.setPen(outline)
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QRectF(-16, -16, 32, 32))
        elif prop == "read":
            hand_x, hand_y = self._hand_anchor()
            second = self._second_hand_anchor()
            if second is None:
                book_x, book_y, half = hand_x - 16, hand_y + 10, 34.0
            else:
                book_x = (hand_x + second[0]) / 2
                book_y = (hand_y + second[1]) / 2 + 10
                half = max(26.0, min(58.0, abs(hand_x - second[0]) / 2 - 14.0))
            painter.translate(book_x, book_y + bob)
            painter.setPen(outline)
            painter.setBrush(QColor(250, 240, 220, 255))
            left = QPainterPath()
            left.moveTo(-half, -10)
            left.lineTo(0, -4)
            left.lineTo(0, 22)
            left.lineTo(-half, 16)
            left.closeSubpath()
            right = QPainterPath()
            right.moveTo(half, -10)
            right.lineTo(0, -4)
            right.lineTo(0, 22)
            right.lineTo(half, 16)
            right.closeSubpath()
            painter.drawPath(left)
            painter.drawPath(right)
            painter.setPen(QPen(QColor(190, 150, 110, 200), 1.5))
            for index in range(3):
                painter.drawLine(
                    QPointF(-half + 6, -4 + index * 5), QPointF(-6, index * 5)
                )
                painter.drawLine(
                    QPointF(6, index * 5), QPointF(half - 6, -4 + index * 5)
                )
            painter.setPen(outline)
            painter.drawLine(QPointF(0, -4), QPointF(0, 22))
        elif prop == "umbrella":
            hand_x, hand_y = self._hand_anchor()
            # 伞面罩在头顶，伞杆从右手上到伞面右侧，避免斜穿脸部。
            top_x, top_y = 276.0, 70.0
            painter.setPen(QPen(QColor(110, 75, 50, 235), 5))
            painter.drawLine(QPointF(hand_x, hand_y - 6), QPointF(top_x + 40, top_y + 20))
            painter.setBrush(Qt.NoBrush)
            handle = QPainterPath()
            handle.moveTo(hand_x, hand_y - 6)
            handle.cubicTo(hand_x - 8, hand_y + 8, hand_x - 18, hand_y + 6, hand_x - 16, hand_y - 4)
            painter.drawPath(handle)
            painter.translate(top_x, top_y)
            painter.setPen(QPen(QColor(120, 60, 50, 235), 3))
            painter.setBrush(QColor(214, 96, 88, 245))
            canopy = QPainterPath()
            canopy.moveTo(-94, 0)
            canopy.cubicTo(-70, -64, 70, -64, 94, 0)
            for index in range(6, 0, -1):
                x = -94 + index * 31.3
                canopy.quadTo(x - 15, 12, x - 31.3, 0)
            canopy.closeSubpath()
            painter.drawPath(canopy)
            painter.setPen(QPen(QColor(160, 60, 55, 200), 2))
            for x in (-62, -31, 0, 31, 62):
                painter.drawLine(QPointF(0, -54), QPointF(x, 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(120, 190, 245, 200))
            for dx, dy in ((-80, 24), (60, 30), (90, 10)):
                painter.drawEllipse(QRectF(dx, dy, 5, 9))
        elif prop == "comb":
            hand_x, hand_y = self._hand_anchor()
            painter.translate(hand_x - 6, hand_y - 28 + bob * 0.6)
            painter.rotate(-32 + self._wrist_angle(0.6))
            painter.setPen(QPen(QColor(120, 80, 50, 235), 2.2))
            painter.setBrush(QColor(216, 168, 98, 250))
            painter.drawRoundedRect(QRectF(-9, -4, 36, 9), 4, 4)
            painter.setPen(QPen(QColor(120, 80, 50, 215), 2.0))
            for index in range(7):
                teeth_x = -5 + index * 5
                painter.drawLine(QPointF(teeth_x, -4), QPointF(teeth_x, -13))
        elif prop == "brush_teeth":
            hand_x, hand_y = self._hand_anchor()
            painter.translate(hand_x - 2, hand_y + 16 + bob * 0.4)
            painter.rotate(6 + self._wrist_angle(0.4))
            painter.setPen(QPen(QColor(105, 85, 70, 235), 2.2))
            painter.setBrush(QColor(122, 198, 212, 250))
            painter.drawRoundedRect(QRectF(-6, -4, 42, 9), 4.5, 4.5)
            painter.setBrush(QColor(246, 246, 251, 250))
            painter.drawRoundedRect(QRectF(34, -7, 17, 15), 4.5, 4.5)
            painter.setPen(QPen(QColor(210, 226, 236, 235), 1.6))
            for index in range(4):
                bristle_x = 37 + index * 3.6
                painter.drawLine(QPointF(bristle_x, -7), QPointF(bristle_x, -12))
        elif prop == "draw":
            hand_x, hand_y = self._hand_anchor()
            painter.save()
            painter.translate(hand_x - 44, hand_y + 26 + bob * 0.5)
            painter.rotate(-9)
            painter.setPen(QPen(QColor(120, 70, 40, 235), 2.2))
            painter.setBrush(QColor(252, 246, 234, 252))
            painter.drawRoundedRect(QRectF(-30, -24, 60, 46), 3, 3)
            painter.setPen(QPen(QColor(196, 150, 108, 210), 1.6))
            for index in range(3):
                line_y = -14 + index * 9
                painter.drawLine(QPointF(-24, line_y), QPointF(22, line_y))
            painter.setPen(QPen(QColor(226, 150, 90, 230), 2.0))
            painter.drawEllipse(QRectF(2, -18, 15, 15))
            painter.restore()
            self._prop_pencil(painter, hand_x, hand_y, 152.0)
        elif prop == "write":
            hand_x, hand_y = self._hand_anchor()
            painter.save()
            painter.translate(hand_x - 40, hand_y + 24 + bob * 0.5)
            painter.rotate(-7)
            painter.setPen(QPen(QColor(120, 70, 40, 235), 2.2))
            painter.setBrush(QColor(250, 244, 232, 252))
            painter.drawRoundedRect(QRectF(-26, -20, 52, 42), 3, 3)
            painter.setPen(QPen(QColor(150, 190, 220, 235), 2.0))
            painter.drawLine(QPointF(0, -20), QPointF(0, 22))
            painter.setPen(QPen(QColor(170, 170, 180, 205), 1.4))
            for index in range(4):
                line_y = -12 + index * 8
                painter.drawLine(QPointF(-21, line_y), QPointF(-4, line_y))
                painter.drawLine(QPointF(4, line_y), QPointF(21, line_y))
            painter.restore()
            self._prop_pencil(painter, hand_x, hand_y, 156.0)
        elif prop == "type":
            hand_x, hand_y = self._hand_anchor()
            second = self._second_hand_anchor()
            if second is None:
                mid_x, base_y = hand_x - 18, hand_y + 6
            else:
                mid_x = (hand_x + second[0]) / 2
                base_y = (hand_y + second[1]) / 2 + 4
            painter.translate(mid_x, base_y + bob * 0.4)
            painter.setPen(QPen(QColor(96, 96, 108, 235), 2.2))
            painter.setBrush(QColor(212, 212, 220, 250))
            deck = QPainterPath()
            deck.moveTo(-46, 6)
            deck.lineTo(46, 6)
            deck.lineTo(38, -8)
            deck.lineTo(-38, -8)
            deck.closeSubpath()
            painter.drawPath(deck)
            painter.setBrush(QColor(58, 66, 84, 252))
            screen = QPainterPath()
            screen.moveTo(-36, -10)
            screen.lineTo(36, -10)
            screen.lineTo(32, -50)
            screen.lineTo(-32, -50)
            screen.closeSubpath()
            painter.drawPath(screen)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(122, 170, 196, 235))
            painter.drawRoundedRect(QRectF(-27, -45, 54, 31), 2, 2)
            painter.setPen(QPen(QColor(88, 88, 100, 215), 1.4))
            for index in range(4):
                key_x = -30 + index * 4
                painter.drawLine(QPointF(key_x, 4), QPointF(key_x, -6))
        elif prop == "phone":
            hand_x, hand_y = self._hand_anchor()
            painter.translate(hand_x + 2, hand_y - 2 + bob * 0.5)
            painter.rotate(-14 + self._wrist_angle(0.5))
            painter.setPen(QPen(QColor(95, 90, 100, 240), 2.4))
            painter.setBrush(QColor(74, 82, 100, 252))
            painter.drawRoundedRect(QRectF(-10, -20, 21, 40), 5, 5)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(150, 210, 235, 235))
            painter.drawRoundedRect(QRectF(-7, -16, 15, 26), 2, 2)
            painter.setBrush(QColor(212, 222, 236, 225))
            painter.drawEllipse(QRectF(-2, 14, 5, 5))
        elif prop == "wish":
            hand_x, hand_y = self._hand_anchor()
            second = self._second_hand_anchor()
            if second is None:
                star_x, star_y = hand_x + 24, hand_y + 26
            else:
                star_x = (hand_x + second[0]) / 2
                star_y = (hand_y + second[1]) / 2 + 20
            self._sparkle(painter, star_x - 26, star_y - 10 + bob, 13.0, 210)
            self._sparkle(painter, star_x + 24, star_y + 8 + bob, 10.0, 180)
            self._star(painter, star_x, star_y + bob)
        painter.restore()

    def _prop_pencil(
        self, painter: QPainter, x: float, y: float, angle: float
    ) -> None:
        """笔杆 + 笔尖，握在手上（x, y 是手尖，sprite 坐标）。"""
        painter.save()
        painter.translate(x, y)
        painter.rotate(angle + self._wrist_angle(0.4))
        painter.setPen(QPen(QColor(70, 90, 120, 235), 2.0))
        painter.setBrush(QColor(104, 138, 178, 252))
        painter.drawRoundedRect(QRectF(-7, -4.5, 28, 9), 3, 3)
        painter.setBrush(QColor(248, 234, 206, 252))
        tip = QPainterPath()
        tip.moveTo(21, -4.5)
        tip.lineTo(32, 0)
        tip.lineTo(21, 4.5)
        tip.closeSubpath()
        painter.drawPath(tip)
        painter.setPen(QPen(QColor(60, 60, 68, 250), 2.6))
        painter.drawLine(QPointF(26, 0), QPointF(31, 0))
        painter.restore()

    def _draw_expression(self, painter: QPainter, state: PetState) -> None:
        expression = state.expression
        if expression == "neutral" or expression == "sleepy":
            return
        now = time.monotonic()
        if expression == "blush":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(240, 110, 132, 140))
            painter.drawEllipse(QRectF(176, 199, 40, 17))
            painter.drawEllipse(QRectF(296, 199, 40, 17))
        elif expression == "heart":
            for index in range(3):
                phase = (now * 0.7 + index * 0.33) % 1.0
                x = 262 + index * 11 + math.sin(now * 3.0 + index) * 4
                y = 48 - phase * 38
                self._heart(
                    painter,
                    x,
                    y,
                    26.0 * (1.0 - phase * 0.35),
                    int(235 * (1.0 - phase * 0.8)),
                )
        elif expression == "annoyed":
            pen = QPen(QColor(214, 79, 60, 235), 6)
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(186, 52), QPointF(208, 74))
            painter.drawLine(QPointF(208, 52), QPointF(186, 74))
            painter.drawLine(QPointF(180, 42), QPointF(214, 42))
            painter.drawLine(QPointF(180, 84), QPointF(214, 84))
        elif expression == "surprised":
            self._symbol_exclaim(painter, 306, 58)
        elif expression == "sparkle":
            hand = self._raised_hand()
            if hand is not None:
                hand_x, hand_y = hand
                self._sparkle_burst(
                    painter,
                    hand_x,
                    hand_y,
                    now,
                    ((-26, -20, 20.0), (-37, 5, 13.0), (-6, -38, 11.0)),
                )
            else:
                for index in range(3):
                    phase = (now * 0.9 + index * 0.33) % 1.0
                    x = (248, 190, 318)[index] + math.sin(now * 2.4 + index) * 5
                    y = (46, 72, 54)[index] - phase * 10
                    self._sparkle(
                        painter,
                        x,
                        y,
                        22.0 * (1.0 - phase * 0.25),
                        int(235 * (1.0 - phase * 0.5)),
                    )
        elif expression == "wink":
            if state.frame == "idle":
                wink = self.sprites.wink_patch(self.outfit)
                if wink is not None:
                    patch, x, y = wink
                    painter.drawImage(QPointF(x, y), patch)
            self._sparkle(painter, 312, 172, 13.0, 220)
        elif expression == "tears":
            self._drop(painter, 232, 232, 11, QColor(120, 200, 255, 230))
            self._drop(painter, 284, 232, 11, QColor(120, 200, 255, 230))
            self._drop(painter, 300, 218, 7, QColor(160, 220, 255, 200))
            pen = QPen(QColor(150, 80, 55, 220), 3)
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(252, 240), QPointF(258, 237))
            painter.drawLine(QPointF(258, 237), QPointF(264, 241))
        elif expression == "pout":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(240, 110, 132, 155))
            painter.drawEllipse(QRectF(193, 209, 42, 20))
            painter.drawEllipse(QRectF(277, 209, 42, 20))
            pen = QPen(QColor(150, 80, 70, 235), 3)
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            painter.setBrush(QColor(206, 116, 108, 235))
            painter.drawEllipse(QRectF(250, 229, 12, 9))
            painter.setBrush(Qt.NoBrush)
            painter.drawLine(QPointF(246, 226), QPointF(242, 224))
            painter.drawLine(QPointF(266, 226), QPointF(270, 224))
        elif expression == "confused":
            painter.save()
            path = QPainterPath()
            path.moveTo(308, 50)
            path.cubicTo(308, 38, 328, 36, 332, 49)
            path.cubicTo(334, 58, 320, 60, 320, 68)
            pen = QPen(QColor(255, 248, 238, 245), 10)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 248, 238, 245))
            painter.drawEllipse(QRectF(314.5, 77, 11, 11))
            pen = QPen(QColor(120, 70, 40, 245), 4.6)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            painter.drawPath(path)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(120, 70, 40, 245))
            painter.drawEllipse(QRectF(317, 79.5, 6, 6))
            painter.restore()
        elif expression == "shy":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(240, 110, 132, 165))
            painter.drawEllipse(QRectF(180, 203, 38, 18))
            painter.drawEllipse(QRectF(294, 203, 38, 18))
            pen = QPen(QColor(255, 245, 235, 235), 3.4)
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            for side in (-1, 1):
                base_x = 330 if side > 0 else 176
                for index in range(2):
                    offset = index * 13
                    painter.drawLine(
                        QPointF(base_x + side * offset, 154 + offset),
                        QPointF(base_x + side * (offset + 12), 142 + offset),
                    )
        elif expression == "dizzy":
            for x, y in ((215, 200), (288, 199)):
                self._spiral(painter, x, y, 26, QColor(255, 250, 240, 235), width=7.0)
                self._spiral(painter, x, y, 26, QColor(95, 55, 25, 245))
            for index, (x, y) in enumerate(((224, 66), (286, 52), (322, 96))):
                phase = (now * 0.8 + index * 0.3) % 1.0
                alpha = int(230 * (1.0 - phase * 0.5))
                self._sparkle(
                    painter,
                    x,
                    y - phase * 8,
                    15.0,
                    alpha,
                    QColor(255, 250, 240, alpha),
                )
        elif expression == "sweat":
            self._drop(painter, 314, 174, 15, QColor(120, 200, 255, 235))
            self._drop(painter, 300, 192, 8, QColor(160, 220, 255, 210))
            painter.setPen(QPen(QColor(255, 255, 255, 210), 2))
            painter.drawLine(QPointF(310, 168), QPointF(313, 176))
        elif expression == "expect":
            for x in (215, 288):
                self._sparkle(
                    painter,
                    x,
                    200,
                    28.0,
                    235,
                    QColor(255, 250, 240, 240),
                )
                self._sparkle(painter, x, 200, 19.0, 245)
            pen = QPen(QColor(150, 80, 55, 220), 3)
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            path = QPainterPath()
            path.moveTo(252, 238)
            path.quadTo(258, 245, 264, 238)
            painter.drawPath(path)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(240, 110, 132, 120))
            painter.drawEllipse(QRectF(196, 212, 30, 15))
            painter.drawEllipse(QRectF(292, 212, 30, 15))

    @staticmethod
    def _heart(painter: QPainter, x: float, y: float, size: float, alpha: int) -> None:
        painter.save()
        painter.translate(x, y)
        painter.scale(size / 12.0, size / 12.0)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(232, 106, 122, alpha))
        painter.drawPath(_HEART_PATH)
        painter.restore()

    @staticmethod
    def _sparkle(
        painter: QPainter,
        x: float,
        y: float,
        size: float,
        alpha: int,
        color: QColor | None = None,
    ) -> None:
        painter.save()
        painter.translate(x, y)
        painter.scale(size / 10.0, size / 10.0)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color or QColor(233, 185, 73, alpha))
        painter.drawPath(_SPARKLE_PATH)
        painter.restore()

    @staticmethod
    def _drop(painter: QPainter, x: float, y: float, size: float, color: QColor) -> None:
        painter.save()
        painter.translate(x, y)
        painter.scale(size / 10.0, size / 10.0)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawPath(_DROP_PATH)
        painter.restore()

    @staticmethod
    def _spiral(
        painter: QPainter,
        x: float,
        y: float,
        size: float,
        color: QColor,
        width: float = 2.6,
    ) -> None:
        painter.save()
        painter.translate(x, y)
        painter.scale(size / 20.0, size / 20.0)
        pen = QPen(color, width)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(_SPIRAL_PATH)
        painter.restore()
