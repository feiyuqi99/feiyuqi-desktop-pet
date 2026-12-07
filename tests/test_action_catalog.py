from __future__ import annotations

import os
import random
from datetime import datetime

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from collections import Counter

from pet import behavior
from pet.actions import (
    ALERT_ACTIONS,
    ALL_ACTIONS,
    GROUPS,
    LEGACY_ACTIONS,
    MENU_ACTIONS,
    NEW_ACTIONS,
    SUPPORTED_MOTIONS,
    WALK_ACTION,
    menu_groups,
    raise_arm_actions,
)
from pet.actionclip import CLIPS
from pet.behavior import Behavior, BehaviorContext
from pet.lines import LINES

DAY = datetime(2026, 1, 5, 10, 0).timestamp()


def ctx(now: float) -> BehaviorContext:
    return BehaviorContext(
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


def test_new_action_count_is_pinned():
    # 30 是首批动作的基线，31 是后加的「深呼吸」（整身逐帧试点的一部分）。
    assert len(NEW_ACTIONS) == 31
    ids = [spec.id for spec in NEW_ACTIONS]
    assert len(set(ids)) == 31
    labels = [spec.label for spec in ALL_ACTIONS.values()]
    assert len(set(labels)) == len(labels)


def test_every_action_is_well_formed():
    group_keys = {key for key, _ in GROUPS}
    for spec in ALL_ACTIONS.values():
        assert spec.group in group_keys, spec
        assert spec.duration > 0.5, spec
        assert spec.label.strip(), spec
        assert spec.motion in SUPPORTED_MOTIONS, spec
        assert spec.priority >= 0
        assert spec.blend_in >= 0.0 and spec.blend_out >= 0.0


def test_alert_actions_reference_real_actions():
    for alert, action in ALERT_ACTIONS.items():
        assert action is None or action in ALL_ACTIONS, alert


def test_menu_groups_only_list_animated_actions():
    # 菜单只留三个有整身逐帧动画的动作，其余 spec 只服务待机/专注，不进菜单。
    listed = [spec.id for _, specs in menu_groups() for spec in specs]
    assert len(listed) == len(set(listed))
    assert set(listed) == set(MENU_ACTIONS)
    assert set(MENU_ACTIONS) <= set(ALL_ACTIONS)
    for _, specs in menu_groups():
        assert specs, "空分组不应该出现在菜单里"


def test_every_action_has_six_lines():
    counts = Counter(line.event for line in LINES)
    for spec in ALL_ACTIONS.values():
        assert counts[f"action_{spec.id}"] >= 6, spec.id


def test_raise_arm_registry_matches_expected_actions():
    raised = raise_arm_actions()
    assert {"wave", "stretch", "umbrella", "v_sign", "point"} <= raised
    assert "read" not in raised


def test_every_menu_action_has_a_clip_and_visible_effect():
    assert set(ALL_ACTIONS) == set(CLIPS)
    for spec in ALL_ACTIONS.values():
        assert spec.effect, spec.id
        assert CLIPS[spec.id].frames, spec.id


def test_behavior_runs_every_new_action():
    for spec in NEW_ACTIONS:
        b = Behavior(random.Random(7))
        assert b.start_action(spec.id, DAY), spec.id
        state = b.tick(ctx(DAY + 0.1))
        assert state.mode == behavior.ACTION
        assert state.action == spec.id
        assert state.expression == spec.expression
        state = b.tick(ctx(DAY + spec.duration + 0.5))
        assert state.action == ""


def test_legacy_actions_still_work():
    for spec in LEGACY_ACTIONS:
        b = Behavior(random.Random(8))
        assert b.start_action(spec.id, DAY)
        assert b.tick(ctx(DAY + 0.1)).action == spec.id


def test_walk_action_drives_locomotion():
    b = Behavior(random.Random(9))
    assert b.start_action("walk", DAY)
    state = b.tick(ctx(DAY + 0.1))
    assert state.action == "walk"
    assert abs(state.move_speed) > 20.0
    state = b.tick(ctx(DAY + WALK_ACTION.duration + 0.5))
    assert state.action == ""
    assert state.move_speed == 0.0
