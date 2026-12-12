"""Bug 105: SaveJob guardava os bytes do resultado (ate 100 MB) depois de gravar, e a lista global
de tarefas vivas retinha ate 32 deles."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from livreconvert.gui.worker import SaveJob

pytestmark = pytest.mark.regression


def test_savejob_releases_data_after_run(tmp_path):
    out = tmp_path / "x.bin"
    job = SaveJob(out, b"abc")
    job.run()
    assert out.read_bytes() == b"abc"
    assert job.data == b""


def test_savejob_releases_data_after_failure(tmp_path):
    job = SaveJob(tmp_path / "nao" / "existe" / "x.bin", b"abc")
    job.run()
    assert job.data == b""
