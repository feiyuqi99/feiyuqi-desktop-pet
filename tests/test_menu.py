from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMenu, QWidget

from pet.app import PetApp
from pet.config import Config

_APP = QApplication.instance() or QApplication([])


def test_context_menu_is_built_once_and_reused():
    app = PetApp.__new__(PetApp)
    app.config = Config()
    app.window = QWidget()
    app.companion = SimpleNamespace(phase="idle", remaining=lambda now: 0)

    first = app.build_context_menu()
    second = app.build_context_menu()

    assert first is second
    menus = [child for child in app.window.children() if isinstance(child, QMenu)]
    assert menus == [first]
