"""Bug 104: o sinal de "salvo"/"falha ao salvar" chegando depois de "Começar de novo" levantava
RuntimeError (botão/rótulo do resultado já destruídos)."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication, QEvent, QSettings
from PySide6.QtWidgets import QApplication

from livreconvert.gui.window import MainWindow, ToolScreen

_APP = QApplication.instance() or QApplication([])

pytestmark = pytest.mark.regression


def _flush():
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    _APP.processEvents()


@pytest.mark.parametrize("failed", [False, True])
def test_save_signal_after_restart_does_not_raise(tmp_path, pdf_factory, failed):
    settings = QSettings(str(tmp_path / "p.ini"), QSettings.Format.IniFormat)
    win = MainWindow(settings=settings, libreoffice=True)
    try:
        win.open_tool("pdf-rotate")
        screen = win.screen_widget
        assert isinstance(screen, ToolScreen)
        from livreconvert.service import FileResult

        screen._size_before = 10
        screen._files_at_start = []
        screen.show_file(FileResult("a.pdf", b"x", "application/pdf"))
        screen.restart()
        _flush()
        if failed:
            screen._on_save_failed("disco cheio")
        else:
            screen._on_saved(str(tmp_path / "a.pdf"))
    finally:
        win.close()
        win.deleteLater()
        _flush()
