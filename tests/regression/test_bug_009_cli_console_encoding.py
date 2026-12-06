"""Bug 009 (seção 2): a CLI estourava ``UnicodeEncodeError`` ao imprimir "Salvo: <caminho>" com
caracteres que o console (ex.: cp1252) não representa — depois de já ter gravado o arquivo."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from ..conftest import make_pdf

pytestmark = pytest.mark.regression


def test_cli_survives_unencodable_console(tmp_path):
    src = tmp_path / "日本語.pdf"
    src.write_bytes(make_pdf(2))
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    p = subprocess.run(
        [sys.executable, "-m", "livreconvert", "compress", str(src)],
        check=False, capture_output=True, env=env, cwd=tmp_path, timeout=120,
    )  # fmt: skip
    assert p.returncode == 0, p.stderr.decode("utf-8", "replace")
    assert b"Traceback" not in p.stderr
    assert (tmp_path / "日本語_comprimido.pdf").exists()
