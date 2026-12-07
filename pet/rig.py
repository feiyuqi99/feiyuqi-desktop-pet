"""分层 rig：按 rig.json 绘制图层，并叠加弹簧动画与动作关键帧。"""
from __future__ import annotations

import json
import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap

from .animation import (
    DISPLAY_SCALE,
    DRAW_SIZE,
    SPRITE_FEET_X,
    SPRITE_FEET_Y,
    SPRITE_SLOT,
)
from .actions import ALL_ACTIONS, raise_arm_actions
from .actionclip import ActionPose, CLIPS, EMPTY_POSE
from .behavior import PetState

RIG_DIR = Path(__file__).resolve().parent.parent / "assets" / "rig"
# 精灵按 SPRITE_SLOT 摆：脚底落在 painter 原点，窗口再把原点放到地面线 FEET_Y。
SLOT = SPRITE_SLOT
HEAD_FOLLOW = 0.5
RAISE_ARM_ACTIONS = raise_arm_actions()


@dataclass(frozen=True)
class LegRig:
    split: float
    hip_y: float
    left_hip: float
    right_hip: float


@dataclass(frozen=True)
class RigLayer:
    role: str
    file: str
    depth: float
    anchor: tuple[float, float]
    frames: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class RigSpec:
    outfit: str
    canvas: int
    feet: tuple[float, float]
    draw_order: Sequence[str]
    layers: dict[str, RigLayer]
    hand: tuple[float, float] = (150.0, 200.0)


class RigLibrary:
    def __init__(self, root: Path = RIG_DIR) -> None:
        self.root = Path(root)
        self._specs: dict[str, RigSpec | None] = {}
        self._rigs: dict[str, object | None] = {}

    def spec(self, outfit: str) -> RigSpec | None:
        if outfit not in self._specs:
            self._specs[outfit] = self._load_spec(outfit)
        return self._specs[outfit]

    def _load_spec(self, outfit: str) -> RigSpec | None:
        path = self.root / outfit / "rig.json"
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            canvas = int(raw["canvas"])
            feet_raw = raw["feet"]
            feet = (float(feet_raw[0]), float(feet_raw[1]))
            draw_order = tuple(str(role) for role in raw["draw_order"])
            layers: dict[str, RigLayer] = {}
            for role, item in raw["layers"].items():
                frames = {
                    str(key): str(value)
                    for key, value in item.get("frames", {}).items()
                }
                layer = RigLayer(
                    role=str(role),
                    file=str(item["file"]),
                    depth=float(item["depth"]),
                    anchor=(float(item["anchor"][0]), float(item["anchor"][1])),
                    frames=frames,
                )
                for rel in (layer.file, *frames.values()):
                    if not (self.root / outfit / rel).is_file():
                        raise FileNotFoundError(rel)
                layers[layer.role] = layer
            if not draw_order or any(role not in layers for role in draw_order):
                raise ValueError("draw_order references unknown layer")
            hand_raw = raw.get("hand", [150, 200])
            return RigSpec(
                outfit=str(raw.get("outfit", outfit)),
                canvas=canvas,
                feet=feet,
                draw_order=draw_order,
                layers=layers,
                hand=(float(hand_raw[0]), float(hand_raw[1])),
            )
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            AttributeError,
        ) as exc:
            logging.warning("rig unavailable for %s: %s", outfit, exc)
            return None

    def get(self, outfit: str):
        if outfit in self._rigs:
            return self._rigs[outfit]
        spec = self.spec(outfit)
        rig = None
        if spec is not None:
            try:
                rig = Rig(spec, self.root)
            except (OSError, ValueError) as exc:
                logging.warning("rig failed for %s: %s", outfit, exc)
        self._rigs[outfit] = rig
        return rig


@dataclass
class Spring:
    value: float = 0.0
    velocity: float = 0.0

    def step(
        self,
        dt: float,
        target: float,
        stiffness: float = 70.0,
        damping: float = 12.0,
        limit: float = 3.0,
    ) -> float:
        dt = max(0.0, min(0.05, dt))
        accel = (target - self.value) * stiffness - self.velocity * damping
        self.velocity += accel * dt
        self.value = max(-limit, min(limit, self.value + self.velocity * dt))
        return self.value


@dataclass(frozen=True)
class LayerPose:
    dx: float = 0.0
    dy: float = 0.0
    angle: float = 0.0
    scale_y: float = 1.0
    pivot: tuple[float, float] = (0.0, 0.0)


@dataclass
class RigMotion:
    head_dy: Spring = field(default_factory=Spring)
    hair_angle: Spring = field(default_factory=Spring)
    hair_dx: Spring = field(default_factory=Spring)
    body_angle: Spring = field(default_factory=Spring)
    leg: Spring = field(default_factory=Spring)
    arm: Spring = field(default_factory=Spring)
    walk: Spring = field(default_factory=Spring)
    breath: float = 0.0
    walk_phase: float = 0.0
    action_name: str = ""
    action_t: float = 0.0
    ambient_name: str = ""
    ambient_t: float = 0.0
    clip: ActionPose = field(default_factory=ActionPose)
    blend_from: ActionPose = field(default_factory=ActionPose)
    blend_t: float = 0.0
    blend_duration: float = 0.0

    @staticmethod
    def _sample_clip(action: str, t: float, scale: float = 1.0) -> ActionPose:
        spec = ALL_ACTIONS.get(action)
        clip = CLIPS.get(action)
        if spec is None or clip is None:
            return EMPTY_POSE
        return clip.sample(t / max(0.05, spec.duration * max(0.5, scale)))

    def _target_pose(self, action: str, ambient: str, state: PetState) -> ActionPose:
        if action:
            return self._sample_clip(action, self.action_t, state.action_scale)
        if ambient == "focus":
            clip = CLIPS.get("read")
            if clip is not None:
                return clip.sample((self.ambient_t % 4.0) / 4.0)
        return EMPTY_POSE

    def update(self, dt: float, state: PetState, now: float) -> None:
        breath = math.sin(now * math.tau / 3.6)
        self.breath = breath
        # The head rides on the torso, so these are whole-upper-body offsets.
        head_dy_target = 0.35 * breath
        hair_target = -0.35 * breath
        hair_dx_target = 0.0
        body_target = 0.0
        leg_target = 0.0
        expression = state.expression
        action = state.action
        ambient = "" if action else state.ambient
        if action != self.action_name or ambient != self.ambient_name:
            # 记下切换前的姿态，用短暂混合避免头部/手部直接跳回中立位。
            self.blend_from = self.clip
            self.blend_t = 0.0
            if action:
                new_spec = ALL_ACTIONS.get(action)
                self.blend_duration = new_spec.blend_in if new_spec else 0.15
            elif self.action_name:
                old_spec = ALL_ACTIONS.get(self.action_name)
                self.blend_duration = old_spec.blend_out if old_spec else 0.18
            else:
                self.blend_duration = 0.22
            self.action_name = action
            self.ambient_name = ambient
            self.action_t = 0.0
            self.ambient_t = 0.0
        else:
            self.action_t += dt
            self.ambient_t += dt
        walk_target = (
            1.0
            if abs(state.move_speed) > 1.5 or state.action in ("walk", "march")
            else 0.0
        )
        self.walk.step(dt, walk_target, stiffness=60.0, damping=13.0, limit=1.0)
        if walk_target > 0.0:
            speed = abs(state.move_speed)
            rate = 1.6 if speed < 2.0 else min(2.9, max(1.2, speed / 40.0))
            self.walk_phase += dt * math.pi * rate

        if expression == "heart":
            head_dy_target += 0.8
            hair_target += 0.7
        elif expression == "blush":
            body_target -= 0.35
            head_dy_target += 0.25
            hair_target += 0.35
        elif expression == "surprised":
            head_dy_target -= 0.8
            hair_target -= 0.45
        elif expression == "annoyed":
            head_dy_target += 0.2
        elif expression == "wink":
            body_target += 0.2
            head_dy_target += 0.2
            hair_target += 0.2
        elif expression == "tears":
            head_dy_target += 0.6
            hair_target += 0.5
        elif expression == "pout":
            body_target -= 0.15
            head_dy_target += 0.2
        elif expression == "confused":
            body_target += 0.3
            hair_target -= 0.2
        elif expression == "shy":
            body_target -= 0.25
            head_dy_target += 0.7
            hair_target += 0.4
        elif expression == "dizzy":
            body_target += math.sin(now * 2.6) * 0.3
            hair_target += 0.2
        elif expression == "sweat":
            head_dy_target += 0.2
            hair_target -= 0.2
        elif expression == "expect":
            head_dy_target -= 0.3
            hair_target += 0.2

        action = state.action
        if action == "stretch":
            head_dy_target -= 0.6
            hair_target += 0.6
        elif action == "look":
            body_target += math.sin(now * 1.7) * 0.7
            hair_target += math.sin(now * 1.7 - 0.5) * 0.5
        elif action == "wave":
            body_target += 0.12
            hair_target += 0.3
        elif action == "yawn":
            head_dy_target += 0.5
            hair_target += 0.3
        elif action in ("drink", "eat", "read"):
            head_dy_target += 0.4
            hair_target += 0.2
        elif action == "umbrella":
            head_dy_target -= 0.3
            hair_target += 0.2

        spec = ALL_ACTIONS.get(action)
        motion = spec.motion if spec is not None else ""
        t = self.action_t
        target = self._target_pose(action, ambient, state)
        if self.blend_duration > 0.0:
            self.blend_t += dt
            amount = min(1.0, self.blend_t / self.blend_duration)
            eased = amount * amount * (3.0 - 2.0 * amount)
            target = self.blend_from.lerp(target, eased)
            if amount >= 1.0:
                self.blend_duration = 0.0
        self.clip = target
        if motion == "nod":
            head_dy_target += 0.9 * math.sin(t * 6.5)
            hair_target += 0.35 * math.sin(t * 6.5 - 0.4)
        elif motion == "shake":
            body_target += 0.6 * math.sin(t * 9.0)
        elif motion == "sway":
            body_target += 0.7 * math.sin(t * 3.2)
            hair_target += 0.4 * math.sin(t * 3.2 - 0.5)
        elif motion == "bounce":
            head_dy_target -= 0.8 * abs(math.sin(t * 5.0))
        elif motion == "lean":
            body_target += 0.5 * math.sin(t * 2.2)
        elif motion == "hands_face":
            head_dy_target += 0.35
            hair_target += 0.3
        elif motion == "clap":
            body_target += 0.5 * math.sin(t * 9.0)
            head_dy_target += 0.15
        elif motion == "dance":
            body_target += 1.0 * math.sin(t * 4.0)
            hair_target += 0.8 * math.sin(t * 4.0 - 0.4)
        elif motion == "pace":
            body_target += 0.25 * math.sin(t * 8.0)
            head_dy_target += 0.12 * abs(math.sin(t * 8.0))

        if state.mode in ("drag", "fall"):
            leg_target = 4.0
            body_target += max(-0.5, min(0.5, -state.tilt * 0.06))
            hair_target += max(-0.9, min(0.9, state.tilt * 0.12))
        elif state.move_speed:
            lean = max(-0.7, min(0.7, state.move_speed * 0.01))
            hair_dx_target = -lean * 1.2
            body_target += lean

        energy = max(0.0, min(1.0, state.music_energy))
        if energy > 0.0:
            beat = math.sin(state.music_phase)
            body_target += beat * 1.1 * energy
            head_dy_target += math.sin(state.music_phase - 0.3) * 0.45 * energy
            hair_target += math.sin(state.music_phase - 0.6) * 1.1 * energy
            hair_dx_target += math.sin(state.music_phase - 0.9) * 1.0 * energy
        if state.squash_y < 0.95:
            hair_target += 0.8

        self.head_dy.step(dt, head_dy_target, limit=2.0)
        self.hair_angle.step(dt, hair_target, stiffness=55.0, damping=9.0, limit=1.6)
        self.hair_dx.step(dt, hair_dx_target, limit=2.5)
        self.body_angle.step(dt, body_target, stiffness=45.0, damping=10.0, limit=1.6)
        self.leg.step(dt, leg_target, stiffness=60.0, damping=12.0, limit=6.0)
        base_arm = (
            1.0
            if (
                expression == "sparkle"
                and state.mode in ("pet", "poke")
            )
            or state.action in RAISE_ARM_ACTIONS
            else 0.0
        )
        arm_target = max(base_arm, self.clip.arm)
        self.arm.step(dt, arm_target, stiffness=90.0, damping=13.0, limit=1.2)


class Rig:
    def __init__(self, spec: RigSpec, root: Path) -> None:
        self.spec = spec
        self.hand = spec.hand
        self.motion = RigMotion()
        self.base_rotation = 0.0
        self._pixmaps: dict[str, QPixmap] = {}
        folder = Path(root) / spec.outfit
        for layer in spec.layers.values():
            for rel in (layer.file, *layer.frames.values()):
                if rel in self._pixmaps:
                    continue
                pixmap = QPixmap(str(folder / rel))
                if pixmap.isNull():
                    raise FileNotFoundError(rel)
                self._pixmaps[rel] = pixmap.scaled(
                    int(round(DRAW_SIZE)),
                    int(round(DRAW_SIZE)),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
        legs = spec.layers.get("legs")
        self._legs = (
            self._leg_rig(folder / legs.file) if legs is not None else None
        )
        # 锚点只由 rig.json 决定，每帧重算是纯浪费；缓存成绘制坐标。
        self._anchors = {
            role: (
                -DRAW_SIZE / 2 + layer.anchor[0] * DISPLAY_SCALE,
                SLOT.top() + layer.anchor[1] * DISPLAY_SCALE,
            )
            for role, layer in spec.layers.items()
        }
        self._body_pivot_value = self._anchors.get("body", (0.0, 0.0))
        # 补片：动作把胳膊/头挪开后，原素材里"从来没画过"的那块会漏成背景。
        # 这不是贴图 bug，是分层素材的硬切边——补片是所有图层下面的一张垫片，
        # 只在露出来的地方可见（见 tools/make_rig_patch.py）。
        self._patch: QPixmap | None = None
        patch_file = folder / "patch.png"
        if patch_file.exists():
            patch = QPixmap(str(patch_file))
            if not patch.isNull():
                self._patch = patch.scaled(
                    int(round(DRAW_SIZE)),
                    int(round(DRAW_SIZE)),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )

    def _anchor(self, layer: RigLayer) -> tuple[float, float]:
        return self._anchors[layer.role]

    def _pixmap(self, layer: RigLayer, frame: str) -> QPixmap:
        return self._pixmaps[layer.frames.get(frame, layer.file)]

    def draw(
        self,
        painter: QPainter,
        state: PetState,
        now: float,
        dt: float,
        overlay,
        base_rotation: float = 0.0,
    ) -> None:
        self.base_rotation = base_rotation
        self.motion.update(dt, state, now)
        whole_dy = self.motion.clip.whole_dy
        shifted = abs(whole_dy) > 0.01
        if shifted:
            painter.save()
            painter.translate(0, -whole_dy)
        frame = state.frame if state.frame in ("blink", "happy") else "idle"
        arm = max(0.0, min(1.0, self.motion.arm.value))
        if self._patch is not None:
            self._draw_patch(painter, state)
        for role in self.spec.draw_order:
            layer = self.spec.layers[role]
            if role == "left_arm" and arm > 0.99:
                continue
            if role == "arm_up" and arm < 0.01:
                continue
            opacity = 1.0
            layer_frame = frame
            if role == "left_arm":
                opacity = (1.0 - arm) ** 1.6
            elif role == "right_arm":
                # 双手动作或代码画的第二只手出现时，体表烘死的右臂要退场。
                if state.action == "wave_both":
                    hide = arm
                else:
                    hide = max(0.0, min(1.0, self.motion.clip.second_hand))
                opacity = (1.0 - hide) ** 1.4
            elif role == "arm_up":
                opacity = arm
                layer_frame = "stretch" if state.action == "stretch" else "wave"
                if state.action == "wave_both" and arm > 0.01:
                    painter.save()
                    painter.scale(-1.0, 1.0)
                    self._draw_layer(
                        painter, layer, layer_frame, state, opacity, now
                    )
                    painter.restore()
            self._draw_layer(
                painter, layer, layer_frame, state, opacity, now
            )
        painter.save()
        pivot_x, pivot_y = self._body_pivot()
        painter.translate(pivot_x, pivot_y + self.motion.head_dy.value * HEAD_FOLLOW)
        painter.rotate(self.motion.body_angle.value)
        painter.scale(1.0, 1.0 + 0.006 * self.motion.breath)
        painter.translate(-pivot_x, -pivot_y)
        painter.scale(DISPLAY_SCALE, DISPLAY_SCALE)
        painter.translate(-SPRITE_FEET_X, -SPRITE_FEET_Y)
        painter.setOpacity(1.0)
        overlay(painter)
        self._draw_second_hand(painter, state, now)
        painter.restore()
        if shifted:
            painter.restore()

    def _body_pivot(self) -> tuple[float, float]:
        return self._body_pivot_value

    def hand_point(self, state: PetState, now: float) -> tuple[float, float]:
        layer = self.spec.layers.get("arm_up")
        clip = self.motion.clip
        if layer is None:
            return self.hand[0] + clip.hand_dx, self.hand[1] + clip.hand_dy
        arm = max(0.0, min(1.0, self.motion.arm.value))
        if arm <= 0.01:
            return self.hand[0] + clip.hand_dx, self.hand[1] + clip.hand_dy
        pose = self.pose(layer, state)
        raise_t = 1.0 - arm
        # 与 _draw_layer 里 arm_up 的变换保持一致：pose 的旋转/位移是共用的，
        # 举臂补偿叠加在它上面，漏掉 pose 会让锚点和画出来的手错开。
        angle = pose.angle + 10.0 * raise_t
        dy = pose.dy + 5.0 * raise_t - 1.2 * arm
        if state.action == "wave":
            angle += math.sin(now * 9.0) * 4.0 * arm
        ax, ay = layer.anchor
        hx, hy = self.hand
        rad = math.radians(angle)
        vx = hx - ax
        vy = hy - ay
        return (
            ax + pose.dx / DISPLAY_SCALE + vx * math.cos(rad) - vy * math.sin(rad) + clip.hand_dx,
            ay + dy / DISPLAY_SCALE + vx * math.sin(rad) + vy * math.cos(rad) + clip.hand_dy,
        )

    def second_hand_point(self, state: PetState, now: float) -> tuple[float, float]:
        """另一只手的手尖，512 sprite 坐标。

        镜像轴用**身体中线**（canvas/2），不是肩锚点：肩锚点在 x=200，
        以它为轴镜像会把第二只手推到脸中间；以中线镜像才是真正的左右对称，
        两只手分别落在头两侧，和 wave_both 的整层镜像观感一致。
        """
        center = self.spec.canvas / 2.0
        hx, hy = self.hand_point(state, now)
        return 2.0 * center - hx, hy

    def pose(self, layer: RigLayer, state: PetState) -> LayerPose:
        ax, ay = self._anchor(layer)
        dx = (layer.depth - 0.8) * state.tilt * 0.35
        dy = 0.0
        angle = 0.0
        scale_y = 1.0
        pivot = (ax, ay)
        body = self.motion.body_angle.value
        breath = 1.0 + 0.006 * self.motion.breath
        role = layer.role
        clip = self.motion.clip
        if role == "head" or role == "body":
            dy += self.motion.head_dy.value * HEAD_FOLLOW
            angle += body
            scale_y *= breath
            if role == "head":
                dx += clip.head_dx
                dy += clip.head_dy
                angle += clip.head_angle
                pivot = self._body_pivot()
            else:
                dx += clip.body_dx
                dy += clip.body_dy
                angle += clip.body_angle
        elif role == "left_arm":
            dx += clip.body_dx
            dy += self.motion.head_dy.value * HEAD_FOLLOW + clip.body_dy
            angle += body
            scale_y *= breath
            pivot = self._body_pivot()
        elif role == "right_arm":
            dx += clip.body_dx
            dy += self.motion.head_dy.value * HEAD_FOLLOW + clip.body_dy
            # 与左臂反向摆动，避免两臂像一根棍子。
            angle += body - clip.left_arm_angle * 0.6
            scale_y *= breath
            pivot = self._body_pivot()
        elif role == "side_hair":
            dx += self.motion.hair_dx.value + clip.hair_dx + clip.head_dx * 0.8
            dy += self.motion.head_dy.value * 0.35 + clip.head_dy * 0.35 + clip.body_dy * 0.4
            angle += self.motion.hair_angle.value + body * 0.5 + clip.hair_angle + clip.head_angle * 0.5
        elif role == "legs":
            angle += self.motion.leg.value
        elif role == "arm_up":
            angle += body + clip.arm_angle
        walk = max(0.0, min(1.0, self.motion.walk.value))
        if walk > 0.01 and role != "legs":
            phase = self.motion.walk_phase
            dy -= 0.9 * walk * abs(math.cos(phase))
            dx += 0.4 * walk * math.sin(phase)
        return LayerPose(dx, dy, angle, scale_y, pivot)

    def _leg_rig(self, path: Path) -> "LegRig":
        image = QImage(str(path)).convertToFormat(QImage.Format_ARGB32)
        fallback = LegRig(
            split=-DRAW_SIZE / 2 + self.spec.canvas * DISPLAY_SCALE / 2,
            hip_y=SLOT.top() + 430 * DISPLAY_SCALE,
            left_hip=-DRAW_SIZE / 2 + 226 * DISPLAY_SCALE,
            right_hip=-DRAW_SIZE / 2 + 286 * DISPLAY_SCALE,
        )
        if image.isNull():
            return fallback
        width, height = image.width(), image.height()
        min_x, max_x, min_y, max_y = width, -1, height, -1
        # 直接读 ARGB32 的 alpha 字节，比逐像素 pixelColor() 快一个数量级；
        # 首次加载 rig 的卡顿几乎都在这里。
        stride = image.bytesPerLine()
        bits = memoryview(image.constBits()).cast("B")
        for y in range(0, height, 2):
            row = y * stride
            for x in range(0, width, 2):
                if bits[row + x * 4 + 3] <= 8:
                    continue
                min_x = min(min_x, x)
                max_x = max(max_x, x)
                min_y = min(min_y, y)
                max_y = max(max_y, y)
        if max_x < 0:
            return fallback
        center = self.spec.canvas / 2
        hip = min_y + (max_y - min_y) * 0.18
        return LegRig(
            split=-DRAW_SIZE / 2 + center * DISPLAY_SCALE,
            hip_y=SLOT.top() + hip * DISPLAY_SCALE,
            left_hip=-DRAW_SIZE / 2 + ((min_x + center) / 2) * DISPLAY_SCALE,
            right_hip=-DRAW_SIZE / 2 + ((center + max_x) / 2) * DISPLAY_SCALE,
        )

    def _draw_legs(
        self,
        painter: QPainter,
        pixmap: QPixmap,
        pose: LayerPose,
    ) -> None:
        legs = self._legs
        walk = max(0.0, min(1.0, self.motion.walk.value))
        phase = self.motion.walk_phase
        step = math.sin(phase)
        swing = 9.0 * walk * step
        clip_swing = self.motion.clip.leg_swing
        lift = 1.8 * walk
        bleed = 12.0
        painter.setOpacity(1.0)
        if walk > 0.01:
            painter.save()
            painter.setClipRect(
                QRectF(legs.split - 5.0, SLOT.top(), 10.0, SLOT.height())
            )
            painter.translate(pose.dx, pose.dy)
            painter.drawPixmap(SLOT, pixmap, pixmap.rect())
            painter.restore()
        right_clip = QRectF(
            legs.split - bleed,
            SLOT.top(),
            SLOT.right() - legs.split + bleed + 2.0,
            SLOT.height(),
        )
        left_clip = QRectF(
            SLOT.left() - 2.0,
            SLOT.top(),
            legs.split - SLOT.left() + 2.0 + bleed,
            SLOT.height(),
        )
        self._draw_leg_half(
            painter,
            pixmap,
            (legs.right_hip, legs.hip_y),
            right_clip,
            pose.dx,
            pose.dy - max(0.0, -step) * lift,
            pose.angle - swing - clip_swing,
            pose.scale_y,
        )
        self._draw_leg_half(
            painter,
            pixmap,
            (legs.left_hip, legs.hip_y),
            left_clip,
            pose.dx,
            pose.dy - max(0.0, step) * lift,
            pose.angle + swing + clip_swing,
            pose.scale_y,
        )

    @staticmethod
    def _draw_leg_half(
        painter: QPainter,
        pixmap: QPixmap,
        pivot: tuple[float, float],
        clip: QRectF,
        dx: float,
        dy: float,
        angle: float,
        scale_y: float,
    ) -> None:
        pivot_x, pivot_y = pivot
        painter.save()
        painter.setClipRect(clip)
        painter.translate(dx, dy)
        painter.translate(pivot_x, pivot_y)
        painter.rotate(angle)
        painter.scale(1.0, scale_y)
        painter.translate(-pivot_x, -pivot_y)
        painter.drawPixmap(SLOT, pixmap, pixmap.rect())
        painter.restore()

    def _draw_layer(
        self,
        painter: QPainter,
        layer: RigLayer,
        frame: str,
        state: PetState,
        opacity: float,
        now: float,
    ) -> None:
        if opacity <= 0.01:
            return
        pixmap = self._pixmap(layer, frame)
        pose = self.pose(layer, state)
        dy = pose.dy
        angle = pose.angle
        if layer.role == "arm_up":
            raise_t = 1.0 - opacity
            dy += 5.0 * raise_t - 1.2 * opacity
            angle += 10.0 * raise_t
            if state.action == "wave":
                angle += math.sin(now * 9.0) * 4.0 * opacity
        pivot_x, pivot_y = pose.pivot
        painter.save()
        if layer.role == "legs" and self.base_rotation:
            painter.rotate(-self.base_rotation)
        if layer.role == "legs" and self._legs is not None:
            self._draw_legs(painter, pixmap, pose)
            painter.restore()
            return
        painter.setOpacity(opacity)
        painter.translate(pivot_x + pose.dx, pivot_y + dy)
        painter.rotate(angle)
        painter.scale(1.0, pose.scale_y)
        painter.translate(-pivot_x, -pivot_y)
        if layer.role == "left_arm":
            left_angle = self.motion.clip.left_arm_angle
            if abs(left_angle) > 0.01:
                ax, ay = self._anchor(layer)
                painter.translate(ax, ay)
                painter.rotate(left_angle)
                painter.translate(-ax, -ay)
        painter.drawPixmap(SLOT, pixmap, pixmap.rect())
        painter.restore()

    def _draw_patch(self, painter: QPainter, state: PetState) -> None:
        """补片跟身体走（同一套 pose 变换），所以姿势怎么变它都粘在躯干上。"""
        body = self.spec.layers.get("body")
        if body is None or self._patch is None:
            return
        pose = self.pose(body, state)
        pivot_x, pivot_y = pose.pivot
        painter.save()
        painter.setOpacity(1.0)
        painter.translate(pivot_x + pose.dx, pivot_y + pose.dy)
        painter.rotate(pose.angle)
        painter.scale(1.0, pose.scale_y)
        painter.translate(-pivot_x, -pivot_y)
        painter.drawPixmap(SLOT, self._patch, self._patch.rect())
        painter.restore()

    def _draw_second_hand(
        self, painter: QPainter, state: PetState, now: float
    ) -> None:
        """双手动作的第二只手：代码画的肤色圆手，位置跟随 clip 关键帧。

        只在 clip.second_hand（0..1）大于阈值时绘制；alpha 随它淡入淡出，
        所以动作结束回到 neutral 时手自然消失，不需要额外状态。
        wave_both 例外：draw() 已经把 arm_up 整层镜像画出第二只手，
        再画一只会变成三只手。
        """
        if state.action == "wave_both":
            return
        clip = self.motion.clip
        alpha = max(0.0, min(1.0, clip.second_hand))
        if alpha <= 0.05:
            return
        hx, hy = self.second_hand_point(state, now)
        center = self.spec.canvas / 2.0
        arm = self.spec.layers.get("left_arm")
        ax, ay = (2.0 * center - arm.anchor[0], arm.anchor[1]) if arm else (2.0 * center - 185.0, 290.0)
        vx, vy = hx - ax, hy - ay
        length = math.hypot(vx, vy) or 1.0
        ux, uy = vx / length, vy / length
        # 袖子只画靠近手腕的一段，避免一条粗线横穿头发
        start_x, start_y = hx - ux * min(length * 0.62, 46.0), hy - uy * min(length * 0.62, 46.0)
        cuff_x, cuff_y = hx - ux * 13.0, hy - uy * 13.0
        painter.save()
        painter.setOpacity(alpha)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(43, 43, 51, 255), 24.0, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(start_x, start_y), QPointF(cuff_x, cuff_y))
        painter.setPen(QPen(QColor(247, 243, 236, 245), 29.0, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(cuff_x - ux * 5.0, cuff_y - uy * 5.0), QPointF(cuff_x + ux * 5.0, cuff_y + uy * 5.0))
        painter.setPen(QPen(QColor(120, 70, 40, 230), 2.2))
        painter.setBrush(QColor(250, 220, 190, 255))
        painter.drawEllipse(QRectF(hx - 15.0, hy - 15.0, 30.0, 30.0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 240, 225, 200))
        painter.drawEllipse(QRectF(hx - 9.0, hy - 10.0, 12.0, 9.0))
        painter.restore()
