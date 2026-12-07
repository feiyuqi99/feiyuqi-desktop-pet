"""把生图模型出的纯绿底整身帧，处理成运行时能直接读的 512×512 RGBA 精灵帧。

用法：
    python tools/key_action_frames.py <raw_dir> <out_dir> [--action wave] [--outfit maid]

规则与 docs/action-frame-prompts.md 第 8 节一致：
- 抠掉绿底并去绿边（预乘 alpha 后再缩放）
- 统一缩放到角色身高 460px，脚底落在 (256, 499)
- 同一动作沿用第 1 帧算出的缩放比例，避免逐帧归一身高导致整只宠物忽大忽小
- 输出 frame_01.png 起，另写 meta.json 和 contact_sheet.png
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

CANVAS = 512
BODY_HEIGHT = 460
FEET = (256, 499)
CORNER = 24
SOFT_LO = 10.0
SOFT_HI = 46.0
GREEN_LO = 12.0
GREEN_HI = 45.0


def background_color(rgb: np.ndarray) -> np.ndarray:
    patches = [
        rgb[:CORNER, :CORNER],
        rgb[:CORNER, -CORNER:],
        rgb[-CORNER:, :CORNER],
        rgb[-CORNER:, -CORNER:],
    ]
    return np.median(np.concatenate([p.reshape(-1, 3) for p in patches]), axis=0)


def key_green(src: Path) -> Image.Image:
    """绿底转 alpha，并压制边缘绿色溢出。

    两套判据取较小值：与四角背景色的距离、以及「绿色主导程度」。
    生图模型给的绿底深浅不一（有时是 #34CB1F，有时偏灰绿），
    只看距离会把背景的明暗渐变当成前景，只看绿色主导又会吃掉白边，
    所以两边都算一遍再取 min。
    """
    rgb = np.asarray(Image.open(src).convert("RGB")).astype(np.float32)
    bg = background_color(rgb)
    dist = np.linalg.norm(rgb - bg, axis=2)
    alpha_dist = np.clip((dist - SOFT_LO) / (SOFT_HI - SOFT_LO), 0.0, 1.0)

    excess = rgb[:, :, 1] - np.maximum(rgb[:, :, 0], rgb[:, :, 2])
    alpha_green = np.clip((GREEN_HI - excess) / (GREEN_HI - GREEN_LO), 0.0, 1.0)
    alpha = np.minimum(alpha_dist, alpha_green)
    # 抠完之后背景还会剩一点点淡噪点，把低 alpha 直接压掉，再中值滤一遍去孤点。
    alpha = np.where(alpha < 0.2, 0.0, alpha)

    # 去绿边：绿色分量不许明显超过红蓝均值，否则半透明边缘会泛绿。
    green_cap = (rgb[:, :, 0] + rgb[:, :, 2]) * 0.5 + 10.0
    spill = rgb[:, :, 1] > green_cap
    rgb[:, :, 1] = np.where(spill, green_cap, rgb[:, :, 1])

    alpha_img = Image.fromarray((alpha * 255.0).astype(np.uint8), "L").filter(
        ImageFilter.MedianFilter(3)
    )
    alpha = np.asarray(alpha_img).astype(np.float32) / 255.0
    out = np.dstack([rgb, alpha * 255.0]).clip(0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def body_metrics(image: Image.Image, measure: str = "head") -> tuple[int, int, float]:
    """返回 (头顶行, 脚底行, 身体高度)。

    measure="head"：按「整行不透明像素够宽才算头」跳过举过头顶的手臂，
    适合 stretch / heart_hands 这类手会高过头的动作。
    measure="bbox"：直接取最上面一行，适合挥手、鼓掌这种动作范围不出头的动作，
    能把发顶算准，避免整体高出目标身高几像素。
    """
    alpha = np.asarray(image.getchannel("A"))
    solid = alpha > 60
    rows = np.where(solid.any(axis=1))[0]
    if rows.size == 0:
        raise ValueError("画面里没有抠出角色")
    feet = int(rows[-1])
    if measure == "bbox":
        head = int(rows[0])
    else:
        wide = solid.sum(axis=1) > image.width * 0.15
        head_rows = np.where(wide)[0]
        head = int(head_rows[0]) if head_rows.size else int(rows[0])
    return head, feet, feet - head + 1


def trim(image: Image.Image) -> Image.Image:
    box = image.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    return image.crop(box) if box else image


def foot_center(image: Image.Image, band: int = 12) -> float:
    alpha = np.asarray(image.getchannel("A"))
    rows = alpha[-band:, :]
    cols = np.where((rows > 40).any(axis=0))[0]
    if cols.size == 0:
        return image.width / 2.0
    return (cols.min() + cols.max()) / 2.0


def rescale(image: Image.Image, scale: float) -> Image.Image:
    """预乘 alpha 再缩放，边缘不会出白边。"""
    arr = np.asarray(image).astype(np.float32) / 255.0
    alpha = arr[:, :, 3:4]
    premul = np.dstack([arr[:, :, :3] * alpha, alpha])
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    small = Image.fromarray((premul * 255.0).round().astype(np.uint8), "RGBA").resize(
        size, Image.LANCZOS
    )
    out = np.asarray(small).astype(np.float32) / 255.0
    a = np.clip(out[:, :, 3:4], 1e-4, 1.0)
    rgb = np.clip(out[:, :, :3] / a, 0.0, 1.0)
    merged = np.concatenate([rgb, out[:, :, 3:4]], axis=2) * 255.0
    return Image.fromarray(merged.round().clip(0, 255).astype(np.uint8), "RGBA")


def place(image: Image.Image) -> Image.Image:
    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    feet_y = image.height
    x = round(FEET[0] - foot_center(image))
    y = FEET[1] - feet_y + 1
    canvas.alpha_composite(image, (x, y))
    return canvas


def sort_key(path: Path) -> tuple[int, str]:
    match = re.search(r"(\d+)", path.stem)
    return (int(match.group(1)) if match else 10**9, path.name)


def contact_sheet(frames: list[Image.Image], labels: list[str]) -> Image.Image:
    gap, pad, top = 8, 16, 26
    w = len(frames) * CANVAS + (len(frames) - 1) * gap + pad * 2
    h = CANVAS + top + pad
    sheet = Image.new("RGB", (w, h), (44, 46, 52))
    draw = ImageDraw.Draw(sheet)
    for i, (frame, label) in enumerate(zip(frames, labels)):
        x = pad + i * (CANVAS + gap)
        checker = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
        cdraw = ImageDraw.Draw(checker)
        for cy in range(0, CANVAS, 32):
            for cx in range(0, CANVAS, 32):
                if (cx // 32 + cy // 32) % 2 == 0:
                    cdraw.rectangle([cx, cy, cx + 31, cy + 31], fill=(255, 255, 255, 26))
        sheet.paste(Image.alpha_composite(checker, frame).convert("RGB"), (x, top))
        draw.text((x + 4, 6), label, fill=(220, 220, 220))
    return sheet


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("raw_dir", type=Path)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--action", default="")
    parser.add_argument("--outfit", default="")
    parser.add_argument("--fps", type=int, default=8)
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--scale", type=float, default=0.0, help="直接指定缩放")
    parser.add_argument(
        "--anchor",
        action="store_true",
        help="整段沿用第 1 帧的缩放，保留动作本身的体高变化（呼吸、踮脚）",
    )
    parser.add_argument(
        "--measure",
        choices=("head", "bbox"),
        default="head",
        help="head=跳过举过头顶的手臂；bbox=直接量到发顶（动作不出头时更准）",
    )
    args = parser.parse_args()

    raws = sorted(
        (p for p in args.raw_dir.glob("*.png") if not p.name.startswith("contact")),
        key=sort_key,
    )
    if not raws:
        print("没有找到 *.png")
        return 2

    keyed = [trim(key_green(p)) for p in raws]
    metrics = [body_metrics(image, args.measure) for image in keyed]
    scales = [BODY_HEIGHT / body_h for _, _, body_h in metrics]
    median = float(np.median(scales))
    frames: list[Image.Image] = []
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for index, (image, metric, scale) in enumerate(zip(keyed, metrics, scales), start=1):
        if args.scale:
            scale = args.scale
        elif args.anchor:
            scale = scales[0]
        elif abs(scale - median) > median * 0.12:
            print(f"  ! 第 {index} 帧量到 {scale:.3f}，偏离中位 {median:.3f} 太多，回退中位值")
            scale = median
        frame = place(rescale(image, scale))
        path = args.out_dir / f"frame_{index:02d}.png"
        frame.save(path)
        frames.append(frame)
        bbox = frame.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
        print(
            f"{path.name}  bbox={bbox}  头{metric[0]}-脚{metric[1]} 体高{metric[2]}  "
            f"scale={scale:.4f}  src={image.size}"
        )

    labels = [f"{i:02d}" for i in range(1, len(frames) + 1)]
    contact_sheet(frames, labels).save(args.out_dir / "contact_sheet.png")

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
        "action": args.action or args.out_dir.name,
        "outfit": args.outfit or args.out_dir.parent.parent.name,
        "fps": args.fps,
        "loop": bool(args.loop),
        "frames": len(frames),
        "canvas": [CANVAS, CANVAS],
        "feet": list(FEET),
        "reference": ["../../idle.png", "../../happy.png"],
        "model": "seedream-5.5",
        "prompt_version": "1.0",
    }
    (args.out_dir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
