"""离屏渲染动作 contact sheet，方便检查动作节奏、穿模和道具位置。

用法：
    python tools/preview_actions.py --outfit maid
    python tools/preview_actions.py --actions wave,clap,read --out _out/actions
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# noinspection PyPackageRequirements
from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pet.actions import ALL_ACTIONS, ActionSpec  # noqa: E402
from pet.animation import SpriteLibrary  # noqa: E402
from pet.behavior import Behavior, PetState  # noqa: E402
from pet.outfits import available_ids  # noqa: E402
from pet.rig import RigMotion  # noqa: E402
from pet.window import PetWindow  # noqa: E402

CELL = (248, 216)


# noinspection PyProtectedMember
def render_action(window: PetWindow, spec: ActionSpec, progress: float, props: set[str]) -> Image.Image:
    state = PetState(
        mode="action",
        action=spec.id,
        expression=spec.expression,
        prop=spec.id if spec.id in props else "",
        action_progress=progress,
    )
    window.apply_state(state)
    if window._rig is not None:
        motion = RigMotion()
        motion.action_name = spec.id
        frames = int(progress * spec.duration * 60)
        for index in range(frames):
            motion.update(1 / 60, state, index / 60)
        window._rig.motion = motion
    image = QImage(CELL[0], CELL[1], QImage.Format_RGBA8888)
    image.fill(0)
    window.render(image)
    raw = bytes(image.constBits())
    return Image.frombytes("RGBA", (CELL[0], CELL[1]), raw)


def sheet(outfit: str, specs: list[ActionSpec], steps: int) -> Image.Image:
    sprites = SpriteLibrary()
    sprites.preload(outfit)
    window = PetWindow(sprites)
    window.set_outfit(outfit)
    props = Behavior().action_props
    width = CELL[0] * steps + 8 * (steps + 1)
    height = (CELL[1] + 26) * len(specs) + 8
    canvas = Image.new("RGB", (width, height), (32, 32, 38))
    draw = ImageDraw.Draw(canvas)
    for row, spec in enumerate(specs):
        y = 8 + row * (CELL[1] + 26)
        draw.text((10, y), spec.id, fill=(235, 235, 240))
        for step in range(steps):
            progress = step / max(1, steps - 1)
            cell = render_action(window, spec, progress, props)
            x = 8 + step * (CELL[0] + 8)
            canvas.paste(cell, (x, y + 18), cell)
    return canvas


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--outfit", default="maid", choices=available_ids())
    parser.add_argument("--actions", default="", help="逗号分隔的 action id；默认全部")
    parser.add_argument("--steps", type=int, default=5)
    parser.add_argument("--out", default="_out/actions")
    args = parser.parse_args()

    ids = [part.strip() for part in args.actions.split(",") if part.strip()]
    specs = [ALL_ACTIONS[key] for key in ids] if ids else list(ALL_ACTIONS.values())
    unknown = [key for key in ids if key not in ALL_ACTIONS]
    if unknown:
        parser.error(f"unknown actions: {', '.join(unknown)}")

    app = QApplication.instance() or QApplication([])
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    image = sheet(args.outfit, specs, max(2, args.steps))
    path = out_dir / f"{args.outfit}.png"
    image.save(path)
    print(f"{path} ({image.width}x{image.height})")
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
