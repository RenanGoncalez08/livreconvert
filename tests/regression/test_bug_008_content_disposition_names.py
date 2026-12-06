"""Bug 008 (seção 2): nomes de download com 3000 caracteres geravam cabeçalho de 6 KB, e nomes
100% não-ASCII (ex.: "日本語.pdf") geravam fallback ASCII sem nome (``filename=".txt"``)."""

from __future__ import annotations

import re
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from livreconvert.api.app import content_disposition, create_app, safe_stem

from ..conftest import make_pdf

pytestmark = pytest.mark.regression


def test_safe_stem_is_bounded():
    assert len(safe_stem("a" * 3000 + ".pdf")) <= 100


def test_ascii_fallback_keeps_a_name_for_non_ascii_filenames():
    h = content_disposition("日本語.txt")
    ascii_name = re.search(r'filename="([^"]*)"', h).group(1)
    assert ascii_name == "arquivo.txt"
    assert unquote(re.search(r"filename\*=UTF-8''(.+)$", h).group(1)) == "日本語.txt"


def test_endpoint_long_and_cjk_names():
    client = TestClient(create_app())
    for name in ("日本語.pdf", "😀.pdf", "a" * 3000 + ".pdf"):
        r = client.post("/api/pdf/to-text", files={"file": (name, make_pdf(1), "x")})
        assert r.status_code == 200
        h = r.headers["content-disposition"]
        assert len(h) < 400
        assert re.search(r'filename="[^"]*[A-Za-z0-9]+\.txt"', h), h
