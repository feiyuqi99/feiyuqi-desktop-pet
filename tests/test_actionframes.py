from __future__ import annotations

import json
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


def _write_meta(folder, **meta) -> None:
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")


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


def _eight_frames(tmp_path, name: str, **meta):
    folder = tmp_path / "maid" / "actions" / name
    for number in range(1, 9):
        _write_frame(folder / f"frame_{number:02d}.png", number)
    if meta:
        _write_meta(folder, **meta)
    return folder


def test_looping_action_plays_at_its_own_fps(tmp_path):
    """呼吸 8fps、3.6 秒，应按 8fps 循环，而不是 3.6 秒才走完一轮。"""
    _eight_frames(tmp_path, "breathe", fps=8, loop=True)
    action_frames = ActionFrames(tmp_path)
    # 0.25 × 3.6s × 8fps = 7.2 -> 第 8 帧
    assert action_frames.sample("maid", "breathe", 0.25, 3.6).index == 7
    # 0.5 × 3.6s × 8fps = 14.4，%8 = 6.4 -> 第 7 帧（说明已经循环过一轮）
    assert action_frames.sample("maid", "breathe", 0.5, 3.6).index == 6
    assert action_frames.loops("maid", "breathe")


def test_one_shot_action_plays_native_cycles_then_holds_neutral(tmp_path):
    """挥手 8fps、素材 1 秒、动作 2 秒：正好两轮，末端停在收手帧。"""
    _eight_frames(tmp_path, "wave", fps=8, loop=False)
    action_frames = ActionFrames(tmp_path)
    # 0.2 秒 = 1.6 帧 -> 第 2 帧
    assert action_frames.sample("maid", "wave", 0.1, 2.0).index == 1
    # 1.0 秒 = 第二轮开头
    assert action_frames.sample("maid", "wave", 0.5, 2.0).index == 0
    # 1.8 秒 = 14.4 帧 -> 第 15 帧
    assert action_frames.sample("maid", "wave", 0.9, 2.0).index == 6
    last = action_frames.sample("maid", "wave", 1.0, 2.0)
    assert last.index == 7
    assert last.next_frame is None
    assert last.mix == 0.0


def test_frame_tail_blends_the_next_frame(tmp_path):
    _eight_frames(tmp_path, "wave", fps=8, loop=False)
    action_frames = ActionFrames(tmp_path)
    # progress=0.18125 -> 0.3625 秒 = 2.9 帧，落在第 3 帧最后 10%
    sample = action_frames.sample("maid", "wave", 0.18125, 2.0)
    assert sample.index == 2
    assert sample.next_frame is not None
    assert sample.next_frame.toImage().pixelColor(0, 0).red() == 4
    assert 0.2 < sample.mix < 0.35
    # 帧的前半段是干净的单帧
    assert action_frames.sample("maid", "wave", 0.02, 2.0).mix == 0.0


def test_looping_action_blends_back_to_the_first_frame(tmp_path):
    _eight_frames(tmp_path, "breathe", fps=8, loop=True)
    action_frames = ActionFrames(tmp_path)
    sample = action_frames.sample("maid", "breathe", 0.99, 1.0)
    assert sample.index == 7
    assert sample.next_frame is not None
    assert sample.next_frame.toImage().pixelColor(0, 0).red() == 1
    assert sample.mix > 0.0


def test_missing_meta_falls_back_to_default_fps(tmp_path):
    folder = tmp_path / "maid" / "actions" / "clap"
    for number in (1, 2, 3):
        _write_frame(folder / f"frame_{number:02d}.png", number)
    action_frames = ActionFrames(tmp_path)
    assert action_frames.fps("maid", "clap") == 8.0
    assert action_frames.loops("maid", "clap") is False
