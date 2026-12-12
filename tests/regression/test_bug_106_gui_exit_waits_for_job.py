"""Bug 106: ao fechar a janela com uma tarefa longa rodando, o processo ficava preso esperando o
QThreadPool global. `shutdown_pool` espera pouco e avisa que ainda ha tarefa (main usa os._exit)."""

from __future__ import annotations

import os
import threading

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QRunnable, QThreadPool

from livreconvert.gui.app import shutdown_pool

pytestmark = pytest.mark.regression


class _Block(QRunnable):
    def __init__(self, ev):
        super().__init__()
        self.ev = ev

    def run(self):
        self.ev.wait(10)


def test_shutdown_pool_reports_running_job_quickly():
    ev = threading.Event()
    job = _Block(ev)
    job.setAutoDelete(False)
    QThreadPool.globalInstance().start(job)
    try:
        assert shutdown_pool(100) is True
    finally:
        ev.set()
        QThreadPool.globalInstance().waitForDone(5000)
    assert shutdown_pool(100) is False
