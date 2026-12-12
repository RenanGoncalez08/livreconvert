"""Bug 108: com o foco por Tab em uma linha de ferramenta, item da navegação, logo ou botão, só a
barra de espaço ativava; Enter não fazia nada (QAbstractButton só ativa com Espaço). No Windows,
Enter também ativa linhas e botões."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication, QEvent, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from livreconvert.gui import widgets
from livreconvert.gui.window import MainWindow

_APP = QApplication.instance() or QApplication([])

pytestmark = pytest.mark.regression


@pytest.fixture
def win(tmp_path, monkeypatch):
    monkeypatch.setattr(widgets, "motion_enabled", lambda: False)
    w = MainWindow(settings=QSettings(str(tmp_path / "p.ini"), QSettings.Format.IniFormat), libreoffice=True)
    w.show()
    _APP.processEvents()
    yield w
    w.close()
    w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    _APP.processEvents()


KEYS = [Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space]


@pytest.mark.parametrize("key", KEYS)
def test_tool_row_activates_with_enter_and_space(win, key):
    row = win.screen_widget.rows["pdf-merge"]
    row.setFocus()
    QTest.keyClick(row, key)
    assert win.current == "pdf-merge"


@pytest.mark.parametrize("key", KEYS)
def test_nav_item_activates_with_enter_and_space(win, key):
    item = win.sidebar.items["pdf-rotate"]
    item.setFocus()
    QTest.keyClick(item, key)
    assert win.current == "pdf-rotate"


@pytest.mark.parametrize("key", KEYS)
def test_brand_goes_home_with_enter_and_space(win, key):
    win.open_tool("pdf-info")
    win.topbar.brand.setFocus()
    QTest.keyClick(win.topbar.brand, key)
    assert win.current is None


@pytest.mark.parametrize("key", KEYS)
def test_paint_buttons_click_with_enter_and_space(win, key):
    win.open_tool("pdf-compress")
    hits = []
    btn = win.screen_widget.pick
    btn.clicked.connect(lambda: hits.append(1))
    btn.setFocus()
    # evita abrir o diálogo de arquivos de verdade
    btn.clicked.disconnect()
    btn.clicked.connect(lambda: hits.append(1))
    QTest.keyClick(btn, key)
    assert hits == [1]


def test_disabled_nav_item_ignores_enter(win):
    item = win.sidebar.items["pdf-rotate"]
    item.setEnabled(False)
    QTest.keyClick(item, Qt.Key.Key_Return)
    assert win.current is None
