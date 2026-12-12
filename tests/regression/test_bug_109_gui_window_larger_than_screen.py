"""Bug 109: a janela abria em 1200x820 mesmo em telas pequenas (1920x1080 a 125% = 1536x816 lógicos
úteis): passava da área útil e o rodapé da navegação ficava atrás da barra de tarefas. Agora o
tamanho inicial é limitado a 92% da área útil, a janela abre centralizada e a geometria é salva/
restaurada (com descarte se cair fora de todas as telas)."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QRect, QSettings
from PySide6.QtWidgets import QApplication

from livreconvert.gui import window as winmod
from livreconvert.gui.window import MainWindow, geometry_is_visible, initial_geometry

_APP = QApplication.instance() or QApplication([])

pytestmark = pytest.mark.regression


def test_initial_geometry_fits_small_work_area():
    avail = QRect(0, 0, 1536, 816)  # 1920x1080 a 125%, já sem a barra de tarefas
    r = initial_geometry(avail)
    assert avail.contains(r)
    assert r.height() <= int(816 * 0.92)
    assert r.width() <= 1200
    assert r.center() == avail.center() or (abs(r.center().x() - avail.center().x()) <= 1
                                            and abs(r.center().y() - avail.center().y()) <= 1)


def test_initial_geometry_keeps_default_on_big_screen_and_centers_with_offset():
    avail = QRect(1920, 40, 2560, 1400)  # segundo monitor, com origem deslocada
    r = initial_geometry(avail)
    assert (r.width(), r.height()) == (1200, 820)
    assert avail.contains(r)
    assert abs(r.center().x() - avail.center().x()) <= 1
    assert abs(r.center().y() - avail.center().y()) <= 1


def test_initial_geometry_respects_minimum():
    r = initial_geometry(QRect(0, 0, 700, 500))
    assert (r.width(), r.height()) == (800, 600)


def test_geometry_visibility_rule():
    screens = [QRect(0, 0, 1536, 816)]
    assert geometry_is_visible(QRect(100, 50, 1200, 700), screens)
    assert not geometry_is_visible(QRect(3000, 100, 1200, 700), screens)  # monitor removido
    assert not geometry_is_visible(QRect(1500, 800, 1200, 700), screens)  # só um cantinho


def test_window_saves_and_restores_geometry(tmp_path):
    ini = str(tmp_path / "p.ini")
    w = MainWindow(settings=QSettings(ini, QSettings.Format.IniFormat), libreoffice=False)
    w.place_window()
    w.show()
    w.setGeometry(QRect(0, 0, 800, 600))  # a tela offscreen tem 800x600: só isso cabe
    before = w.geometry()
    w.close()
    saved = QSettings(ini, QSettings.Format.IniFormat)
    assert saved.value("window/geometry") is not None

    w2 = MainWindow(settings=QSettings(ini, QSettings.Format.IniFormat), libreoffice=False)
    maximized = w2.place_window()
    assert not maximized
    assert w2.size() == before.size()


def test_saved_geometry_outside_all_screens_falls_back_to_centered_default(tmp_path, monkeypatch):
    ini = str(tmp_path / "p.ini")
    w = MainWindow(settings=QSettings(ini, QSettings.Format.IniFormat), libreoffice=False)
    w.setGeometry(QRect(5000, 4000, 900, 650))
    w.show()
    w.close()  # salva uma geometria que agora fica fora das telas
    monkeypatch.setattr(winmod, "geometry_is_visible", lambda frame, screens: False)
    w2 = MainWindow(settings=QSettings(ini, QSettings.Format.IniFormat), libreoffice=False)
    w2.place_window()
    avail = QApplication.primaryScreen().availableGeometry()
    assert avail.contains(w2.geometry())
    assert (w2.width(), w2.height()) == (initial_geometry(avail).width(), initial_geometry(avail).height())


def test_maximized_flag_is_persisted(tmp_path):
    ini = str(tmp_path / "p.ini")
    w = MainWindow(settings=QSettings(ini, QSettings.Format.IniFormat), libreoffice=False)
    w.setGeometry(QRect(0, 0, 800, 600))
    w.show()
    w.close()
    s = QSettings(ini, QSettings.Format.IniFormat)
    s.setValue("window/maximized", True)
    s.sync()
    w2 = MainWindow(settings=QSettings(ini, QSettings.Format.IniFormat), libreoffice=False)
    assert w2.place_window() is True
