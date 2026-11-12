from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

BASE = Path(__file__).resolve().parent.parent
SPRITE_ROOT = BASE / "assets" / "sprites"
RIG_ROOT = BASE / "assets" / "rig"

CANVAS = 512
Y, X = np.mgrid[0:CANVAS, 0:CANVAS]
LAYER_ORDER = ["legs", "body", "right_arm", "left_arm", "side_hair", "head", "arm_up"]


@dataclass(frozen=True)
class OutfitConfig:
    outfit: str
    hair_top: int
    leg_top: int
    legs: str
    head_poly: tuple[tuple[int, int], ...]
    body_poly: tuple[tuple[int, int], ...]
    arm_down_poly: tuple[tuple[int, int], ...]
    arm_up_poly: tuple[tuple[int, int], ...]
    face_poly: tuple[tuple[int, int], ...]
    arm_rule: str
    fill_color: tuple[int, int, int, int] | None
    arm_sleeve_poly: tuple[tuple[int, int], ...] = ()
    legs_poly: tuple[tuple[int, int], ...] = ()
    arm_geometry_poly: tuple[tuple[int, int], ...] = ()
    # 下垂手臂的干净轮廓；默认复用 arm_down_poly，个别长袖装扮可单独收紧。
    down_arm_poly: tuple[tuple[int, int], ...] = ()
    anchors: dict[str, tuple[int, int]] = field(
        default_factory=lambda: {
            "legs": (256, 415),
            "body": (256, 430),
            "right_arm": (327, 275),
            "left_arm": (185, 275),
            "side_hair": (256, 300),
            "head": (256, 250),
            "arm_up": (185, 275),
        }
    )
    depths: dict[str, float] = field(
        default_factory=lambda: {
            "legs": 0.55,
            "body": 0.8,
            "right_arm": 0.9,
            "left_arm": 0.9,
            "side_hair": 1.15,
            "head": 1.0,
            "arm_up": 1.1,
        }
    )

    @property
    def sprites(self) -> Path:
        return SPRITE_ROOT / self.outfit

    @property
    def out(self) -> Path:
        return RIG_ROOT / self.outfit


CASUAL = OutfitConfig(
    outfit="casual",
    hair_top=240,
    leg_top=410,
    legs="dark",
    head_poly=(
        (126, 30), (398, 30), (400, 220), (370, 255), (315, 265),
        (280, 250), (260, 265), (240, 250), (205, 265), (140, 250), (120, 220),
    ),
    body_poly=(
        (150, 245), (360, 245), (392, 300), (388, 360), (366, 415),
        (342, 432), (178, 432), (150, 412), (126, 360), (124, 300),
    ),
    arm_down_poly=(
        (150, 265), (228, 265), (240, 320), (226, 390),
        (190, 405), (156, 375), (140, 315),
    ),
    arm_up_poly=((120, 150), (252, 150), (252, 330), (120, 330)),
    face_poly=((218, 165), (310, 165), (310, 252), (218, 252)),
    arm_rule="cream",
    fill_color=(250, 233, 203, 255),
)

MAID = OutfitConfig(
    outfit="maid",
    hair_top=240,
    leg_top=436,
    legs="silhouette",
    head_poly=(
        (126, 30), (412, 30), (414, 225), (380, 258), (320, 268),
        (280, 252), (260, 268), (240, 252), (205, 268), (140, 252), (120, 220),
    ),
    body_poly=(
        (150, 245), (360, 245), (392, 300), (388, 360), (366, 415),
        (342, 432), (178, 432), (150, 412), (126, 360), (124, 300),
    ),
    arm_down_poly=(
        (155, 265), (200, 265), (210, 300), (206, 345),
        (198, 378), (178, 388), (158, 372), (148, 330), (146, 290),
    ),
    arm_up_poly=(
        (118, 208), (202, 208), (206, 248), (202, 282), (194, 318),
        (176, 330), (148, 322), (126, 300), (118, 265),
    ),
    arm_sleeve_poly=(
        (160, 285), (205, 280), (215, 310), (212, 345),
        (192, 352), (170, 340), (160, 315),
    ),
    legs_poly=((205, 436), (305, 436), (305, 500), (205, 500)),
    face_poly=((218, 165), (310, 165), (310, 252), (218, 252)),
    arm_rule="skin",
    fill_color=None,
    anchors={
        "legs": (256, 420),
        "body": (256, 430),
        "right_arm": (327, 290),
        "left_arm": (185, 290),
        "side_hair": (256, 300),
        "head": (256, 250),
        "arm_up": (200, 300),
    },
)

CONFIGS = {config.outfit: config for config in (CASUAL, MAID)}

JK = OutfitConfig(
    outfit="jk",
    hair_top=240,
    leg_top=434,
    legs="silhouette",
    head_poly=(
        (126, 30), (398, 30), (400, 220), (370, 255), (315, 265),
        (280, 250), (260, 265), (240, 250), (205, 265), (140, 250), (120, 220),
    ),
    body_poly=(
        (150, 245), (360, 245), (392, 300), (388, 360), (366, 415),
        (342, 432), (178, 432), (150, 412), (126, 360), (124, 300),
    ),
    arm_down_poly=(
        (150, 265), (228, 265), (240, 320), (226, 390),
        (190, 405), (156, 375), (140, 315),
    ),
    arm_up_poly=((120, 150), (252, 150), (252, 330), (120, 330)),
    face_poly=((218, 165), (310, 165), (310, 252), (218, 252)),
    arm_rule="auto",
    fill_color=None,
    legs_poly=((200, 434), (314, 434), (314, 505), (200, 505)),
    arm_geometry_poly=(
        (112, 145), (198, 145), (210, 230), (222, 262), (230, 296),
        (226, 308), (150, 308), (142, 258), (104, 202),
    ),
)

CONFIGS[JK.outfit] = JK

# 新装扮共用：同姿势，头/身体/垂手/脸部多边形与 JK 一致
_NEW_COMMON = dict(
    hair_top=240,
    head_poly=JK.head_poly,
    body_poly=JK.body_poly,
    arm_down_poly=JK.arm_down_poly,
    arm_up_poly=JK.arm_up_poly,
    face_poly=JK.face_poly,
    fill_color=None,
)
ARM_GEOMETRY = (
    (100, 142), (175, 142), (188, 212), (212, 248), (228, 285),
    (236, 332), (162, 332), (138, 255), (92, 205),
)
LONG_SLEEVE_POLY = (
    (116, 160), (170, 158), (188, 196), (198, 232), (196, 268),
    (184, 298), (146, 302), (126, 266), (112, 220),
)
WITCH_DOWN_ARM_POLY = (
    (148, 282), (222, 282), (238, 330), (228, 392),
    (192, 408), (158, 378), (144, 330),
)


def _legs(top: int, left: int = 195, right: int = 325) -> tuple[tuple[int, int], ...]:
    return ((left, top), (right, top), (right, 505), (left, 505))


def _new(
    outfit: str,
    leg_top: int,
    arm_rule: str = "auto",
    arm_sleeve_poly: tuple[tuple[int, int], ...] = (),
    legs_left: int = 195,
    legs_right: int = 325,
    arm_geometry_poly: tuple[tuple[int, int], ...] = ARM_GEOMETRY,
    arm_up_poly: tuple[tuple[int, int], ...] | None = None,
    down_arm_poly: tuple[tuple[int, int], ...] = (),
    fill_color: tuple[int, int, int, int] | None = None,
) -> OutfitConfig:
    common = dict(_NEW_COMMON)
    if arm_up_poly is not None:
        common["arm_up_poly"] = arm_up_poly
    if fill_color is not None:
        common["fill_color"] = fill_color
    return OutfitConfig(
        outfit=outfit,
        legs="silhouette",
        leg_top=leg_top,
        legs_poly=_legs(leg_top, legs_left, legs_right),
        arm_rule=arm_rule,
        arm_sleeve_poly=arm_sleeve_poly,
        arm_geometry_poly=arm_geometry_poly,
        down_arm_poly=down_arm_poly,
        **common,
    )


EXTRA = [
    _new("pajama", 385),
    _new(
        "sport", 395,
        arm_rule="full",
        arm_geometry_poly=(
            (100, 142), (175, 142), (190, 215), (218, 255), (230, 295),
            (234, 332), (162, 332), (138, 255), (92, 205),
        ),
    ),
    _new("sweater", 443),
    _new("yukata", 475),
    _new("qipao", 470, arm_rule="full"),
    _new("santa", 442),
    _new("raincoat", 458),
    _new("trench", 445),
    _new(
        "witch",
        445,
        arm_rule="skin",
        arm_sleeve_poly=LONG_SLEEVE_POLY,
        arm_up_poly=LONG_SLEEVE_POLY,
        down_arm_poly=WITCH_DOWN_ARM_POLY,
        fill_color=(30, 28, 32, 255),
    ),
]
for _config in EXTRA:
    CONFIGS[_config.outfit] = _config


def polygon_mask(size: tuple[int, int], points: tuple[tuple[int, int], ...]) -> np.ndarray:
    image = Image.new("L", size, 0)
    ImageDraw.Draw(image).polygon(points, fill=255)
    return np.asarray(image) > 0


def color_masks(rgba: np.ndarray) -> dict[str, np.ndarray]:
    data = rgba.astype(np.int16)
    r, g, b, a = data[..., 0], data[..., 1], data[..., 2], data[..., 3]
    hair = (a > 8) & (r > 150) & (r - b > 55) & (r - g > 20) & (g > 50) & (b < 180)
    dark = (a > 8) & (r < 120) & (g < 110) & (b < 100)
    cream = (a > 8) & (r > 220) & (g > 195) & (b > 160) & (r - b < 90)
    skin = (a > 8) & (r > 190) & (g > 140) & (b > 100) & (r - b < 120) & (r - g < 70)
    return {"hair": hair, "dark": dark, "cream": cream, "skin": skin}


def fill_region(
    rgba: np.ndarray,
    mask: np.ndarray,
    color: tuple[int, int, int, int],
) -> np.ndarray:
    out = rgba.copy()
    out[mask] = color
    return out


def inpaint_neighbors(
    rgba: np.ndarray,
    target: np.ndarray,
    source: np.ndarray,
    max_iterations: int = 256,
) -> np.ndarray:
    out = rgba.copy()
    known = source & (rgba[..., 3] > 0)
    pending = target & ~known
    for _ in range(max_iterations):
        if not pending.any():
            break
        total = np.zeros(out.shape, dtype=np.float32)
        count = np.zeros(out.shape[:2], dtype=np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            near_known = np.roll(known, (dy, dx), axis=(0, 1))
            near_rgba = np.roll(out, (dy, dx), axis=(0, 1)).astype(np.float32)
            total += near_rgba * near_known[..., None]
            count += near_known
        grow = pending & (count > 0)
        if not grow.any():
            break
        out[grow] = (total[grow] / count[grow, None]).astype(np.uint8)
        known |= grow
        pending &= ~grow
    return out


def best_shift(ref: np.ndarray, target: np.ndarray, max_shift: int = 3) -> tuple[int, int]:
    best = (0, 0)
    best_score = -1
    for dy in range(-max_shift, max_shift + 1):
        for dx in range(-max_shift, max_shift + 1):
            shifted = np.roll(target, (dy, dx), axis=(0, 1))
            score = int((ref & shifted).sum())
            if score > best_score:
                best_score = score
                best = (dy, dx)
    return best


def composite(layers: dict[str, np.ndarray], order: list[str]) -> np.ndarray:
    first = next(iter(layers.values()))
    out = np.zeros_like(first)
    for role in order:
        src = layers[role]
        alpha = src[..., 3:4].astype(np.float32) / 255.0
        out[..., :3] = (
            src[..., :3] * alpha + out[..., :3] * (1 - alpha)
        ).astype(np.uint8)
        out[..., 3:4] = np.maximum(out[..., 3:4], src[..., 3:4])
    return out


def diff_metrics(actual: np.ndarray, expected: np.ndarray) -> tuple[float, float]:
    a = actual.astype(np.int16)
    b = expected.astype(np.int16)
    mask = (a[..., 3] > 8) | (b[..., 3] > 8)
    if not mask.any():
        return 0.0, 0.0
    rgb = np.abs(a[..., :3] - b[..., :3]).mean(axis=2)
    mean = float(rgb[mask].mean())
    coverage = abs(
        float((a[..., 3] > 8).mean()) - float((b[..., 3] > 8).mean())
    )
    return mean, coverage


def load(config: OutfitConfig, frame: str) -> np.ndarray:
    return np.asarray(Image.open(config.sprites / f"{frame}.png").convert("RGBA"))


def shift_rgba(rgba: np.ndarray, dy: int, dx: int) -> np.ndarray:
    return np.roll(rgba, (dy, dx), axis=(0, 1))


def cut(rgba: np.ndarray, mask: np.ndarray) -> np.ndarray:
    out = rgba.copy()
    out[~mask] = 0
    return out


def dilate(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    image = Image.fromarray((mask * 255).astype(np.uint8))
    image = image.filter(ImageFilter.MaxFilter(radius * 2 + 1))
    return np.asarray(image) > 0


def fill_holes(mask: np.ndarray) -> np.ndarray:
    background = (~mask).astype(np.uint8) * 255
    image = Image.fromarray(background).copy()
    start = (0, 0) if not mask[0, 0] else (int(mask.shape[1]) - 1, 0)
    ImageDraw.floodfill(image, start, 128)
    exterior = np.asarray(image) == 128
    return mask | (~mask & ~exterior)


def components(mask: np.ndarray) -> list[tuple[tuple[int, int], ...]]:
    height, width = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    found: list[tuple[tuple[int, int], ...]] = []
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        stack = [(int(y0), int(x0))]
        seen[y0, x0] = True
        component: list[tuple[int, int]] = []
        while stack:
            y, x = stack.pop()
            component.append((y, x))
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ny, nx = y + dy, x + dx
                if 0 <= ny < height and 0 <= nx < width and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        found.append(tuple(component))
    return found


def fill_small_holes(mask: np.ndarray, max_area: int = 900) -> np.ndarray:
    holes = fill_holes(mask) & ~mask
    out = mask.copy()
    for part in components(holes):
        if len(part) <= max_area:
            ys, xs = zip(*part)
            out[list(ys), list(xs)] = True
    return out


def largest_component(mask: np.ndarray) -> np.ndarray:
    seen = np.zeros_like(mask, dtype=bool)
    best: list[tuple[int, int]] = []
    height, width = mask.shape
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        stack = [(int(y0), int(x0))]
        seen[y0, x0] = True
        component: list[tuple[int, int]] = []
        while stack:
            y, x = stack.pop()
            component.append((y, x))
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ny, nx = y + dy, x + dx
                if 0 <= ny < height and 0 <= nx < width and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        if len(component) > len(best):
            best = component
    out = np.zeros_like(mask)
    if best:
        ys, xs = zip(*best)
        out[list(ys), list(xs)] = True
    return out


def aligned_head(
    rgba: np.ndarray,
    head_poly: np.ndarray,
    base_mask: np.ndarray,
    exclude: np.ndarray | None = None,
) -> np.ndarray:
    mask = head_poly & (rgba[..., 3] > 8)
    if exclude is not None:
        mask &= ~exclude
    dy, dx = best_shift(base_mask, mask)
    shifted = shift_rgba(rgba, dy, dx)
    shifted_mask = shift_rgba(mask.astype(np.uint8), dy, dx).astype(bool)
    return cut(shifted, shifted_mask)


def happy_head(
    idle: np.ndarray,
    happy: np.ndarray,
    head_poly: np.ndarray,
    head_mask: np.ndarray,
    arm_mask: np.ndarray,
    face_poly: np.ndarray,
) -> np.ndarray:
    base = cut(idle, head_mask)
    mask = head_poly & (happy[..., 3] > 8) & ~arm_mask
    dy, dx = best_shift(head_mask, mask)
    aligned = shift_rgba(happy, dy, dx)
    face = face_poly & (aligned[..., 3] > 8) & (base[..., 3] > 8)
    out = base.copy()
    out[face] = aligned[face]
    return out


def arm_up_mask(
    config: OutfitConfig,
    happy: np.ndarray,
    happy_masks: dict[str, np.ndarray],
    region: np.ndarray,
) -> np.ndarray:
    alpha = happy[..., 3] > 8
    data = happy.astype(np.int16)
    r, g, b = data[..., 0], data[..., 1], data[..., 2]
    if config.arm_rule == "auto":
        geometry = polygon_mask((CANVAS, CANVAS), config.arm_geometry_poly)
        hair = happy_masks["hair"] & (r > 175) & (g > 70) & (g < 195) & (r - g > 60)
        core = alpha & ~hair & ~happy_masks["dark"] & geometry & region
        core = core | (happy_masks["dark"] & dilate(core, 2) & geometry & region)
        core = largest_component(fill_small_holes(core))
        return core & alpha
    if config.arm_rule == "full":
        geometry = polygon_mask((CANVAS, CANVAS), config.arm_geometry_poly)
        hair = happy_masks["hair"] & (r > 175) & (g > 70) & (g < 195) & (r - g > 60)
        mask = alpha & ~hair & geometry & region
        return largest_component(fill_small_holes(mask)) & alpha
    if config.arm_rule == "cream":
        if config.arm_geometry_poly:
            geometry = polygon_mask((CANVAS, CANVAS), config.arm_geometry_poly)
        else:
            geometry = (
                ((X < 188) & (Y < 235))
                | ((X < 198) & (Y >= 235) & (Y < 270))
                | ((X < 208) & (Y >= 270))
            )
        base = region & alpha & ~happy_masks["hair"] & geometry & happy_masks["cream"]
        mask = dilate(base, 2) & region & geometry
        if config.arm_geometry_poly:
            mask = largest_component(fill_holes(mask))
        return mask & alpha
    data = happy.astype(np.int16)
    r, g, b = data[..., 0], data[..., 1], data[..., 2]
    skin = (
        (alpha)
        & (r > 190)
        & (g > 140)
        & (b > 110)
        & (r - b < 110)
        & (r - g < 90)
    )
    geometry = None
    if config.arm_geometry_poly:
        geometry = polygon_mask((CANVAS, CANVAS), config.arm_geometry_poly)
        skin = skin & (r - g > 12) & geometry
    mask = skin & region
    if config.arm_sleeve_poly:
        sleeve = polygon_mask((CANVAS, CANVAS), config.arm_sleeve_poly)
        mask |= happy_masks["dark"] & sleeve
    mask |= happy_masks["dark"] & dilate(mask, 4 if geometry is not None else 2) & region
    if geometry is not None:
        mask &= geometry
        return fill_small_holes(mask) & alpha
    mask = fill_holes(mask)
    mask = largest_component(mask)
    return mask & alpha


def hand_anchor(mask: np.ndarray) -> tuple[int, int]:
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return (150, 200)
    top = int(ys.min())
    bottom = int(ys.max())
    band = max(4, int((bottom - top) * 0.18))
    selected = ys <= top + band
    return (int(round(xs[selected].mean())), int(round(ys[selected].mean())))


def rotate_layer(
    rgba: np.ndarray,
    angle: float,
    center: tuple[float, float],
    dy: float = 0.0,
) -> np.ndarray:
    array = rgba.astype(np.float32)
    alpha = array[..., 3:4] / 255.0
    array[..., :3] *= alpha
    turned = Image.fromarray(array.astype(np.uint8)).rotate(
        angle,
        resample=Image.BICUBIC,
        center=center,
        translate=(0.0, dy),
    )
    out = np.asarray(turned).astype(np.float32)
    out_alpha = out[..., 3:4] / 255.0
    out[..., :3] = np.where(
        out_alpha > 0, out[..., :3] / np.maximum(out_alpha, 1e-3), 0.0
    )
    out[out_alpha[..., 0] < 0.08] = 0.0
    return np.clip(out, 0, 255).astype(np.uint8)


def build(config: OutfitConfig) -> None:
    idle = load(config, "idle")
    blink = load(config, "blink")
    happy = load(config, "happy")
    alpha = idle[..., 3] > 8
    idle_masks = color_masks(idle)
    happy_alpha = happy[..., 3] > 8
    happy_masks = color_masks(happy)

    def mask(points: tuple[tuple[int, int], ...]) -> np.ndarray:
        return polygon_mask((CANVAS, CANVAS), points)

    body_poly = mask(config.body_poly)
    arm_down_poly = mask(config.arm_down_poly)
    arm_up_poly = mask(config.arm_up_poly)
    head_poly = mask(config.head_poly)
    face_poly = mask(config.face_poly)

    head_mask = head_poly & alpha
    side_mask = idle_masks["hair"] & (Y >= config.hair_top)
    if config.legs == "silhouette":
        legs_mask = mask(config.legs_poly) & alpha & ~idle_masks["hair"]
    else:
        legs_mask = idle_masks["dark"] & (Y >= config.leg_top)
    left_arm_mask = arm_down_poly & alpha & ~idle_masks["hair"] & ~head_mask
    arm_region = arm_up_poly & happy_alpha
    if config.arm_rule != "auto":
        arm_region = arm_region & ~happy_masks["hair"]
    raised_arm = arm_up_mask(config, happy, happy_masks, arm_region)

    # Align the raised-arm frame with the idle body so the two can be swapped.
    body_ref = (
        alpha & body_poly & ~head_mask & ~dilate(side_mask) & ~dilate(left_arm_mask, 16)
    )
    arm_ref = happy_alpha & body_poly & ~raised_arm & ~happy_masks["hair"]
    shift_y, shift_x = best_shift(body_ref, arm_ref, 4)
    happy_shifted = shift_rgba(happy, shift_y, shift_x)
    happy_shifted_alpha = np.roll(
        happy_alpha.astype(np.uint8), (shift_y, shift_x), axis=(0, 1)
    ).astype(bool)
    happy_shifted_hair = np.roll(
        happy_masks["hair"].astype(np.uint8), (shift_y, shift_x), axis=(0, 1)
    ).astype(bool)

    # The hanging hand/cuff often falls outside arm_down_poly; pick it up where
    # the raised frame proves it is the arm rather than the clothes behind it.
    capsule = (
        dilate(arm_down_poly, 36) & (X < 285) & (Y < 455) & ~head_mask & ~face_poly
    )
    delta = np.abs(idle[..., :3].astype(np.int16) - happy_shifted[..., :3].astype(np.int16))
    changed = delta.max(axis=2) > 40
    arm_pixels = (
        (idle_masks["skin"] | idle_masks["cream"])
        & capsule
        & (changed | ~happy_shifted_alpha)
        & ~legs_mask
    )
    left_arm_mask |= arm_pixels
    arm_cover = dilate(left_arm_mask)

    down_points = config.down_arm_poly or config.arm_down_poly
    down_left = mask(down_points)
    down_right = polygon_mask(
        (CANVAS, CANVAS),
        tuple((CANVAS - 1 - x, y) for x, y in down_points),
    )

    # 另一条下垂手臂过去烘在 body 里，双手动作时会在肩上留下方块。
    # 用下垂手臂轮廓的镜像直接覆盖右侧整条手臂。
    right_arm_mask = (
        down_right
        & alpha
        & ~head_mask
        & ~idle_masks["hair"]
        & ~legs_mask
    )
    right_arm_cover = dilate(right_arm_mask)

    # The raised sleeve must reach the shoulder; otherwise a notch opens there.
    raised_seed = dilate((changed & capsule & (Y < 345)) | raised_arm, 4)
    raised_arm = largest_component(fill_small_holes(raised_seed & arm_up_poly))
    raised_arm &= happy_alpha & arm_up_poly

    # Skin shaded by the hair used to slip into the hair colour mask and stayed
    # glued to the head when the arm went up.
    side_mask &= ~dilate(arm_pixels, 1)
    side_cover = dilate(side_mask)

    body_visible = (
        alpha
        & ~head_mask
        & ~side_cover
        & ~legs_mask
        & ~arm_cover
        & ~right_arm_cover
    )
    body_hidden = body_poly & alpha & side_cover & ~body_visible
    body_hidden |= body_poly & right_arm_cover & alpha & ~body_visible
    body = cut(idle, body_visible)
    arm_fill = dilate(left_arm_mask, 2) & happy_shifted_alpha
    arm_fill &= ~raised_arm
    body[arm_fill] = happy_shifted[arm_fill]
    hidden_src = body_hidden & happy_shifted_alpha & ~raised_arm & ~right_arm_cover
    body[hidden_src] = happy_shifted[hidden_src]
    body_hidden &= ~hidden_src
    if config.fill_color is not None:
        body = fill_region(body, body_hidden, config.fill_color)
    else:
        body = inpaint_neighbors(body, body_hidden, body_visible & (body[..., 3] > 0))

    # 把两条下垂手臂整块从 body 中移除，并用衣服色/邻居色补上。
    # 不这样做，抬手时 body 里烘死的手臂会变成黑色方块。
    down_region = (down_left | down_right) & body_poly
    body[down_region] = 0
    down_fill = down_region | (
        body_poly & (body[..., 3] > 0) & (body[..., 3] < 250)
    )
    if config.fill_color is not None:
        body[down_fill] = config.fill_color
    else:
        body = inpaint_neighbors(
            body, down_fill, (body[..., 3] >= 250) & body_poly
        )
    body[down_fill, 3] = 255

    # Sub-pixel holes under the hair or the replaced down arm turn into a bright
    # line once the layer is scaled down, so the torso backfills every gap.
    backfill = body_poly & alpha & ~head_mask & ~legs_mask & (body[..., 3] <= 8)
    back_src = backfill & happy_shifted_alpha & ~raised_arm
    body[back_src] = happy_shifted[back_src]
    back_rest = backfill & ~back_src
    body[back_rest] = idle[back_rest]

    # Colour masks leave a one-pixel outline unclaimed; hand it to the nearest
    # layer so the idle composite stays identical to the source frame.
    claimed = legs_mask | head_mask | side_mask | left_arm_mask | (body[..., 3] > 8)
    missing = alpha & ~claimed
    head_mask |= missing & dilate(head_poly & alpha, 3)
    side_mask |= missing & dilate(side_mask, 2)
    left_arm_mask |= missing & capsule
    unclaimed = missing & ~head_mask & ~side_mask & ~left_arm_mask
    body[unclaimed] = idle[unclaimed]

    arm_layer = cut(happy, raised_arm)
    shoulder = config.anchors["arm_up"]
    arm_high = rotate_layer(arm_layer, 9.0, shoulder, dy=-3.0)

    layers = {
        "legs": cut(idle, legs_mask),
        "body": body,
        "right_arm": cut(idle, right_arm_mask & down_right),
        "left_arm": cut(idle, left_arm_mask & down_left),
        "side_hair": cut(idle, side_mask),
        "head_idle": cut(idle, head_mask),
        "head_blink": aligned_head(blink, head_poly, head_mask),
        "head_happy": happy_head(
            idle, happy, head_poly, head_mask, raised_arm, face_poly
        ),
        "arm_up": arm_layer,
        "arm_up_high": arm_high,
    }

    config.out.mkdir(parents=True, exist_ok=True)
    for name, rgba in layers.items():
        rgba = rgba.copy()
        rgba[rgba[..., 3] == 0] = 0
        Image.fromarray(rgba).save(config.out / f"{name}.png")
    spec = {
        "outfit": config.outfit,
        "canvas": CANVAS,
        "feet": [256, 500],
        "hand": list(hand_anchor(raised_arm)),
        "draw_order": LAYER_ORDER,
        "layers": {
            role: {
                "file": f"{'head_idle' if role == 'head' else role}.png",
                "depth": config.depths[role],
                "anchor": list(config.anchors[role]),
                **(
                    {
                        "frames": {
                            "idle": "head_idle.png",
                            "blink": "head_blink.png",
                            "happy": "head_happy.png",
                        }
                    }
                    if role == "head"
                    else (
                        {"frames": {"wave": "arm_up.png", "stretch": "arm_up_high.png"}}
                        if role == "arm_up"
                        else {}
                    )
                ),
            }
            for role in LAYER_ORDER
        },
    }
    (config.out / "rig.json").write_text(
        json.dumps(spec, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def check(outfit: str = "casual") -> int:
    config = CONFIGS[outfit]
    idle = load(config, "idle")
    layers = {
        "legs": np.asarray(Image.open(config.out / "legs.png").convert("RGBA")),
        "body": np.asarray(Image.open(config.out / "body.png").convert("RGBA")),
        "right_arm": np.asarray(
            Image.open(config.out / "right_arm.png").convert("RGBA")
        ),
        "left_arm": np.asarray(Image.open(config.out / "left_arm.png").convert("RGBA")),
        "side_hair": np.asarray(Image.open(config.out / "side_hair.png").convert("RGBA")),
        "head": np.asarray(Image.open(config.out / "head_idle.png").convert("RGBA")),
    }
    composed = composite(
        layers, ["legs", "body", "right_arm", "left_arm", "side_hair", "head"]
    )
    mean, coverage = diff_metrics(composed, idle)
    print(f"{outfit} idle composite mean_rgb={mean:.2f} coverage={coverage:.4f}")
    return 0 if mean <= 3.0 and coverage <= 0.005 else 1


def main() -> int:
    names = [arg for arg in sys.argv[1:] if not arg.startswith("--")] or list(CONFIGS)
    unknown = [name for name in names if name not in CONFIGS]
    if unknown:
        print(f"unknown outfit: {', '.join(unknown)}")
        return 2
    if "--check" not in sys.argv:
        for name in names:
            build(CONFIGS[name])
    return max(check(name) for name in names)


if __name__ == "__main__":
    raise SystemExit(main())
