from __future__ import annotations

from pet.support import pick_surface, pick_surface_below, pick_standing_surface, scale_rect
import pet.support as support


def test_pick_nearest_surface_below():
    windows = [(0, 200, 900, 500), (0, 600, 900, 900)]
    assert pick_surface(windows, 100, 50, 1200) == 200
    assert pick_surface(windows, 100, 300, 1200) == 600
    assert pick_surface(windows, 100, 700, 1200) is None


def test_pick_ignores_surface_below_floor():
    windows = [(0, 900, 900, 1200)]
    assert pick_surface(windows, 100, 100, 800) is None


def test_pick_requires_horizontal_overlap():
    windows = [(500, 200, 900, 500)]
    assert pick_surface(windows, 100, 50, 1200) is None
    assert pick_surface(windows, 600, 50, 1200) == 200


def test_pick_takes_highest_surface():
    windows = [(0, 300, 900, 700), (0, 600, 900, 900)]
    assert pick_surface(windows, 100, 50, 1200) == 300


def stack(*rects):
    return [(index + 1, rect) for index, rect in enumerate(rects)]


def test_input_top_is_landing_surface():
    windows = stack((0, 100, 900, 800), (0, 900, 900, 1000))
    inputs = [(100, 600, 400, 640, 1)]
    assert pick_surface_below(windows, inputs, 200, 300, 1200) == 600
    assert pick_surface_below(windows, inputs, 500, 300, 1200) == 900
    assert pick_surface_below(windows, inputs, 200, 650, 1200) == 900


def test_occluded_input_is_ignored():
    windows = stack((0, 100, 900, 900), (0, 200, 900, 1000))
    inputs = [(100, 600, 400, 640, 2)]
    assert pick_surface_below(windows, inputs, 200, 300, 1200) is None


def test_standing_on_input():
    windows = stack((0, 100, 900, 800))
    inputs = [(100, 600, 400, 640, 1)]
    assert pick_standing_surface(windows, inputs, 200, 600) == 600
    assert pick_standing_surface(windows, inputs, 200, 500) is None
    assert pick_standing_surface(windows, inputs, 500, 600) is None
    assert pick_standing_surface(windows, inputs, 200, 606) is None


def test_standing_picks_nearest_surface():
    windows = stack((0, 596, 900, 900))
    inputs = [(100, 600, 400, 640, 1)]
    assert pick_standing_surface(windows, inputs, 200, 600) == 600


def test_input_under_other_window_is_not_standable():
    windows = stack((0, 300, 400, 900), (0, 100, 900, 1000))
    inputs = [(100, 600, 300, 640, 2)]
    assert pick_standing_surface(windows, inputs, 200, 600) is None


def test_standing_prefers_nearest_input():
    windows = stack((0, 100, 900, 1000))
    inputs = [(100, 600, 400, 640, 1), (100, 602, 400, 642, 1)]
    assert pick_standing_surface(windows, inputs, 200, 603) == 602


def test_scale_rect_converts_native_pixels_to_qt_logical_pixels():
    assert scale_rect((150, 150, 450, 375), 1.5) == (100, 100, 300, 250)
    assert scale_rect((10, 20, 30, 40), 1.0) == (10, 20, 30, 40)


def test_window_stack_applies_scale(monkeypatch):
    monkeypatch.setattr(support, "iter_windows", lambda exclude: [(1, (10, 10, 20, 20))])
    monkeypatch.setattr(support, "is_cloaked", lambda hwnd: False)
    monkeypatch.setattr(support, "_visual_rect", lambda hwnd: (150, 150, 450, 375))
    assert support._window_stack(frozenset(), 1.5) == [(1, (100, 100, 300, 250))]


