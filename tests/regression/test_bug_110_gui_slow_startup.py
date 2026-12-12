"""Bug 110: construir a MainWindow levava ~1,7 s no Windows. Cada linha de ferramenta chamava
``setVisible(True)`` num QLabel ainda sem pai, o que abre (e depois destrói ao reparentar) uma janela
de topo nativa: 22 janelas por tela inicial (~1 s). Agora nada vira janela de topo durante a
construção. Também garante que a construção não importa módulos pesados."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QObject, QSettings
from PySide6.QtWidgets import QApplication, QWidget

from livreconvert.gui.window import MainWindow

_APP = QApplication.instance() or QApplication([])

pytestmark = pytest.mark.regression


class _ShowSpy(QObject):
    def __init__(self) -> None:
        super().__init__()
        self.windows: list[str] = []

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            self.windows.append(type(obj).__name__)
        return False


def test_construction_never_shows_a_toplevel_window(tmp_path):
    spy = _ShowSpy()
    _APP.installEventFilter(spy)
    try:
        w = MainWindow(settings=QSettings(str(tmp_path / "p.ini"), QSettings.Format.IniFormat), libreoffice=True)
        w2 = MainWindow(settings=QSettings(str(tmp_path / "q.ini"), QSettings.Format.IniFormat), libreoffice=False)
    finally:
        _APP.removeEventFilter(spy)
    assert spy.windows == []
    w.close()
    w2.close()


def test_construction_does_not_import_heavy_modules():
    code = (
        "import os, sys\n"
        "os.environ['QT_QPA_PLATFORM']='offscreen'\n"
        "from livreconvert.gui.app import create_app\n"
        "app = create_app([])\n"
        "from livreconvert.gui.window import MainWindow\n"
        "from PySide6.QtCore import QSettings\n"
        "w = MainWindow(settings=QSettings('x.ini', QSettings.Format.IniFormat), libreoffice=False)\n"
        "heavy = [m for m in ('pikepdf','pypdfium2','numpy','reportlab','pypdf','PIL') if m in sys.modules]\n"
        "print('HEAVY', heavy)\n"
    )
    out = subprocess.run(
        [sys.executable, "-I", "-c", code], check=False, capture_output=True, text=True, timeout=120, cwd=os.getcwd(),
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
    )
    assert "HEAVY []" in out.stdout, out.stdout + out.stderr
