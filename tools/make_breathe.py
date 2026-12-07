"""用一个整身静止帧生成「呼吸循环」的整身帧。

为什么不让生图模型逐帧画：呼吸的位移只有几个像素，模型每帧都会重新
画一遍角色，头部与身体比例会来回漂 2%~4%，一循环就能看到整只在「缩放」。
这里改成对同一张准帧做亚像素级形变：脚底与画面完全不动，越往上抬得越多，
胸口再轻微扩张，天然没有跳帧，也不需要再修手。

帧数按「一圈几秒 × fps」算：默认 24 帧 @8fps = 3 秒一次呼吸（20 次/分），
比原来的 8 帧 @8fps（1 秒一次，像喘气）自然得多。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from key_action_frames import BODY_HEIGHT, CANVAS, FEET, contact_sheet

LIFT = 5.0
CHEST = 0.012
FRAMES = 24


def smoothstep(edge0: float, edge1: float, value: np.ndarray) -> np.ndarray:
    x = np.clip((value - edge0) / (edge1 - edge0), 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def warp(image: Image.Image, amp: float) -> Image.Image:
    src = np.asarray(image).astype(np.float32) / 255.0
    height, width = src.shape[:2]
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)

    # 脚底不动，越往上抬得越多；胸以上整块跟着肩膀走。
    above = (FEET[1] - yy) / BODY_HEIGHT
    weight = smoothstep(0.18, 0.62, above)
    src_y = yy + LIFT * amp * weight

    # 胸口轻微扩张，到头部和腰部归零。
    band = np.exp(-((above - 0.55) ** 2) / (2 * 0.09**2))
    src_x = FEET[0] + (xx - FEET[0]) / (1.0 + CHEST * amp * band)

    x0 = np.floor(src_x).astype(np.int32)
    y0 = np.floor(src_y).astype(np.int32)
    fx = (src_x - x0)[:, :, None]
    fy = (src_y - y0)[:, :, None]
    x0 = np.clip(x0, 0, width - 2)
    y0 = np.clip(y0, 0, height - 2)
    x1, y1 = x0 + 1, y0 + 1

    out = (
        src[y0, x0] * (1 - fx) * (1 - fy)
        + src[y0, x1] * fx * (1 - fy)
        + src[y1, x0] * (1 - fx) * fy
        + src[y1, x1] * fx * fy
    )
    return Image.fromarray((out * 255.0).round().clip(0, 255).astype(np.uint8), "RGBA")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path, help="512×512 准帧，脚底在 (256, 499)")
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--fps", type=int, default=8)
    parser.add_argument("--frames", type=int, default=FRAMES, help="一圈的帧数，默认 24")
    parser.add_argument("--lift", type=float, default=LIFT)
    args = parser.parse_args()
    frames_total = max(4, args.frames)

    base = Image.open(args.base).convert("RGBA")
    if base.size != (CANVAS, CANVAS):
        raise SystemExit(f"准帧必须是 {CANVAS}×{CANVAS}，现在是 {base.size}")

    frames: list[Image.Image] = []
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for index in range(frames_total):
        amp = float(np.sin(2 * np.pi * index / frames_total))
        frame = warp(base, amp * args.lift / LIFT)
        frame.save(args.out_dir / f"frame_{index + 1:02d}.png")
        frames.append(frame)
        print(f"frame_{index + 1:02d}.png  amp={amp:+.2f}")

    contact_sheet(frames, [f"{i:02d}" for i in range(1, frames_total + 1)]).save(
        args.out_dir / "contact_sheet.png"
    )
    seq = []
    bg = Image.new("RGBA", (CANVAS, CANVAS), (255, 255, 255, 255))
    for _ in range(3):
        for frame in frames:
            seq.append(Image.alpha_composite(bg, frame).convert("RGB"))
    seq[0].save(
        args.out_dir / "preview.gif",
        save_all=True,
        append_images=seq[1:],
        duration=round(1000 / args.fps),
        loop=0,
        optimize=True,
    )

    meta = {
        "action": args.out_dir.name,
        "outfit": args.out_dir.parent.parent.name,
        "fps": args.fps,
        "loop": True,
        "frames": frames_total,
        "canvas": [CANVAS, CANVAS],
        "feet": list(FEET),
        "reference": ["../../idle.png", "../../happy.png"],
        "model": "seedream-5.5 + warp",
        "prompt_version": "1.0",
        "note": "呼吸幅度只有几像素，逐帧生图会让头部与身体比例来回漂，故用准帧做形变生成中间帧。",
    }
    (args.out_dir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
