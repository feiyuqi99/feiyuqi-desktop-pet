"""生成"补片"：把动作时胳膊挪开后露出来的那块，用中性姿态里的像素补上。

做法（不改原素材，只多画一张垫在图层的 PNG）：
1. 在窗口里渲染「中性」和若干「抬胳膊」的姿态（4 倍超采样，抗锯齿）；
2. 中性不透明、姿势透明的地方 = 被胳膊让出来、原本根本没画过的洞；
3. 只保留躯干带（sprite y 230..400）——头/脖子另用代码补，避免留下"残影头"；
4. 把这些区域的像素从**中性合成图**里取出来，稍微羽化，写成 512x512 的补片。

输出 assets/rig/maid/patch.png
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# noinspection PyPackageRequirements
import numpy as np  # noqa: E402
# noinspection PyPackageRequirements
from PIL import Image  # noqa: E402
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pet.animation import FEET_X, FEET_Y, SpriteLibrary  # noqa: E402
from pet.behavior import PetState  # noqa: E402
from pet.window import WINDOW_HEIGHT, WINDOW_WIDTH, PetWindow  # noqa: E402

SCALE = 4
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "rig" / "maid" / "patch.png"
BAND = (230.0, 405.0)  # 只补躯干带（sprite 坐标）
POSES = [
    ("neutral", {}),
    ("stretch", {"action": "stretch"}),
    ("wave", {"action": "wave"}),
    ("wave_both", {"action": "wave_both"}),
    ("heart_hands", {"action": "heart_hands"}),
    ("clap", {"action": "clap"}),
    ("type", {"action": "type"}),
    ("wish", {"action": "wish"}),
]


def shot(window: PetWindow) -> np.ndarray:
    image = QImage(int(WINDOW_WIDTH * SCALE), int(WINDOW_HEIGHT * SCALE),
                   QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.scale(SCALE, SCALE)
    window.render(p, QPoint(0, 0))
    p.end()
    image = image.convertToFormat(QImage.Format_RGBA8888)
    arr = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
        image.height(), image.width(), 4)
    # 必须 copy：constBits 的内存归 QImage 管，QImage 一被回收这块就是野指针（会段错误）
    return arr.copy()


def to_sprite(arr: np.ndarray) -> np.ndarray:
    """窗口 4 倍图 → 512x512 sprite 空间（最近邻，够用）。"""
    h, w = arr.shape[:2]
    sx = np.arange(512)
    sy = np.arange(512)
    ix = np.clip(((FEET_X + (sx - 256) * 0.4) * SCALE).astype(int), 0, w - 1)
    iy = np.clip(((FEET_Y + (sy - 500) * 0.4) * SCALE).astype(int), 0, h - 1)
    return arr[iy][:, ix]


def dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    out = mask.copy()
    for _ in range(radius):
        padded = np.pad(out, 1, mode="constant")
        stack = np.stack([
            padded[1:-1, :-2], padded[1:-1, 2:], padded[:-2, 1:-1], padded[2:, 1:-1],
        ])
        out = out | stack.any(axis=0)
    return out


def under_plate() -> np.ndarray:
    """「胳膊下面应该是什么颜色」的地板图。

    直接用各层原图在中性位叠出来（rig 的 9 层共用同一个 512 坐标系，中性下就是原图坐标），
    **只叠躯干/头发/头，不含两条胳膊**——胳膊一旦抬起，它原来盖住的地方应该是身子，
    不能拿中性合成图去填，否则把袖口、手套复制成一截"残肢"贴在身上。
    """
    folder = ROOT / "assets" / "rig" / "maid"
    plate = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    for name in ("legs.png", "body.png", "side_hair.png", "head_idle.png"):
        path = folder / name
        if path.exists():
            plate.alpha_composite(Image.open(path).convert("RGBA"))
    return np.array(plate)


def main() -> None:
    app = QApplication.instance() or QApplication([])
    sprites = SpriteLibrary()
    sprites.preload()
    window = PetWindow(sprites)
    window.resize(WINDOW_WIDTH, WINDOW_HEIGHT)
    window.set_outfit("maid")
    window.show()

    shots: dict[str, np.ndarray] = {}
    for name, overrides in POSES:
        window.apply_state(PetState(**overrides))
        for _ in range(70):
            warm = QImage(WINDOW_WIDTH, WINDOW_HEIGHT, QImage.Format_ARGB32)
            warm.fill(Qt.transparent)
            window.render(warm)
            time.sleep(0.006)
        shots[name] = to_sprite(shot(window))

    neutral = shots["neutral"]
    neutral_solid = neutral[..., 3] > 128
    revealed = np.zeros((512, 512), dtype=bool)
    for name, arr in shots.items():
        if name == "neutral":
            continue
        revealed |= neutral_solid & (arr[..., 3] <= 128)

    band = np.zeros((512, 512), dtype=bool)
    band[int(BAND[0]):int(BAND[1]) + 1, :] = True
    revealed &= band

    grown = dilate(revealed, 3)
    print(f"revealed={revealed.sum()} px, grown={grown.sum()} px")

    # 填色来源：胳膊下面的「地板图」，不是中性合成图
    plate = under_plate()
    plate_solid = plate[..., 3] > 128
    covered = grown & plate_solid
    print(f"grown={grown.sum()} px, 地板图覆盖 {covered.sum()} px"
          f"（缺 {(grown & ~plate_solid).sum()} px）")

    patch = np.zeros((512, 512, 4), dtype=np.uint8)
    patch[..., :3] = plate[..., :3]
    feather = dilate(grown, 2) & ~grown & plate_solid
    alpha = np.zeros((512, 512), dtype=float)
    alpha[covered] = 255.0
    alpha[feather] = 90.0
    patch[..., 3] = alpha.astype(np.uint8)
    patch[~dilate(grown, 2)] = 0

    # 地板图也空着的那块（原素材胳膊底下从来没画过像素）：拿邻居颜色往外推，
    # 推出来的是腋下的衣服/皮肤色，不会像复制中性图那样留一截"残肢"。
    fill = grown & ~plate_solid
    rgb = patch[..., :3].astype(np.float32)
    known = covered.copy()
    for _ in range(96):
        pending = fill & ~known
        if not pending.any():
            break
        acc = np.zeros_like(rgb)
        count = np.zeros((512, 512), dtype=np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            acc += np.roll(rgb, (dy, dx), axis=(0, 1)) * np.roll(known, (dy, dx), axis=(0, 1))[..., None]
            count += np.roll(known, (dy, dx), axis=(0, 1))
        step = pending & (count > 0)
        rgb[step] = acc[step] / count[step][..., None]
        known |= step
    patch[..., :3] = rgb.astype(np.uint8)
    patch[..., 3] = np.where(known, 255, patch[..., 3]).astype(np.uint8)

    # 脖子：头往上/歪的时候下巴和衣领之间会裂开，垫一段皮肤色颈柱兜底。
    # （不参与上面的"被让出来"统计——那会把下巴像素复制成残影）
    # noinspection PyPackageRequirements
    from PIL import ImageDraw  # noqa: PLC0415

    neck = Image.fromarray(patch, mode="RGBA")
    draw = ImageDraw.Draw(neck)
    draw.rounded_rectangle((234, 236, 278, 306), radius=16, fill=(245, 210, 178, 255))
    draw.rounded_rectangle((240, 236, 272, 306), radius=14, fill=(253, 234, 213, 255))
    patch = np.array(neck)

    Image.fromarray(patch, mode="RGBA").save(OUT)
    print("wrote", OUT)

    preview = np.zeros((512 * 2, 512, 4), dtype=np.uint8)
    compose = shots["stretch"].copy()
    over = patch[..., 3] > 8
    compose[over] = patch[over]
    preview[:512] = shots["stretch"]
    preview[512:] = compose
    Image.fromarray(preview, mode="RGBA").convert("RGB").save(
        ROOT / "_out" / "patch_preview.png")
    app.quit()


if __name__ == "__main__":
    main()
