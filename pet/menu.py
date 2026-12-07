"""托盘菜单与右键菜单的构建、复用和状态同步。

菜单项的回调全部落在 ``PetApp`` 上；这里只负责组织 QMenu 结构，
避免 ``app.py`` 继续膨胀。``PetApp`` 通过 ``build_context_menu`` /
``build_tray_menu`` 两个入口使用本模块。
"""
from __future__ import annotations

import time
from typing import TYPE_CHECKING

from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QMenu

from .actions import menu_groups
from .outfits import available_outfits
from .sizes import PET_SIZE_LABELS

if TYPE_CHECKING:
    from .app import PetApp

MENU_STYLE = """
QMenu {
    background: #F0EEE6;
    border: 1px solid #D97757;
    padding: 4px;
}
QMenu::item {
    padding: 6px 22px 6px 18px;
    color: #3D3929;
}
QMenu::item:selected {
    background: #E8D8CC;
}
QMenu::item:disabled {
    color: #9A9488;
}
QMenu::separator {
    height: 1px;
    background: #D9CFC3;
    margin: 4px 8px;
}
"""


def style_menu(menu: QMenu) -> None:
    menu.setStyleSheet(MENU_STYLE)


def iter_actions(menu: QMenu):
    """深度优先遍历菜单里的叶子 action（跳过子菜单本身）。"""
    for action in menu.actions():
        submenu = action.menu()
        if submenu is not None:
            yield from iter_actions(submenu)
        else:
            yield action


def pomodoro_info(app: PetApp) -> str:
    if app.companion.phase == "idle":
        return "空闲"
    remaining = app.companion.remaining(time.time())
    minutes, seconds = divmod(remaining, 60)
    phase = "专注" if app.companion.phase == "focus" else "休息"
    return f"{phase} · {minutes:02d}:{seconds:02d}"


def build_tray_menu(app: PetApp) -> QMenu:
    menu = QMenu()
    style_menu(menu)
    populate_menu(app, menu, full=True)
    menu.aboutToShow.connect(lambda: sync_menu(app, menu))
    return menu


def build_context_menu(app: PetApp) -> QMenu:
    # 右键菜单缓存复用：每次 QMenu(app.window) 都会成为窗口子对象，
    # 不删除会在长时间运行中不断累积。
    menu = getattr(app, "_context_menu", None)
    if menu is not None:
        return menu
    menu = QMenu(app.window)
    style_menu(menu)
    populate_menu(app, menu, full=False)
    menu.aboutToShow.connect(lambda: sync_menu(app, menu))
    app._context_menu = menu
    return menu


# noinspection PyProtectedMember
def populate_menu(app: PetApp, menu: QMenu, full: bool) -> None:
    action = menu.addAction("✋ 摸摸头")
    action.triggered.connect(lambda: app._on_clicked("head"))
    action = menu.addAction("💬 说句话")
    action.triggered.connect(app._say_something)
    action = menu.addAction("📊 今天陪得怎么样")
    action.triggered.connect(app._open_review)

    action_menu = menu.addMenu("🎬 做点什么")
    style_menu(action_menu)
    for group_label, specs in menu_groups():
        group_menu = action_menu.addMenu(group_label)
        style_menu(group_menu)
        for spec in specs:
            item = group_menu.addAction(spec.label)
            item.triggered.connect(
                lambda checked=False, kind=spec.id: app._do_action(kind)
            )

    outfit_menu = menu.addMenu("👗 换衣服")
    style_menu(outfit_menu)
    outfit_group = QActionGroup(outfit_menu)
    outfit_group.setExclusive(True)
    for outfit in available_outfits():
        item = outfit_menu.addAction(outfit.label)
        item.setCheckable(True)
        item.setChecked(app.config.outfit == outfit.id)
        item.setData(f"outfit:{outfit.id}")
        outfit_group.addAction(item)
        item.triggered.connect(
            lambda checked=False, value=outfit.id: app._set_outfit(value)
        )

    size_menu = menu.addMenu("📏 体型")
    style_menu(size_menu)
    size_group = QActionGroup(size_menu)
    size_group.setExclusive(True)
    for value, label in PET_SIZE_LABELS:
        item = size_menu.addAction(label)
        item.setCheckable(True)
        item.setChecked(app.config.settings.pet_size == value)
        item.setData(f"size:{value}")
        size_group.addAction(item)
        item.triggered.connect(
            lambda checked=False, size_value=value: app._set_pet_size(size_value)
        )

    pomo_menu = menu.addMenu("⏳ 一起专注")
    style_menu(pomo_menu)
    info = pomo_menu.addAction(pomodoro_info(app))
    info.setEnabled(False)
    info.setData("pomo_info")
    pomo_menu.addSeparator()
    item = pomo_menu.addAction("开始专注")
    item.triggered.connect(app._start_focus)
    item = pomo_menu.addAction("休息五分钟")
    item.triggered.connect(app._start_break)
    item = pomo_menu.addAction("停止")
    item.triggered.connect(app._stop_pomodoro)

    action = menu.addAction("🌙 安静一会儿（30 分钟）")
    action.triggered.connect(app._quiet_30)
    action = menu.addAction("🏷 给我起个名字")
    action.triggered.connect(app._rename)
    action = menu.addAction("📍 记住这个位置")
    action.triggered.connect(app._set_home)
    action = menu.addAction("↩ 回到原位")
    action.triggered.connect(app._go_home)

    settings_menu = menu.addMenu("⚙ 设置")
    style_menu(settings_menu)
    add_settings_menu(app, settings_menu)

    if full:
        menu.addSeparator()
        action = menu.addAction("🧹 清空记忆")
        action.triggered.connect(app._clear_memory)

    menu.addSeparator()
    action = menu.addAction("🙈 隐藏" if app.window.isVisible() else "👀 显示")
    action.setData("toggle")
    action.triggered.connect(app._toggle_visibility)
    action = menu.addAction("🔄 重启")
    action.triggered.connect(app._restart)
    action = menu.addAction("🌛 先去睡了")
    action.triggered.connect(app._exit)


# noinspection PyProtectedMember
def add_settings_menu(app: PetApp, menu: QMenu) -> None:
    action = menu.addAction("允许甩抛")
    action.setCheckable(True)
    action.setChecked(app.config.settings.throwable)
    action.setData("throwable")
    action.triggered.connect(lambda checked=False: app._set_throwable(checked))

    action = menu.addAction("随音乐反应")
    action.setCheckable(True)
    action.setChecked(app.config.settings.music)
    action.setData("music")
    action.triggered.connect(lambda checked=False: app._set_music(checked))

    care_menu = menu.addMenu("💗 关怀提醒")
    style_menu(care_menu)
    for label, key in (
        ("定时问候", "greet"),
        ("闭眼休息", "eyes"),
        ("喝水", "water"),
        ("吃饭", "meal"),
    ):
        item = care_menu.addAction(label)
        item.setCheckable(True)
        item.setChecked(getattr(app.config.settings, f"care_{key}"))
        item.setData(f"care_{key}")
        item.triggered.connect(
            lambda checked=False, care_key=key: app._set_care(care_key, checked)
        )

    menu.addSeparator()

    action = menu.addAction("久坐提醒")
    action.setCheckable(True)
    action.setChecked(app.config.settings.sit_reminder)
    action.setData("sit")
    action.triggered.connect(lambda checked=False: app._set_sit(checked))

    action = menu.addAction("整点报时")
    action.setCheckable(True)
    action.setChecked(app.config.settings.hourly_chime)
    action.setData("hourly")
    action.triggered.connect(lambda checked=False: app._set_hourly(checked))

    action = menu.addAction("环境感知")
    action.setCheckable(True)
    action.setChecked(app.config.settings.perception)
    action.setData("perception")
    action.triggered.connect(lambda checked=False: app._set_perception(checked))

    action = menu.addAction("始终置顶")
    action.setCheckable(True)
    action.setChecked(app.config.settings.always_on_top)
    action.setData("always_top")
    action.triggered.connect(lambda checked=False: app._set_always_top(checked))

    action = menu.addAction("开机自动启动")
    action.setCheckable(True)
    action.setChecked(app.config.settings.autostart)
    action.setData("autostart")
    action.triggered.connect(lambda checked=False: app._set_autostart(checked))

    chat_menu = menu.addMenu("🗣 话多程度")
    style_menu(chat_menu)
    chat_group = QActionGroup(chat_menu)
    chat_group.setExclusive(True)
    for label, value in (("安静", "quiet"), ("正常", "normal"), ("话痨", "chatty")):
        item = chat_menu.addAction(label)
        item.setCheckable(True)
        item.setChecked(app.config.settings.chattiness == value)
        item.setData(f"chattiness:{value}")
        chat_group.addAction(item)
        item.triggered.connect(
            lambda checked=False, chat_value=value: app._set_chattiness(chat_value)
        )


# noinspection PyProtectedMember
def sync_menu(app: PetApp, menu: QMenu | None = None) -> None:
    menu = menu or app._tray_menu
    for action in iter_actions(menu):
        data = action.data()
        if data == "sit":
            action.setChecked(app.config.settings.sit_reminder)
        elif data == "hourly":
            action.setChecked(app.config.settings.hourly_chime)
        elif data == "perception":
            action.setChecked(app.config.settings.perception)
        elif data == "always_top":
            action.setChecked(app.config.settings.always_on_top)
        elif data == "throwable":
            action.setChecked(app.config.settings.throwable)
        elif data == "music":
            action.setChecked(app.config.settings.music)
        elif data in ("care_greet", "care_eyes", "care_water", "care_meal"):
            action.setChecked(getattr(app.config.settings, data))
        elif data == "toggle":
            action.setText("🙈 隐藏" if app.window.isVisible() else "👀 显示")
        elif isinstance(data, str) and data.startswith("outfit:"):
            action.setChecked(app.config.outfit == data.split(":", 1)[1])
        elif isinstance(data, str) and data.startswith("chattiness:"):
            action.setChecked(app.config.settings.chattiness == data.split(":", 1)[1])
        elif isinstance(data, str) and data.startswith("size:"):
            action.setChecked(app.config.settings.pet_size == data.split(":", 1)[1])
        elif data == "pomo_info":
            action.setText(pomodoro_info(app))
