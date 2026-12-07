"""动作关键帧：把每个动作拆成可插值的姿态关键帧。"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, fields


@dataclass(frozen=True)
class ActionPose:
    head_dx: float = 0.0
    head_dy: float = 0.0
    head_angle: float = 0.0
    body_dx: float = 0.0
    body_dy: float = 0.0
    body_angle: float = 0.0
    hair_dx: float = 0.0
    hair_angle: float = 0.0
    arm: float = 0.0
    arm_angle: float = 0.0
    left_arm_angle: float = 0.0
    hand_dx: float = 0.0
    hand_dy: float = 0.0
    leg_swing: float = 0.0
    whole_dy: float = 0.0
    second_hand: float = 0.0

    def lerp(self, other: ActionPose, amount: float) -> ActionPose:
        amount = max(0.0, min(1.0, amount))
        values = {
            item.name: getattr(self, item.name)
            + (getattr(other, item.name) - getattr(self, item.name)) * amount
            for item in fields(self)
        }
        return ActionPose(**values)


EMPTY_POSE = ActionPose()


def _smoothstep(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return value * value * (3.0 - 2.0 * value)


def _ease_in(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return value * value


def _ease_out(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return 1.0 - (1.0 - value) * (1.0 - value)


def _ease_in_out(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return value * value * value * (value * (value * 6.0 - 15.0) + 10.0)


EASES = {
    "linear": lambda value: max(0.0, min(1.0, value)),
    "smooth": _smoothstep,
    "in": _ease_in,
    "out": _ease_out,
    "in_out": _ease_in_out,
}


@dataclass(frozen=True)
class Key:
    at: float
    pose: ActionPose
    ease: str = "smooth"

    def __iter__(self):
        yield self.at
        yield self.pose

    def __getitem__(self, index: int):
        return (self.at, self.pose)[index]


@dataclass(frozen=True)
class Clip:
    frames: Sequence[Key]

    def __post_init__(self) -> None:
        # 兼容旧测试/工具直接传 (time, pose) 元组。
        normalized = tuple(
            frame if isinstance(frame, Key) else Key(frame[0], frame[1])
            for frame in self.frames
        )
        object.__setattr__(self, "frames", normalized)

    def sample(self, progress: float) -> ActionPose:
        if not self.frames:
            return EMPTY_POSE
        progress = max(0.0, min(1.0, progress))
        if progress <= self.frames[0].at:
            return self.frames[0].pose
        if progress >= self.frames[-1].at:
            return self.frames[-1].pose
        for start, end in zip(self.frames, self.frames[1:]):
            if progress <= end.at:
                span = max(1e-6, end.at - start.at)
                ease = EASES.get(start.ease, _smoothstep)
                return start.pose.lerp(end.pose, ease((progress - start.at) / span))
        return self.frames[-1].pose


# noinspection PyPep8Naming
def K(progress: float, ease: str = "smooth", **values: float) -> Key:
    if ease not in EASES:
        raise ValueError(f"unknown easing: {ease}")
    return Key(progress, ActionPose(**values), ease)


# noinspection PyPep8Naming
def C(*frames: Key) -> Clip:
    return Clip(tuple(frames))


NEUTRAL = K(0.0)

CLIPS: dict[str, Clip] = {
    # 日常
    "stretch": C(
        NEUTRAL,
        K(0.25, arm=1.0, arm_angle=8.0, head_dy=-9.0, head_angle=-4.0, body_dy=-4.0, body_angle=3.0, whole_dy=2.0, hair_angle=4.0),
        K(0.55, arm=1.0, arm_angle=4.0, head_dy=-7.0, head_angle=-3.0, body_dy=-3.0, body_angle=2.0, whole_dy=1.0, hair_angle=3.0),
        K(0.78, arm=0.65, head_dy=-2.0, body_dy=-1.0, hair_angle=1.0),
        K(1.0),
    ),
    "look": C(
        NEUTRAL,
        K(0.16, head_dx=-11.0, head_angle=-7.0, body_angle=-3.0, body_dx=-2.0, hair_dx=6.0, hair_angle=3.0),
        K(0.34, head_dx=-7.0, head_angle=-4.0, body_angle=-2.0, hair_dx=4.0),
        K(0.58, head_dx=11.0, head_angle=7.0, body_angle=3.0, body_dx=2.0, hair_dx=-6.0, hair_angle=-3.0),
        K(0.78, head_dx=5.0, head_angle=3.0, body_angle=1.0, hair_dx=-3.0),
        K(1.0),
    ),
    "yawn": C(
        NEUTRAL,
        K(0.2, arm=0.85, arm_angle=12.0, head_dy=-5.0, head_angle=-4.0, body_dy=-2.0, hair_angle=2.0),
        K(0.5, arm=0.8, arm_angle=15.0, head_dy=-7.0, head_angle=-6.0, body_dy=-3.0, hair_angle=3.0),
        K(0.75, arm=0.4, head_dy=3.0, head_angle=2.0, body_dy=1.0),
        K(1.0),
    ),
    "drink": C(
        NEUTRAL,
        K(0.18, arm=0.9, arm_angle=16.0, head_dy=-4.0, head_angle=-5.0, hand_dy=-8.0),
        K(0.55, arm=0.92, arm_angle=18.0, head_dy=-6.0, head_angle=-7.0, hand_dy=-10.0),
        K(0.78, arm=0.85, arm_angle=14.0, head_dy=-3.0, head_angle=-4.0, hand_dy=-6.0),
        K(1.0),
    ),
    "eat": C(
        NEUTRAL,
        K(0.15, arm=0.85, arm_angle=10.0, head_dy=-3.0, hand_dy=-6.0),
        K(0.35, arm=0.9, arm_angle=13.0, head_dy=-4.0, head_angle=-2.0, hand_dy=-8.0),
        K(0.55, arm=0.85, arm_angle=10.0, head_dy=-2.0, hand_dy=-6.0),
        K(0.72, arm=0.9, arm_angle=13.0, head_dy=-4.0, head_angle=-2.0, hand_dy=-8.0),
        K(1.0),
    ),
    "umbrella": C(
        NEUTRAL,
        K(0.18, arm=1.0, arm_angle=10.0, head_dy=-3.0, body_dy=-1.0),
        K(0.45, arm=1.0, arm_angle=8.0, body_angle=2.0, body_dx=1.0, head_angle=-2.0),
        K(0.72, arm=1.0, arm_angle=11.0, body_angle=-2.0, body_dx=-1.0, head_angle=2.0),
        K(1.0),
    ),
    "read": C(
        NEUTRAL,
        K(0.2, arm=0.55, arm_angle=36.0, head_dy=5.0, head_angle=4.0, body_dy=2.0, body_angle=3.0, hand_dx=25.0, hand_dy=38.0, left_arm_angle=8.0, second_hand=1.0),
        K(0.55, arm=0.55, arm_angle=38.0, head_dy=6.0, head_angle=5.0, body_dy=2.0, body_angle=3.0, hand_dx=28.0, hand_dy=40.0, left_arm_angle=8.0, second_hand=1.0),
        K(0.75, arm=0.55, arm_angle=36.0, head_dy=4.0, head_angle=3.0, hand_dx=25.0, hand_dy=38.0, left_arm_angle=5.0, second_hand=1.0),
        K(1.0),
    ),
    "comb": C(
        NEUTRAL,
        K(0.18, arm=0.9, arm_angle=4.0, head_dx=-3.0, head_angle=-3.0, hand_dx=-10.0, hand_dy=-10.0),
        K(0.38, arm=0.9, arm_angle=-5.0, head_dx=-4.0, head_angle=-4.0, hand_dx=-12.0, hand_dy=-12.0),
        K(0.58, arm=0.9, arm_angle=6.0, head_dx=-3.0, head_angle=-3.0, hand_dx=-10.0, hand_dy=-10.0),
        K(0.78, arm=0.9, arm_angle=-4.0, head_dx=-2.0, head_angle=-2.0, hand_dx=-8.0, hand_dy=-8.0),
        K(1.0),
    ),
    "wash_face": C(
        NEUTRAL,
        K(0.18, arm=0.95, arm_angle=8.0, head_dy=4.0, head_angle=2.0, body_dy=2.0, hand_dx=-24.0, hand_dy=-16.0, second_hand=0.6),
        K(0.36, arm=0.95, arm_angle=-8.0, head_dy=5.0, head_angle=3.0, body_dy=2.0, hand_dx=-18.0, hand_dy=-12.0, second_hand=0.6),
        K(0.58, arm=0.95, arm_angle=9.0, head_dy=4.0, head_angle=2.0, body_dy=2.0, hand_dx=-24.0, hand_dy=-16.0, second_hand=0.6),
        K(0.78, arm=0.9, arm_angle=-6.0, head_dy=3.0, hand_dx=-18.0, hand_dy=-12.0, second_hand=0.5),
        K(1.0),
    ),
    "brush_teeth": C(
        NEUTRAL,
        K(0.18, arm=0.9, arm_angle=6.0, head_dx=-2.0, head_angle=-3.0, hand_dx=-12.0, hand_dy=-16.0),
        K(0.38, arm=0.9, arm_angle=-6.0, head_dx=-3.0, head_angle=-4.0, hand_dx=-15.0, hand_dy=-18.0),
        K(0.58, arm=0.9, arm_angle=6.0, head_dx=-2.0, head_angle=-3.0, hand_dx=-12.0, hand_dy=-16.0),
        K(0.78, arm=0.85, arm_angle=-4.0, head_dx=-1.0, head_angle=-2.0, hand_dx=-10.0, hand_dy=-14.0),
        K(1.0),
    ),
    "tidy_collar": C(
        NEUTRAL,
        K(0.2, arm=0.7, arm_angle=22.0, head_dy=4.0, body_dy=2.0, hand_dy=28.0, left_arm_angle=10.0, second_hand=0.5),
        K(0.48, arm=0.7, arm_angle=25.0, head_dy=5.0, body_dy=2.0, hand_dy=32.0, left_arm_angle=12.0, second_hand=0.5),
        K(0.72, arm=0.65, arm_angle=20.0, head_dy=3.0, body_dy=1.0, hand_dy=26.0, left_arm_angle=8.0, second_hand=0.4),
        K(1.0),
    ),
    "pat_dust": C(
        NEUTRAL,
        K(0.18, body_angle=6.0, body_dy=4.0, head_dy=2.0, left_arm_angle=18.0, arm_angle=0.0),
        K(0.3, body_angle=7.0, body_dy=5.0, head_dy=2.0, left_arm_angle=22.0, hand_dx=-8.0, hand_dy=42.0),
        K(0.46, body_angle=5.0, body_dy=3.0, head_dy=1.0, left_arm_angle=16.0, hand_dx=-6.0, hand_dy=38.0),
        K(0.62, body_angle=7.0, body_dy=5.0, head_dy=2.0, left_arm_angle=22.0, hand_dx=-8.0, hand_dy=42.0),
        K(1.0),
    ),
    "look_around": C(
        NEUTRAL,
        K(0.16, head_dx=-13.0, head_angle=-8.0, body_angle=-3.0, hair_dx=7.0, hair_angle=3.0),
        K(0.32, head_dx=0.0, head_angle=0.0),
        K(0.52, head_dx=13.0, head_angle=8.0, body_angle=3.0, hair_dx=-7.0, hair_angle=-3.0),
        K(0.7, head_dx=0.0, head_angle=0.0),
        K(1.0),
    ),
    "tiptoe": C(
        NEUTRAL,
        K(0.25, whole_dy=5.0, body_dy=-2.0, head_dy=-2.0, arm=0.3, left_arm_angle=8.0),
        K(0.55, whole_dy=6.0, body_dy=-2.0, head_dy=-2.0, arm=0.35, left_arm_angle=10.0),
        K(0.78, whole_dy=2.0, body_dy=-1.0, head_dy=-1.0, arm=0.15, left_arm_angle=4.0),
        K(1.0),
    ),
    "march": C(
        NEUTRAL,
        K(0.2, body_dy=-2.0, head_dy=-1.0, arm=0.2, left_arm_angle=10.0, leg_swing=3.0),
        K(0.4, body_dy=1.0, head_dy=0.0, arm=0.2, left_arm_angle=-6.0, leg_swing=-3.0),
        K(0.6, body_dy=-2.0, head_dy=-1.0, arm=0.2, left_arm_angle=10.0, leg_swing=3.0),
        K(0.8, body_dy=1.0, head_dy=0.0, arm=0.2, left_arm_angle=-6.0, leg_swing=-3.0),
        K(1.0),
    ),
    "wave": C(
        NEUTRAL,
        K(0.15, arm=1.0, arm_angle=4.0, body_angle=2.0, head_angle=-2.0),
        K(0.3, arm=1.0, arm_angle=12.0, body_angle=3.0, head_angle=-3.0),
        K(0.45, arm=1.0, arm_angle=-4.0, body_angle=1.0, head_angle=-1.0),
        K(0.6, arm=1.0, arm_angle=12.0, body_angle=3.0, head_angle=-3.0),
        K(0.78, arm=1.0, arm_angle=-2.0, body_angle=1.0),
        K(1.0),
    ),
    "wave_both": C(
        NEUTRAL,
        K(0.16, arm=1.0, arm_angle=8.0, body_angle=2.0, head_angle=-2.0, second_hand=0.8),
        K(0.34, arm=1.0, arm_angle=-8.0, body_angle=-2.0, head_angle=2.0, second_hand=1.0),
        K(0.52, arm=1.0, arm_angle=10.0, body_angle=2.0, head_angle=-2.0, second_hand=1.0),
        K(0.7, arm=1.0, arm_angle=-6.0, body_angle=-2.0, head_angle=2.0, second_hand=0.8),
        K(1.0),
    ),
    "heart_hands": C(
        NEUTRAL,
        K(0.22, arm=0.95, arm_angle=28.0, head_dy=2.0, head_angle=3.0, body_dy=1.0, hand_dx=-18.0, hand_dy=8.0, second_hand=0.8),
        K(0.5, arm=0.98, arm_angle=32.0, head_dy=3.0, head_angle=4.0, body_dy=2.0, hand_dx=-22.0, hand_dy=5.0, second_hand=1.0),
        K(0.76, arm=0.92, arm_angle=28.0, head_dy=2.0, head_angle=3.0, hand_dx=-18.0, hand_dy=8.0, second_hand=0.8),
        K(1.0),
    ),
    "thumbs_up": C(
        NEUTRAL,
        K(0.2, arm=0.95, arm_angle=4.0, head_angle=3.0, body_angle=1.0),
        K(0.4, arm=0.98, arm_angle=10.0, head_angle=4.0, body_angle=2.0),
        K(0.62, arm=0.95, arm_angle=4.0, head_angle=3.0, body_angle=1.0),
        K(0.8, arm=0.9, arm_angle=8.0, head_angle=2.0),
        K(1.0),
    ),
    "v_sign": C(
        NEUTRAL,
        K(0.2, arm=0.95, arm_angle=8.0, head_angle=-4.0, body_angle=2.0),
        K(0.55, arm=1.0, arm_angle=10.0, head_angle=-5.0, body_angle=3.0),
        K(0.8, arm=0.92, arm_angle=6.0, head_angle=-3.0, body_angle=2.0),
        K(1.0),
    ),
    "head_pat": C(
        NEUTRAL,
        K(0.18, arm=0.95, arm_angle=18.0, head_dy=3.0, head_angle=6.0, body_dy=1.0, hand_dx=-16.0, hand_dy=-10.0),
        K(0.36, arm=0.95, arm_angle=26.0, head_dy=4.0, head_angle=7.0, body_dy=2.0, hand_dx=-18.0, hand_dy=-12.0),
        K(0.54, arm=0.95, arm_angle=20.0, head_dy=3.0, head_angle=6.0, hand_dx=-16.0, hand_dy=-10.0),
        K(0.7, arm=0.9, arm_angle=24.0, head_dy=2.0, head_angle=5.0, hand_dx=-14.0, hand_dy=-8.0),
        K(1.0),
    ),
    "clap": C(
        NEUTRAL,
        K(0.14, arm=0.9, arm_angle=24.0, hand_dx=-22.0, hand_dy=10.0, second_hand=0.8, body_dy=-1.0),
        K(0.26, arm=0.95, arm_angle=34.0, hand_dx=-32.0, hand_dy=8.0, second_hand=1.0, body_dy=1.0, head_dy=1.0),
        K(0.38, arm=0.9, arm_angle=24.0, hand_dx=-22.0, hand_dy=10.0, second_hand=0.8),
        K(0.5, arm=0.95, arm_angle=34.0, hand_dx=-32.0, hand_dy=8.0, second_hand=1.0, body_dy=1.0, head_dy=1.0),
        K(0.64, arm=0.9, arm_angle=24.0, hand_dx=-22.0, hand_dy=10.0, second_hand=0.8),
        K(0.78, arm=0.85, arm_angle=30.0, hand_dx=-28.0, hand_dy=8.0, second_hand=0.8),
        K(1.0),
    ),
    "point": C(
        NEUTRAL,
        K(0.2, arm=1.0, arm_angle=-12.0, head_dx=5.0, head_angle=-3.0, body_angle=2.0, hand_dx=35.0, hand_dy=-8.0),
        K(0.55, arm=1.0, arm_angle=-16.0, head_dx=7.0, head_angle=-4.0, body_angle=3.0, hand_dx=42.0, hand_dy=-10.0),
        K(0.8, arm=0.95, arm_angle=-10.0, head_dx=4.0, head_angle=-2.0, body_angle=2.0, hand_dx=32.0, hand_dy=-6.0),
        K(1.0),
    ),
        "sing": C(
        NEUTRAL,
        K(0.2, arm=0.5, arm_angle=10.0, head_dy=-4.0, head_angle=-4.0, body_angle=3.0, body_dx=2.0, hair_angle=-2.0),
        K(0.45, arm=0.55, arm_angle=14.0, head_dy=-5.0, head_angle=-5.0, body_angle=-3.0, body_dx=-2.0, hair_angle=2.0),
        K(0.7, arm=0.5, arm_angle=8.0, head_dy=-3.0, head_angle=-3.0, body_angle=3.0, body_dx=2.0),
        K(1.0),
    ),
    "dance": C(
        NEUTRAL,
        K(0.14, body_angle=7.0, body_dx=-4.0, head_angle=5.0, head_dx=-3.0, arm=0.55, arm_angle=16.0, leg_swing=5.0, whole_dy=1.0, hair_angle=4.0),
        K(0.3, body_angle=-7.0, body_dx=4.0, head_angle=-5.0, head_dx=3.0, arm=0.55, arm_angle=-14.0, leg_swing=-5.0, whole_dy=2.0, hair_angle=-4.0),
        K(0.46, body_angle=8.0, body_dx=-4.0, head_angle=6.0, head_dx=-3.0, arm=0.6, arm_angle=18.0, leg_swing=6.0, whole_dy=1.0, hair_angle=5.0),
        K(0.62, body_angle=-8.0, body_dx=4.0, head_angle=-6.0, head_dx=3.0, arm=0.6, arm_angle=-16.0, leg_swing=-6.0, whole_dy=2.0, hair_angle=-5.0),
        K(0.8, body_angle=4.0, body_dx=-2.0, head_angle=3.0, head_dx=-2.0, arm=0.5, arm_angle=8.0, leg_swing=3.0, hair_angle=2.0),
        K(1.0),
    ),
    "draw": C(
        NEUTRAL,
        K(0.18, arm=0.6, arm_angle=44.0, head_dy=5.0, head_angle=4.0, body_dy=2.0, body_angle=3.0, hand_dx=32.0, hand_dy=45.0, left_arm_angle=8.0),
        K(0.36, arm=0.62, arm_angle=40.0, head_dy=6.0, head_angle=5.0, body_dy=2.0, body_angle=3.0, hand_dx=36.0, hand_dy=48.0, left_arm_angle=10.0),
        K(0.54, arm=0.6, arm_angle=46.0, head_dy=5.0, head_angle=4.0, hand_dx=30.0, hand_dy=44.0, left_arm_angle=8.0),
        K(0.72, arm=0.62, arm_angle=42.0, head_dy=6.0, head_angle=5.0, hand_dx=34.0, hand_dy=47.0, left_arm_angle=10.0),
        K(1.0),
    ),
    "write": C(
        NEUTRAL,
        K(0.18, arm=0.58, arm_angle=46.0, head_dy=5.0, head_angle=4.0, body_dy=2.0, body_angle=3.0, hand_dx=30.0, hand_dy=46.0, left_arm_angle=8.0),
        K(0.38, arm=0.6, arm_angle=42.0, head_dy=6.0, head_angle=5.0, body_dy=2.0, body_angle=3.0, hand_dx=33.0, hand_dy=48.0, left_arm_angle=9.0),
        K(0.58, arm=0.58, arm_angle=47.0, head_dy=5.0, head_angle=4.0, hand_dx=29.0, hand_dy=45.0, left_arm_angle=8.0),
        K(0.76, arm=0.6, arm_angle=43.0, head_dy=5.0, head_angle=4.0, hand_dx=32.0, hand_dy=47.0, left_arm_angle=9.0),
        K(1.0),
    ),
    "type": C(
        NEUTRAL,
        K(0.16, arm=0.5, arm_angle=50.0, head_dy=5.0, head_angle=4.0, body_dy=2.0, body_angle=2.0, hand_dx=40.0, hand_dy=52.0, second_hand=0.6),
        K(0.3, arm=0.52, arm_angle=48.0, head_dy=5.0, head_angle=4.0, hand_dx=42.0, hand_dy=50.0, second_hand=0.6),
        K(0.44, arm=0.5, arm_angle=51.0, head_dy=6.0, head_angle=5.0, hand_dx=39.0, hand_dy=53.0, second_hand=0.6),
        K(0.58, arm=0.52, arm_angle=49.0, head_dy=5.0, head_angle=4.0, hand_dx=41.0, hand_dy=51.0, second_hand=0.6),
        K(0.76, arm=0.48, arm_angle=50.0, head_dy=4.0, head_angle=3.0, hand_dx=40.0, hand_dy=52.0, second_hand=0.5),
        K(1.0),
    ),
    "phone": C(
        NEUTRAL,
        K(0.2, arm=0.9, arm_angle=18.0, head_dy=2.0, head_angle=4.0, body_dy=1.0, hand_dx=-8.0, hand_dy=16.0),
        K(0.55, arm=0.92, arm_angle=20.0, head_dy=3.0, head_angle=5.0, body_dy=1.0, hand_dx=-10.0, hand_dy=18.0),
        K(0.8, arm=0.88, arm_angle=17.0, head_dy=2.0, head_angle=4.0, hand_dx=-7.0, hand_dy=15.0),
        K(1.0),
    ),
    "hum": C(
        NEUTRAL,
        K(0.2, body_angle=3.0, body_dx=1.0, head_dy=-2.0, head_angle=-2.0, arm=0.2, arm_angle=4.0, hair_angle=2.0),
        K(0.42, body_angle=-3.0, body_dx=-1.0, head_dy=-2.0, head_angle=2.0, arm=0.2, arm_angle=-2.0, hair_angle=-2.0),
        K(0.64, body_angle=3.0, body_dx=1.0, head_dy=-1.0, head_angle=-2.0, arm=0.2, arm_angle=4.0, hair_angle=2.0),
        K(0.82, body_angle=-2.0, head_angle=1.0, arm=0.15),
        K(1.0),
    ),
    "think": C(
        NEUTRAL,
        K(0.2, arm=0.9, arm_angle=24.0, head_dx=4.0, head_angle=5.0, body_angle=2.0, hand_dx=-10.0, hand_dy=2.0),
        K(0.5, arm=0.92, arm_angle=28.0, head_dx=5.0, head_angle=6.0, body_angle=2.0, hand_dx=-12.0, hand_dy=0.0),
        K(0.78, arm=0.88, arm_angle=24.0, head_dx=4.0, head_angle=5.0, hand_dx=-10.0, hand_dy=2.0),
        K(1.0),
    ),
    "sigh": C(
        NEUTRAL,
        K(0.28, head_dy=7.0, head_angle=4.0, body_dy=5.0, body_angle=3.0, hair_angle=2.0),
        K(0.55, head_dy=8.0, head_angle=5.0, body_dy=6.0, body_angle=4.0, hair_angle=3.0),
        K(0.78, head_dy=3.0, head_angle=2.0, body_dy=2.0, body_angle=1.0),
        K(1.0),
    ),
    # 兜底姿态：整身帧缺失或播完后回落到 rig 时，用这段轻微起伏接住呼吸节奏。
    "breathe": C(
        NEUTRAL,
        K(0.3, head_dy=-2.0, body_dy=-1.5, body_angle=-1.0, whole_dy=-1.0, hair_angle=1.0),
        K(0.55, head_dy=-3.0, body_dy=-2.0, body_angle=-1.5, whole_dy=-2.0),
        K(0.82, head_dy=1.0, body_dy=0.5, body_angle=1.0, whole_dy=1.0),
        K(1.0),
    ),
    "giggle": C(
        NEUTRAL,
        K(0.14, arm=0.65, arm_angle=20.0, hand_dx=-12.0, hand_dy=4.0, body_dy=-2.0, head_dy=-1.0, head_angle=-3.0),
        K(0.28, arm=0.6, arm_angle=16.0, hand_dx=-10.0, hand_dy=6.0, body_dy=2.0, head_dy=1.0, head_angle=3.0),
        K(0.42, arm=0.65, arm_angle=20.0, hand_dx=-12.0, hand_dy=4.0, body_dy=-2.0, head_dy=-1.0, head_angle=-3.0),
        K(0.56, arm=0.6, arm_angle=16.0, hand_dx=-10.0, hand_dy=6.0, body_dy=2.0, head_dy=1.0, head_angle=3.0),
        K(0.74, arm=0.5, arm_angle=12.0, body_dy=-1.0, head_angle=-1.0),
        K(1.0),
    ),
    "shy": C(
        NEUTRAL,
        K(0.18, arm=0.9, arm_angle=28.0, head_dy=4.0, head_angle=5.0, body_angle=-3.0, body_dy=1.0, hand_dx=-18.0, hand_dy=6.0, second_hand=0.5),
        K(0.48, arm=0.95, arm_angle=32.0, head_dy=5.0, head_angle=6.0, body_angle=-3.0, body_dy=2.0, hand_dx=-22.0, hand_dy=4.0, second_hand=0.6),
        K(0.76, arm=0.88, arm_angle=28.0, head_dy=4.0, head_angle=5.0, body_angle=-2.0, hand_dx=-18.0, hand_dy=6.0, second_hand=0.5),
        K(1.0),
    ),
    "pout": C(
        NEUTRAL,
        K(0.2, head_dx=-11.0, head_angle=-6.0, body_angle=-5.0, body_dx=-3.0, left_arm_angle=18.0),
        K(0.55, head_dx=-13.0, head_angle=-7.0, body_angle=-6.0, body_dx=-4.0, left_arm_angle=22.0),
        K(0.8, head_dx=-8.0, head_angle=-4.0, body_angle=-3.0, body_dx=-2.0, left_arm_angle=14.0),
        K(1.0),
    ),
    "surprise": C(
        NEUTRAL,
        K(0.12, whole_dy=8.0, head_dy=-6.0, head_angle=-5.0, body_dy=-4.0, arm=0.8, arm_angle=20.0, left_arm_angle=18.0),
        K(0.28, whole_dy=3.0, head_dy=2.0, head_angle=2.0, body_dy=1.0, arm=0.6, arm_angle=8.0, left_arm_angle=8.0),
        K(0.48, whole_dy=0.0, head_dy=0.0, head_angle=0.0, arm=0.4, arm_angle=4.0),
        K(0.72, arm=0.15, arm_angle=2.0),
        K(1.0),
    ),
    "sleepy_nod": C(
        NEUTRAL,
        K(0.22, head_dy=6.0, head_angle=6.0, body_dy=4.0, body_angle=2.0, arm=0.1),
        K(0.4, head_dy=9.0, head_angle=9.0, body_dy=6.0, body_angle=3.0, arm=0.05),
        K(0.52, head_dy=2.0, head_angle=2.0, body_dy=1.0),
        K(0.7, head_dy=7.0, head_angle=7.0, body_dy=4.0, body_angle=2.0),
        K(0.84, head_dy=2.0, head_angle=1.0),
        K(1.0),
    ),
    "wish": C(
        NEUTRAL,
        K(0.2, arm=0.9, arm_angle=30.0, head_dy=-3.0, head_angle=-4.0, body_dy=1.0, hand_dx=-18.0, hand_dy=4.0, second_hand=0.7),
        K(0.45, arm=0.95, arm_angle=34.0, head_dy=-4.0, head_angle=-5.0, body_dy=2.0, hand_dx=-22.0, hand_dy=2.0, second_hand=0.8),
        K(0.7, arm=0.9, arm_angle=30.0, head_dy=-3.0, head_angle=-4.0, body_dy=1.0, hand_dx=-18.0, hand_dy=4.0, second_hand=0.7),
        K(1.0),
    ),
    "walk": C(
        NEUTRAL,
        K(0.2, left_arm_angle=10.0, body_angle=2.0, head_dy=-1.0),
        K(0.4, left_arm_angle=-8.0, body_angle=-2.0, head_dy=1.0),
        K(0.6, left_arm_angle=10.0, body_angle=2.0, head_dy=-1.0),
        K(0.8, left_arm_angle=-8.0, body_angle=-2.0, head_dy=1.0),
        K(1.0),
    ),
}


def sample(action_id: str, progress: float) -> ActionPose:
    clip = CLIPS.get(action_id)
    if clip is None:
        return EMPTY_POSE
    return clip.sample(progress)
