from __future__ import annotations

import os
import random
from datetime import datetime

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from pet import behavior
from pet.animation import SpriteLibrary
from pet.behavior import Behavior, BehaviorContext, PetState
from pet.rig import RigMotion
from pet.window import PetWindow
from tests.helpers import diff_count, render

_APP = QApplication.instance() or QApplication([])
DAY = datetime(2026, 1, 5, 10, 0).timestamp()


def ctx(now: float, **kwargs) -> BehaviorContext:
    base = dict(
        now=now,
        time_band="morning",
        activity="coding",
        idle_seconds=0.0,
        quiet=False,
        mood=70,
        gap=0.0,
        pet_x=100.0,
        screen_left=0.0,
        screen_right=1000.0,
    )
    base.update(kwargs)
    return BehaviorContext(**base)


def test_action_sets_prop_and_returns_to_idle():
    b = Behavior(random.Random(40))
    assert b.start_action("drink", DAY)
    state = b.tick(ctx(DAY + 0.1))
    assert state.mode == behavior.ACTION
    assert state.action == "drink"
    assert state.prop == "drink"
    state = b.tick(ctx(DAY + 4.0))
    assert state.action == ""
    assert state.prop == ""
    assert b.mode == behavior.IDLE


def test_quiet_action_does_not_queue_a_line():
    b = Behavior(random.Random(41))
    assert b.start_action("read", DAY, quiet=True)
    assert b.drain() == []
    b.start_action("eat", DAY + 5.0, force=True)
    assert [action.event for action in b.drain()] == ["action_eat"]


def test_action_is_ignored_while_dragging():
    b = Behavior(random.Random(42))
    b.on_drag_start(DAY)
    b.drain()
    assert not b.start_action("wave", DAY + 0.1)
    assert b.mode == behavior.DRAG


def test_umbrella_raises_arm_and_held_props_follow():
    motion = RigMotion()
    state = PetState(mode="action", action="umbrella", prop="umbrella")
    for _ in range(40):
        motion.update(0.05, state, 0.1)
    assert motion.arm.value > 0.5
    for kind in ("drink", "eat", "read"):
        motion = RigMotion()
        state = PetState(mode="action", action=kind, prop=kind)
        for _ in range(40):
            motion.update(0.05, state, 0.1)
        assert motion.arm.value > 0.4, kind


def test_look_action_turns_the_upper_body():
    motion = RigMotion()
    state = PetState(mode="action", action="look")
    for index in range(20):
        motion.update(0.05, state, index * 0.05)
    assert abs(motion.body_angle.value) > 0.2


def test_action_switch_blends_instead_of_jumping():
    motion = RigMotion()
    state = PetState(mode="action", action="look")
    for index in range(20):
        motion.update(0.05, state, index * 0.05)
    before = motion.clip.head_dx
    switched = PetState(mode="action", action="wave")
    motion.update(1 / 60, switched, 1.0)
    assert motion.blend_duration > 0.0
    assert abs(motion.clip.head_dx - before) < 4.0


def test_focus_ambient_drives_the_rig_loop():
    motion = RigMotion()
    state = PetState(mode="idle", ambient="focus")
    for index in range(20):
        motion.update(0.1, state, index * 0.1)
    assert motion.ambient_name == "focus"
    assert motion.clip.arm > 0.1


def test_props_and_action_overlays_are_visible():
    sprites = SpriteLibrary()
    sprites.preload()
    window = PetWindow(sprites)
    window.set_outfit("maid")
    window._rig = None
    window.apply_state(PetState())
    base = render(window)
    states = [
        PetState(mode="action", action="yawn"),
        PetState(mode="action", action="wave"),
        PetState(mode="action", action="drink", prop="drink"),
        PetState(mode="action", action="eat", prop="eat"),
        PetState(mode="action", action="read", prop="read"),
        PetState(mode="action", action="umbrella", prop="umbrella"),
    ]
    for state in states:
        window.apply_state(state)
        assert diff_count(base, render(window)) > 30, state.action


def test_action_effect_fades_at_the_edges(monkeypatch):
    _freeze(monkeypatch)
    sprites = SpriteLibrary()
    sprites.preload()
    window = PetWindow(sprites)
    window.set_outfit("maid")
    window._rig = None
    window.apply_state(PetState())
    base = render(window)
    window.apply_state(PetState(mode="action", action="yawn", action_progress=0.5))
    middle = render(window)
    window.apply_state(PetState(mode="action", action="yawn", action_progress=0.0))
    edge = render(window)
    assert diff_count(base, middle) > diff_count(base, edge)


# 后补的 7 个手持道具：动作 id 与 prop 同名，都挂在手上，不许浮在胸前。
HELD_PROPS = [
    "comb",
    "brush_teeth",
    "draw",
    "write",
    "type",
    "phone",
    "wish",
]

# 眼睛所在的窗口矩形（由 sprite 坐标系 y 170..215、x 190..330 换算）。
EYE_BOX = (97.6, 108.0, 153.6, 126.0)


class _FrozenTime:
    @staticmethod
    def monotonic() -> float:
        return 1000.0


def _freeze(monkeypatch) -> None:
    import pet.painting as painting_module

    monkeypatch.setattr(painting_module, "time", _FrozenTime)


# noinspection PyProtectedMember
def _posed_window(window: PetWindow, action: str, prop: str) -> None:
    """把动作推进到中段（1.5 s），rig 的运动从零开始，保证可重复。"""
    from pet.rig import RigMotion

    window._rig.motion = RigMotion()
    state = PetState(mode="action", action=action, prop=prop)
    for step in range(30):
        window._rig.motion.update(0.05, state, 1000.0 + step * 0.05)
    window.apply_state(state)


def _prop_pixels(window: PetWindow, action: str) -> list[tuple[int, int]]:
    """同一个动作姿态下「有道具」和「没道具」的像素差，即道具本身。"""
    _posed_window(window, action, action)
    with_prop = render(window)
    window.apply_state(PetState(mode="action", action=action, prop=""))
    bare = render(window)
    return _mask_pixels(with_prop, bare)


def _to_window(point: tuple[float, float]) -> tuple[float, float]:
    from pet.animation import DISPLAY_SCALE, FEET_X, FEET_Y, SPRITE_FEET_X, SPRITE_FEET_Y

    return (
        FEET_X + (point[0] - SPRITE_FEET_X) * DISPLAY_SCALE,
        FEET_Y + (point[1] - SPRITE_FEET_Y) * DISPLAY_SCALE,
    )


def _mask_pixels(first: QImage, second: QImage) -> list[tuple[int, int]]:
    return [
        (x, y)
        for y in range(first.height())
        for x in range(first.width())
        if first.pixel(x, y) != second.pixel(x, y)
    ]


def test_new_actions_are_registered_as_props():
    b = Behavior(random.Random(43))
    for action in HELD_PROPS:
        assert action in b.action_props, action
        assert b.start_action(action, DAY, force=True), action
        state = b.tick(ctx(DAY + 0.1))
        assert state.action == action
        assert state.prop == action, action


def test_new_props_are_drawn_on_the_hand(monkeypatch):
    _freeze(monkeypatch)
    sprites = SpriteLibrary()
    sprites.preload()
    window = PetWindow(sprites)
    window.set_outfit("maid")
    for action in HELD_PROPS:
        _posed_window(window, action, action)
        hand = _to_window(window._hand_anchor())
        second = window._second_hand_anchor()
        if second is None:
            grip = hand
        else:
            second_window = _to_window(second)
            grip = (
                (hand[0] + second_window[0]) / 2,
                (hand[1] + second_window[1]) / 2,
            )
        pixels = _prop_pixels(window, action)
        assert len(pixels) > 60, action
        xs = [x for x, _ in pixels]
        ys = [y for _, y in pixels]
        center = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        distance = ((center[0] - grip[0]) ** 2 + (center[1] - grip[1]) ** 2) ** 0.5
        assert distance < 40, (action, center, grip)


def test_new_props_stay_clear_of_the_eyes(monkeypatch):
    _freeze(monkeypatch)
    sprites = SpriteLibrary()
    sprites.preload()
    window = PetWindow(sprites)
    window.set_outfit("maid")
    left, top, right, bottom = EYE_BOX
    for action in HELD_PROPS:
        for x, y in _prop_pixels(window, action):
            inside = left <= x <= right and top <= y <= bottom
            assert not inside, (action, x, y)


def _transparent_pixels(image: QImage) -> int:
    return sum(
        1
        for y in range(image.height())
        for x in range(image.width())
        if image.pixelColor(x, y).alpha() < 8
    )


def test_patch_fills_the_armpit_when_the_arm_goes_up(monkeypatch):
    """抬手时腋下是"从来没画过"的空洞（分层素材硬切边），补片必须把它垫上。"""
    _freeze(monkeypatch)
    sprites = SpriteLibrary()
    sprites.preload()
    window = PetWindow(sprites)
    window.set_outfit("maid")
    rig = window._rig
    assert rig is not None
    patch = rig._patch
    assert patch is not None, "maid 套装缺少 patch.png，抬手会露洞"

    _posed_window(window, "stretch", None)
    patched = _transparent_pixels(render(window))
    rig._patch = None
    bare = _transparent_pixels(render(window))
    rig._patch = patch
    assert patched < bare, (patched, bare)
