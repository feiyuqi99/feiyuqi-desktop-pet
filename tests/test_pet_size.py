"""体型档位：配置读写、窗口缩放、命中测试、菜单勾选。"""
from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# noinspection PyPackageRequirements
import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from pet.animation import (
    DISPLAY_SCALE,
    FEET_Y,
    SPRITE_FEET_X,
    SPRITE_FEET_Y,
    SpriteLibrary,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
    body_height,
)
from pet.app import PetApp
from pet.config import Config, Settings, _load_settings
from pet.sizes import DEFAULT_PET_SIZE, PET_SIZE_LABELS, PET_SIZES, pet_scale, pet_size_kind
from pet.window import PetWindow

_APP = QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def sprites() -> SpriteLibrary:
    library = SpriteLibrary()
    library.preload("maid")
    return library


@pytest.fixture
def window(sprites) -> PetWindow:
    win = PetWindow(sprites)
    win.set_outfit("maid")
    return win


def test_size_table_is_ordered_and_default_is_in_consumer_range():
    heights = [body_height(kind) for kind, _ in PET_SIZE_LABELS]
    assert heights == sorted(heights)
    assert 130 <= body_height(DEFAULT_PET_SIZE) <= 170
    assert set(PET_SIZES) == {kind for kind, _ in PET_SIZE_LABELS}


def test_unknown_size_falls_back_to_default():
    assert pet_size_kind("huge") == DEFAULT_PET_SIZE
    assert pet_size_kind(None) == DEFAULT_PET_SIZE
    assert _load_settings({"pet_size": "mini"}).pet_size == "mini"
    assert _load_settings({"pet_size": 42}).pet_size == DEFAULT_PET_SIZE
    assert Settings().pet_size == DEFAULT_PET_SIZE


def test_set_pet_scale_resizes_window_and_keeps_feet_anchor(window):
    window.set_pet_scale(pet_scale("small"), keep_feet=False)
    assert window.width() == round(WINDOW_WIDTH * pet_scale("small"))
    assert window.height() == round(WINDOW_HEIGHT * pet_scale("small"))
    assert window.feet_y == pytest.approx(FEET_Y * pet_scale("small"))
    assert window.feet_x == pytest.approx(window.width() / 2)


def test_switching_size_keeps_feet_on_screen(window):
    window.move(400, 300)
    before = window.y() + window.feet_y
    window.set_pet_scale(pet_scale("large"))
    after = window.y() + window.feet_y
    assert after == pytest.approx(before, abs=1.5)


def test_hit_test_follows_scale(window):
    kind = "mini"
    window.set_pet_scale(pet_scale(kind), keep_feet=False)
    scale = DISPLAY_SCALE * pet_scale(kind)
    # sprite(256, 90) 是头部中心，换算到窗口坐标后还应判成有身体。
    x = window.feet_x + (256 - SPRITE_FEET_X) * scale
    y = window.feet_y + (90 - SPRITE_FEET_Y) * scale
    assert window.part_at_position(QPointF(x, y)) is not None
    # 窗口左上角是空白，不能被判成点到了宠物。
    assert window.part_at_position(QPointF(1, 1)) is None


def test_rendered_body_scales_with_the_preset(window):
    sizes = {}
    for kind in ("mini", "standard"):
        window.set_pet_scale(pet_scale(kind), keep_feet=False)
        image = window.grab().toImage()
        heights = [
            y
            for y in range(image.height())
            if any(image.pixelColor(x, y).alpha() > 24 for x in range(0, image.width(), 3))
        ]
        sizes[kind] = heights[-1] - heights[0]
    ratio = sizes["standard"] / sizes["mini"]
    expected = pet_scale("standard") / pet_scale("mini")
    assert ratio == pytest.approx(expected, rel=0.06)


def test_menu_exposes_size_submenu_and_syncs_checked_state():
    app = PetApp.__new__(PetApp)
    app.config = Config()
    app.config.settings.pet_size = "large"
    app.window = QWidget()
    app.companion = SimpleNamespace(phase="idle", remaining=lambda now: 0)

    menu = app.build_context_menu()
    # 必须把 actions() 整个列表留住：PySide6 这版里 QAction 包装被回收时会把
    # C++ 对象一起删掉，连带删掉它的子菜单，后面再访问就是 already deleted。
    parent_actions = menu.actions()
    submenus = []
    for action in parent_actions:
        sub = action.menu()
        if sub is not None:
            submenus.append(sub)
    size_menu = next((sub for sub in submenus if sub.title().endswith("体型")), None)
    assert size_menu is not None
    size_actions = size_menu.actions()
    assert [action.text() for action in size_actions] == [
        label for _, label in PET_SIZE_LABELS
    ]
    assert all(action.isCheckable() for action in size_actions)

    from pet.menu import sync_menu

    sync_menu(app, menu)
    checked = [action.text() for action in size_menu.actions() if action.isChecked()]
    assert checked == ["大"]
