from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from pet.behavior import PetState
from pet.frameanim import FRAME_CANVAS, FRAME_GROUND, FRAME_RECT, FRAME_SCALE, FrameAnimation

_APP = QApplication.instance() or QApplication([])


def test_frames_load_and_are_named():
    anim = FrameAnimation()
    assert anim.available
    assert anim.frame_name("idle") == "idle_1"
    assert anim.frame_name("walk") == "walk_1"
    assert anim.frame_count("idle") == 2
    assert anim.frame_count("walk") == 4


def test_mode_selection_falls_back_for_actions_and_expressions():
    anim = FrameAnimation()
    assert anim.mode_for("maid", PetState()) is None
    assert anim.mode_for("casual", PetState()) == "idle"
    assert anim.mode_for("casual", PetState(action="walk")) == "walk"
    assert anim.mode_for("casual", PetState(action="march")) == "walk"
    assert anim.mode_for("casual", PetState(action="walk", expression="happy")) == "walk"
    assert anim.mode_for("casual", PetState(move_speed=60.0)) == "walk"
    assert anim.mode_for("casual", PetState(action="wave")) is None
    assert anim.mode_for("casual", PetState(frame="happy")) is None
    assert anim.mode_for("casual", PetState(expression="blush")) is None
    assert anim.mode_for("casual", PetState(zzz=True)) is None
    assert anim.mode_for("casual", PetState(mode="drag")) is None
    assert anim.mode_for("casual", PetState(mode="fall")) is None
    assert anim.mode_for("casual", PetState(mode="sleep")) is None


def test_idle_and_walk_timing():
    anim = FrameAnimation()
    anim.advance(0.0, "idle")
    assert anim.frame_name("idle") == "idle_1"
    anim.advance(1.6, "idle")
    assert anim.frame_name("idle") == "idle_2"
    anim.advance(0.45, "idle")
    assert anim.frame_name("idle") == "idle_1"

    anim.reset()
    anim.advance(0.0, "walk")
    assert anim.frame_name("walk") == "walk_1"
    anim.advance(0.15, "walk")
    assert anim.frame_name("walk") == "walk_2"
    anim.advance(0.15, "walk")
    assert anim.frame_name("walk") == "walk_3"
    anim.advance(0.15, "walk")
    assert anim.frame_name("walk") == "walk_4"
    anim.advance(0.15, "walk")
    assert anim.frame_name("walk") == "walk_1"


def test_frame_rect_puts_feet_on_origin():
    width, height = FRAME_CANVAS
    assert abs(FRAME_RECT.left() + width / 2 * FRAME_SCALE) < 1e-6
    assert abs(FRAME_RECT.top() + FRAME_GROUND * FRAME_SCALE) < 1e-6
    assert abs(FRAME_RECT.width() - width * FRAME_SCALE) < 1e-6
    assert abs(FRAME_RECT.height() - height * FRAME_SCALE) < 1e-6


def test_draw_produces_opaque_pixels():
    anim = FrameAnimation()
    anim.advance(0.0, "idle")
    image = QImage(300, 300, QImage.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    painter.translate(150, 260)
    anim.draw(painter, "idle")
    painter.end()
    assert any(
        image.pixelColor(x, y).alpha() > 0
        for y in range(image.height())
        for x in range(image.width())
    )


def test_window_uses_frames_only_for_casual():
    from pet.animation import SpriteLibrary
    from pet.window import PetWindow

    window = PetWindow(SpriteLibrary())
    state = PetState()
    window.apply_state(state)
    window.set_outfit("casual")
    assert window._frame_anim.mode_for("casual", state) == "idle"
    window.set_outfit("maid")
    assert window._frame_anim.mode_for("maid", state) is None

def test_witch_wave_both_has_full_body_action_frames():
    from pet.actionframes import ActionFrames

    frames = ActionFrames()
    assert frames.available("witch", "wave_both")
    assert len(frames.frames("witch", "wave_both")) == 4
    assert frames.pixmap("witch", "wave_both", 0.0) is not None
