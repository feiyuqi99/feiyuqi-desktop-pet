from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# noinspection PyPackageRequirements
from PIL import Image
from PySide6.QtWidgets import QApplication

from pet.actionframes import ActionFrames

_APP = QApplication.instance() or QApplication([])


def _write_frame(path, red: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (4, 4), (red, 0, 0, 255)).save(path)


def test_frames_are_sorted_by_number_not_name(tmp_path):
    folder = tmp_path / "maid" / "actions" / "wave"
    for number in (1, 2, 10, 11):
        _write_frame(folder / f"{number}.png", number)
    frames = ActionFrames(tmp_path).frames("maid", "wave")
    assert [frame.toImage().pixelColor(0, 0).red() for frame in frames] == [1, 2, 10, 11]


def test_zero_padded_frames_work_and_pixmap_clamps(tmp_path):
    folder = tmp_path / "maid" / "actions" / "clap"
    for number in (1, 2, 3):
        _write_frame(folder / f"frame_{number:02d}.png", number)
    action_frames = ActionFrames(tmp_path)
    assert action_frames.available("maid", "clap")
    frames = action_frames.frames("maid", "clap")
    assert len(frames) == 3
    first = action_frames.pixmap("maid", "clap", 0.0)
    last = action_frames.pixmap("maid", "clap", 1.0)
    assert first is not None and last is not None
    assert first.toImage().pixelColor(0, 0).red() == 1
    assert last.toImage().pixelColor(0, 0).red() == 3
