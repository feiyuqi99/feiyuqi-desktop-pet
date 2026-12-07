"""给非女仆装扮生成整身动作帧（挥手 / 鼓掌 / 深呼吸）。

素材来源：
- 挥手 2–7、鼓掌张开 / 合掌 / 胸前合掌：以该装扮的 idle.png 为底图、女仆装对应帧为
  姿态参考，用生图模型补画，绿底原图放在 .build/outfit_raw/<outfit>/ 下。
- 挥手 / 鼓掌的第 1、8 帧直接用 idle：动作起止都在待机姿态，循环接缝天然对齐。
- 深呼吸：对 idle 做与女仆装相同的亚像素形变，24 帧一圈。

所有帧统一按 460px 体高归一化（512 画布），再缩到 384 画布存储：桌面显示主体
只有 169px，384 已经是 2 倍超采样，体积省一半以上。

用法：
    python tools/build_outfit_actions.py jk
    python tools/build_outfit_actions.py all
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

import key_action_frames as kaf  # noqa: E402
import make_breathe  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / ".build" / "outfit_raw"
OUT_SIZE = 384
SCALE = OUT_SIZE / kaf.CANVAS
FEET = (round(kaf.FEET[0] * SCALE), round(kaf.FEET[1] * SCALE))
BREATHE_FRAMES = 24
FPS = 8

WAVE_POSES = ["wave_2", "wave_3", "wave_4", "wave_5", "wave_6", "wave_7"]
CLAP_POSES = ["clap_open", "clap_closed", "clap_low"]


def load_green(path: Path) -> Image.Image:
    image = kaf.trim(kaf.key_green(path))
    _, _, body_h = kaf.body_metrics(image, "bbox")
    placed = kaf.place(kaf.rescale(image, kaf.BODY_HEIGHT / body_h))
    return placed.resize((OUT_SIZE, OUT_SIZE), Image.LANCZOS)


def idle_frame(outfit: str) -> Image.Image:
    idle = Image.open(ROOT / "assets" / "sprites" / outfit / "idle.png").convert("RGBA")
    _, _, body_h = kaf.body_metrics(kaf.trim(idle), "bbox")
    # idle 已经站在 512 画布的同一基准上，等比缩到 384 即可，不重排位置。
    return idle.resize((OUT_SIZE, OUT_SIZE), Image.LANCZOS)


def breathe_frames(outfit: str, base: Image.Image) -> list[Image.Image]:
    big = Image.open(ROOT / "assets" / "sprites" / outfit / "idle.png").convert("RGBA")
    frames = []
    for index in range(BREATHE_FRAMES):
        amp = float(np.sin(2 * np.pi * index / BREATHE_FRAMES))
        warped = make_breathe.warp(big, amp)
        frames.append(warped.resize((OUT_SIZE, OUT_SIZE), Image.LANCZOS))
    return frames


def save_frames(frames: list[Image.Image], folder: Path, action: str, loop: bool) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for stale in folder.glob("frame_*.png"):
        stale.unlink()
    for index, frame in enumerate(frames, start=1):
        frame.save(folder / f"frame_{index:02d}.png")
    meta = {
        "action": action,
        "outfit": folder.parent.parent.name,
        "fps": FPS,
        "loop": loop,
        "frames": len(frames),
        "canvas": [OUT_SIZE, OUT_SIZE],
        "feet": list(FEET),
        "model": "seedream-5.5 + idle 形变" if loop else "seedream-5.5 姿态迁移",
        "prompt_version": "1.0",
        "note": "非女仆装扮的动作帧：姿态参考女仆装关键帧，服装与发型保持本装扮待机图；384 画布省体积。",
    }
    (folder / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"  {folder.relative_to(ROOT)} <- {len(frames)} 帧")


def build(outfit: str) -> None:
    raw_dir = RAW / outfit
    missing = [p for p in WAVE_POSES + CLAP_POSES if not (raw_dir / f"{p}.png").is_file()]
    if missing:
        raise SystemExit(f"{outfit} 缺少原图：{', '.join(missing)}")

    idle = idle_frame(outfit)
    wave_raw = [load_green(raw_dir / f"{pose}.png") for pose in WAVE_POSES]
    clap_raw = [load_green(raw_dir / f"{pose}.png") for pose in CLAP_POSES]

    wave = [idle, *wave_raw, idle]
    clap = [idle, clap_raw[0], clap_raw[1], clap_raw[0], clap_raw[1], clap_raw[0], clap_raw[2], idle]
    breathe = breathe_frames(outfit, idle)

    base = ROOT / "assets" / "sprites" / outfit / "actions"
    save_frames(wave, base / "wave", "wave", loop=False)
    save_frames(clap, base / "clap", "clap", loop=False)
    save_frames(breathe, base / "breathe", "breathe", loop=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("outfits", nargs="+")
    args = parser.parse_args()
    targets = args.outfits
    if targets == ["all"]:
        targets = [p.name for p in sorted(RAW.iterdir()) if p.is_dir()]
    for outfit in targets:
        print(outfit)
        build(outfit)
