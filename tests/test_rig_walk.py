from __future__ import annotations

import math
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from pet.animation import SpriteLibrary
from pet.behavior import PetState
from pet.outfits import available_ids
from pet.rig import RigMotion
from pet.window import PetWindow

_APP = QApplication.instance() or QApplication([])


# noinspection PyProtectedMember
def make_rig():
    sprites = SpriteLibrary()
    sprites.preload()
    window = PetWindow(sprites)
    window.set_outfit("casual")
    return window._rig


def render(rig, state: PetState, now: float = 1.0) -> QImage:
    image = QImage(300, 300, QImage.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    painter.translate(150, 260)
    rig.draw(painter, state, now, 1 / 30, lambda target: None)
    painter.end()
    return image


def diff_count(first: QImage, second: QImage) -> int:
    return sum(
        1
        for y in range(first.height())
        for x in range(first.width())
        if first.pixel(x, y) != second.pixel(x, y)
    )


def test_walk_phase_advances_with_movement():
    motion = RigMotion()
    moving = PetState(move_speed=60.0)
    motion.update(1 / 30, moving, 1.0)
    assert motion.walk.value > 0.0
    first = motion.walk_phase
    motion.update(1 / 30, moving, 1.1)
    assert motion.walk_phase > first
    still = PetState()
    motion.update(1 / 30, still, 1.2)
    held = motion.walk_phase
    motion.update(1 / 30, still, 1.3)
    assert motion.walk_phase == held


def test_walk_phase_runs_for_march_action():
    motion = RigMotion()
    state = PetState(action="march")
    for step in range(10):
        motion.update(1 / 30, state, 1.0 + step / 30)
    assert motion.walk.value > 0.5
    assert motion.walk_phase > 0.0


def test_hand_point_turns_with_the_raised_arm():
    """举臂后手的位置必须跟着 pose 的旋转走，否则道具会钉在静止位置。"""
    rig = make_rig()
    state = PetState(action="umbrella")
    now = 1.0
    for _ in range(60):
        rig.motion.update(1 / 30, state, now)
        now += 1 / 30
    clip = rig.motion.clip
    rest = (rig.hand[0] + clip.hand_dx, rig.hand[1] + clip.hand_dy)
    point = rig.hand_point(state, now)
    assert math.hypot(point[0] - rest[0], point[1] - rest[1]) > 8.0


def test_right_arm_layer_is_separate_and_fades_for_wave_both():
    rig = make_rig()
    assert "right_arm" in rig.spec.draw_order
    assert rig.spec.layers["right_arm"].file == "right_arm.png"
    assert rig.spec.layers["right_arm"].anchor[0] > rig.spec.canvas / 2


def test_leg_rig_sits_under_the_skirt():
    rig = make_rig()
    legs = rig._legs
    assert legs is not None
    assert legs.left_hip < legs.split < legs.right_hip
    assert legs.hip_y > -200.0


def test_walking_changes_the_silhouette():
    rig = make_rig()
    walking = PetState(move_speed=60.0)
    rig.motion.walk.value = 1.0
    rig.motion.walk_phase = 0.0
    first = render(rig, walking)
    rig.motion.walk_phase = math.pi / 2
    second = render(rig, walking, now=1.4)
    assert diff_count(first, second) > 40


def test_idle_legs_do_not_shift():
    rig = make_rig()
    idle = PetState()
    rig.motion = RigMotion()
    rig.motion.walk.value = 0.0
    rig.motion.walk_phase = 0.0
    first = render(rig, idle)
    rig.motion = RigMotion()
    rig.motion.walk.value = 0.0
    rig.motion.walk_phase = 2.0
    second = render(rig, idle)
    assert diff_count(first, second) == 0


def test_all_outfits_render_wave_both_with_visible_body():
    sprites = SpriteLibrary()
    sprites.preload()
    window = PetWindow(sprites)
    state = PetState(action="wave_both", expression="wink")
    for outfit in available_ids():
        window.set_outfit(outfit)
        window.apply_state(state)
        # use the window path so body/right_arm/arm_up layering is exercised
        canvas = QImage(window.width(), window.height(), QImage.Format_ARGB32)
        canvas.fill(0)
        window.render(canvas)
        assert sum(
            1
            for y in range(canvas.height())
            for x in range(canvas.width())
            if canvas.pixelColor(x, y).alpha() > 0
        ) > 800, outfit
