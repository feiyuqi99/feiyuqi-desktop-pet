from __future__ import annotations

import math

# noinspection PyPackageRequirements
import pytest

from pet.actionclip import CLIPS, ActionPose, C, Clip, K, sample
from pet.actions import ALL_ACTIONS


def test_every_action_has_a_clip():
    assert set(ALL_ACTIONS) <= set(CLIPS)


def test_clips_are_normalized_and_have_enough_keyframes():
    for name, clip in CLIPS.items():
        assert clip.frames[0][0] == 0.0, name
        assert clip.frames[-1][0] == 1.0, name
        times = [t for t, _ in clip.frames]
        assert times == sorted(times), name
        assert len(clip.frames) >= 3, name
        assert all(0.0 <= t <= 1.0 for t in times), name


def test_clips_start_and_end_neutral():
    for name in ALL_ACTIONS:
        for t in (0.0, 1.0):
            pose = sample(name, t)
            assert abs(pose.arm) <= 0.05, name
            assert abs(pose.arm_angle) <= 1.5, name
            assert abs(pose.left_arm_angle) <= 1.5, name
            assert abs(pose.head_angle) <= 1.5, name
            assert abs(pose.body_angle) <= 1.5, name
            assert abs(pose.hand_dx) <= 2.0, name
            assert abs(pose.hand_dy) <= 2.0, name
            assert abs(pose.whole_dy) <= 1.0, name
            assert abs(pose.second_hand) <= 0.05, name


def test_clips_are_finite_and_bounded():
    limits = {
        "head_dx": 24.0,
        "head_dy": 24.0,
        "head_angle": 20.0,
        "body_dx": 24.0,
        "body_dy": 24.0,
        "body_angle": 16.0,
        "hair_dx": 24.0,
        "hair_angle": 20.0,
        "arm_angle": 60.0,
        "left_arm_angle": 35.0,
        "hand_dx": 90.0,
        "hand_dy": 90.0,
        "leg_swing": 12.0,
        "whole_dy": 12.0,
    }
    for name in ALL_ACTIONS:
        for step in range(21):
            pose = sample(name, step / 20)
            for field_name, limit in limits.items():
                value = getattr(pose, field_name)
                assert math.isfinite(value), (name, field_name)
                assert abs(value) <= limit + 1e-6, (name, field_name, value)
            assert math.isfinite(pose.arm)
            assert -1e-6 <= pose.arm <= 1.0 + 1e-6, (name, pose.arm)
            assert -1e-6 <= pose.second_hand <= 1.0 + 1e-6, name


def test_sample_clamps_outside_unit_interval():
    assert sample("wave", -1.0) == sample("wave", 0.0)
    assert sample("wave", 2.0) == sample("wave", 1.0)


def test_interpolation_is_smooth_between_keyframes():
    clip = Clip(((0.0, ActionPose(head_dx=0.0)), (1.0, ActionPose(head_dx=10.0))))
    assert abs(clip.sample(0.0).head_dx) < 1e-6
    assert abs(clip.sample(0.5).head_dx - 5.0) < 1e-6
    assert abs(clip.sample(1.0).head_dx - 10.0) < 1e-6


def test_per_segment_easing_changes_the_shape():
    linear = C(K(0.0, "linear", head_dx=0.0), K(1.0, "linear", head_dx=10.0))
    ease_out = C(K(0.0, "out", head_dx=0.0), K(1.0, "out", head_dx=10.0))
    assert abs(linear.sample(0.25).head_dx - 2.5) < 1e-6
    assert ease_out.sample(0.25).head_dx > linear.sample(0.25).head_dx
    assert abs(linear.sample(0.5).head_dx - 5.0) < 1e-6
    assert abs(ease_out.sample(1.0).head_dx - 10.0) < 1e-6


def test_unknown_easing_is_rejected():
    with pytest.raises(ValueError):
        K(0.0, "wobble", head_dx=1.0)


def test_lerp_preserves_all_fields():
    first = ActionPose(
        head_dx=1.0,
        head_dy=2.0,
        head_angle=3.0,
        body_dx=4.0,
        body_dy=5.0,
        body_angle=6.0,
        hair_dx=7.0,
        hair_angle=8.0,
        arm=0.2,
        arm_angle=9.0,
        left_arm_angle=10.0,
        hand_dx=11.0,
        hand_dy=12.0,
        leg_swing=13.0,
        whole_dy=14.0,
        second_hand=0.2,
    )
    second = ActionPose(
        head_dx=11.0,
        head_dy=12.0,
        head_angle=13.0,
        body_dx=14.0,
        body_dy=15.0,
        body_angle=16.0,
        hair_dx=17.0,
        hair_angle=18.0,
        arm=0.8,
        arm_angle=19.0,
        left_arm_angle=20.0,
        hand_dx=21.0,
        hand_dy=22.0,
        leg_swing=23.0,
        whole_dy=24.0,
        second_hand=0.8,
    )
    middle = first.lerp(second, 0.5)
    for field_name in first.__dataclass_fields__:
        expected = (getattr(first, field_name) + getattr(second, field_name)) / 2
        assert abs(getattr(middle, field_name) - expected) < 1e-6, field_name