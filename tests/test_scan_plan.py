from __future__ import annotations

from pet.app import PetApp


def test_drag_and_flight_use_slow_full_scans():
    assert PetApp._scan_plan("drag", False, 0) == (2.0, None)
    assert PetApp._scan_plan("idle", True, 0) == (2.0, None)


def test_standing_on_input_bar_scans_only_that_host():
    assert PetApp._scan_plan("idle", False, 4242) == (3.0, 4242)


def test_no_scan_when_nothing_needs_tracking():
    assert PetApp._scan_plan("idle", False, 0) == (0.0, None)
