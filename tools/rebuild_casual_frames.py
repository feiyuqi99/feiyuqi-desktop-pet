"""Re-export 便服 idle/walk frames from the original sheets, at one uniform scale.

Frames used to be 128 px canvases with the character only ~103 px tall, drawn
into a 213 px rect (1.7x upscale, soft) — and each frame was stretched to its own
bounding box, so the walking figures came out ~10% smaller than the idle ones.

The four source figures were not drawn at one proportion: the idle art has the
biggest head (art 385x600), ``walk_left`` the longest legs (377x683) and
``walk_right`` sits in between (363x620). Scaling all of them by one factor leaves
the two ``walk_left`` frames 11% taller than the ``walk_right`` ones, which reads as
a different character. So each frame is normalised to the same on-canvas height
per state: every walk frame is exactly ``FRAME_H['walk']`` tall, so the walk cycle
never changes size; idle keeps its own height. Walk is a touch taller than idle
because the stride needs the room and standing vs walking is not side by side.
"""
from __future__ import annotations

import json
from pathlib import Path

# noinspection PyPackageRequirements
import numpy as np
# noinspection PyPackageRequirements
from PIL import Image

SRC = Path("assets/sprites/casual/anim/source")
DST = Path("_out/anim288")
CANVAS_W = 256
CANVAS_H = 298
GROUND = 282
REF_H = 600.0  # idle_1 art height in the source sheet, in px
SCALE = 224.0 / REF_H  # canvas px per source px, before per-frame normalisation
# 同一状态内所有帧必须绝对一样大，否则循环会“忽大忽小”。
# walk 的四个源图高度差到 683 vs 620，所以按帧归一到画布内的固定高度。
FRAME_H = {"idle": 224.0, "walk": 240.0}
IDLE_MS = (1600, 450)
WALK_MS = 150


# noinspection PyShadowingNames
def key_green(im: Image.Image) -> Image.Image:
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    d = g - np.maximum(r, b)
    alpha = np.clip(255.0 - d * 4.0, 0, 255)
    bg = np.array([40, 235, 5], np.float32)
    al = (alpha / 255.0)[..., None]
    fg = np.clip((a - bg * (1 - al)) / np.maximum(al, 1e-3), 0, 255)
    return Image.fromarray(np.dstack([fg, alpha]).astype(np.uint8), "RGBA")


# noinspection PyShadowingNames
def resize_rgba(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    """预乘 alpha 后再缩放，避免透明像素的 RGB 被插值到边缘形成彩边。

    walk_left.png 的背景 alpha=0，但 RGB 是紫色噪点；直接 LANCZOS 会把
    这些颜色混进发梢，画面上就是一圈品红光点。
    """
    a = np.asarray(im.convert("RGBA")).astype(np.float32)
    alpha = a[..., 3:4] / 255.0
    premultiplied = np.concatenate([a[..., :3] * alpha, a[..., 3:4]], axis=2)
    resized = np.asarray(
        Image.fromarray(premultiplied.astype(np.uint8), "RGBA").resize(
            size, Image.LANCZOS
        )
    ).astype(np.float32)
    out_alpha = resized[..., 3:4] / 255.0
    rgb = np.where(
        out_alpha > 0.0,
        resized[..., :3] / np.maximum(out_alpha, 1e-6),
        0.0,
    )
    return Image.fromarray(
        np.dstack([np.clip(rgb, 0, 255), resized[..., 3:4]]).astype(np.uint8),
        "RGBA",
    )


# noinspection PyShadowingNames
def bands(im: Image.Image) -> list[tuple[int, int]]:
    cols = (np.asarray(im)[..., 3] > 8).any(axis=0)
    out, start = [], None
    for i, v in enumerate(cols):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start > 20:
                out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(cols)))
    return out


# noinspection PyShadowingNames
def tight(im: Image.Image, thr: int = 40) -> tuple[int, int, int, int]:
    a = np.asarray(im)[..., 3] > thr
    ys = np.where(a.any(axis=1))[0]
    xs = np.where(a.any(axis=0))[0]
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


# noinspection PyShadowingNames
def split(path: Path, green: bool) -> list[Image.Image]:
    im = Image.open(path).convert("RGBA")
    if green:
        im = key_green(im)
    return [im.crop((x0, 0, x1, im.height)).crop(tight(im.crop((x0, 0, x1, im.height))))
            for x0, x1 in bands(im)]


# noinspection PyShadowingNames
def place(art: Image.Image, factor: float = 1.0) -> tuple[Image.Image, dict]:
    """Feet on GROUND, body centred, at SCALE * factor for the whole frame."""
    w = max(1, round(art.width * SCALE * factor))
    h = max(1, round(art.height * SCALE * factor))
    x = round(CANVAS_W / 2 - w / 2)
    y = GROUND - h
    canvas = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
    canvas.alpha_composite(resize_rgba(art, (w, h)), (x, y))
    return canvas, {"x": x, "y": y, "w": w, "h": h}


DST.mkdir(parents=True, exist_ok=True)
jobs = [
    ("idle", 1, "idle_sheet.png", True, 0),
    ("idle", 2, "idle_sheet.png", True, 1),
    ("walk", 1, "walk_left.png", False, 0),
    ("walk", 2, "walk_left.png", False, 1),
    ("walk", 3, "walk_right.png", True, 0),
    ("walk", 4, "walk_right.png", True, 1),
]
cache: dict[tuple[str, bool], list[Image.Image]] = {}
frames: dict[str, list[Image.Image]] = {"idle": [], "walk": []}
meta: dict[str, dict] = {"idle": {}, "walk": {}}
# noinspection PyShadowingNames
for prefix, index, name, green, bi in jobs:
    key = (name, green)
    if key not in cache:
        cache[key] = split(SRC / name, green)
    art = cache[key][bi]
    factor = FRAME_H[prefix] / (art.height * SCALE)
    canvas, box = place(art, factor)
    canvas.save(DST / f"{prefix}_{index}.png")
    frames[prefix].append(canvas)
    meta[prefix][index] = {"frame": index, "file": f"{prefix}_{index}.png",
                           "src_h": art.height, **box}
    print(prefix, index, "art", art.size, "->", box)

for prefix, ms in (("idle", IDLE_MS), ("walk", [WALK_MS] * 4)):
    seq = frames[prefix]
    strip = Image.new("RGBA", (CANVAS_W * len(seq), CANVAS_H), (0, 0, 0, 0))
    for i, im in enumerate(seq):
        strip.alpha_composite(im, (i * CANVAS_W, 0))
    strip.save(DST / f"{prefix}_strip.png")
    flat = [Image.alpha_composite(Image.new("RGBA", im.size, (247, 243, 234, 255)), im).convert("RGBA") for im in seq]
    flat[0].save(DST / f"{prefix}.gif", save_all=True, append_images=flat[1:], duration=list(ms), loop=0, disposal=2)
    payload = {"canvas": [CANVAS_W, CANVAS_H], "ground": GROUND, "scale": SCALE,
               "frame_h": FRAME_H[prefix],
               "frames": [meta[prefix][i] for i in sorted(meta[prefix])]}
    (DST / f"{prefix}_meta.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
print("done ->", DST)
