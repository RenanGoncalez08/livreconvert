"""Bug 112: no exe do PyInstaller a barra de tarefas do Windows 11 mostrava o ícone genérico.

A barra usa o ícone da CLASSE da janela. O Qt registra a classe com o recurso "IDI_ICON1", que o
PyInstaller não cria com esse nome; o WM_SETICON da janela estava certo, mas a classe não. Agora a
MainWindow copia os ícones da janela para a classe (GCLP_HICON/GCLP_HICONSM) antes de mostrar."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from livreconvert.gui import winchrome
from livreconvert.gui.window import MainWindow

_APP = QApplication.instance() or QApplication([])

pytestmark = pytest.mark.regression


@pytest.fixture
def calls(monkeypatch):
    seen: list[tuple[int, int, int]] = []

    def fake_set(hwnd, big, small):
        seen.append((hwnd, big, small))
        return True

    monkeypatch.setattr(winchrome, "get_window_icons", lambda hwnd: (0x1234, 0x5678))
    monkeypatch.setattr(winchrome, "set_class_icon", fake_set)
    return seen


def _window(tmp_path):
    return MainWindow(
        settings=QSettings(str(tmp_path / "p.ini"), QSettings.Format.IniFormat), libreoffice=False
    )


def test_place_window_sets_class_icon_before_show(tmp_path, calls):
    w = _window(tmp_path)
    assert not w.isVisible()
    w.place_window()
    assert calls, "set_class_icon não foi chamado antes de mostrar"
    hwnd, big, small = calls[0]
    assert hwnd and big and small
    w.close()


def test_show_event_reapplies_class_icon(tmp_path, calls):
    w = _window(tmp_path)
    w.show()
    assert calls and all(b and s for _, b, s in calls)
    w.close()


def test_window_never_fails_if_icon_api_raises(tmp_path, monkeypatch):
    def boom(hwnd):
        raise RuntimeError("x")

    monkeypatch.setattr(winchrome, "apply_class_icon_from_window", boom)
    w = _window(tmp_path)
    assert w.apply_class_icon() is False
    w.close()
