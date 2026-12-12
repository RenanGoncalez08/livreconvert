"""Bug 107: a régua de tamanho agenda ``_start`` com singleShot(0); se o resultado era descartado
antes do próximo ciclo de eventos (ex.: "Começar de novo" logo após o resultado), ``_start`` rodava com
a animação já destruída e levantava RuntimeError (objeto C++ deletado)."""

from __future__ import annotations

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
shiboken6 = pytest.importorskip("shiboken6")
from PySide6.QtWidgets import QApplication, QWidget

from livreconvert.gui import widgets

_APP = QApplication.instance() or QApplication([])


@pytest.mark.regression
@pytest.mark.parametrize("motion", [True, False])
def test_ruler_destroyed_before_start_does_not_raise(monkeypatch, motion):
    monkeypatch.setattr(widgets, "motion_enabled", lambda: motion)
    errors: list[BaseException] = []
    monkeypatch.setattr(sys, "excepthook", lambda _t, v, _tb: errors.append(v))
    parent = QWidget()
    ruler = widgets.Ruler(0.5, parent)
    shiboken6.delete(ruler)
    for _ in range(3):
        _APP.processEvents()
    assert errors == []
    parent.deleteLater()
    _APP.processEvents()
