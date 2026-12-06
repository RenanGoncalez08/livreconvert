"""Bug 006 (seção 2): campo inteiro com "1e999"/"inf" gerava OverflowError -> HTTP 500."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from livreconvert.api.app import create_app

from ..conftest import make_image, make_pdf

CASES = [
    ("/api/pdf/rotate", "file", "angle", "pdf"),
    ("/api/pdf/page-numbers", "file", "start", "pdf"),
    ("/api/pdf/to-images", "file", "dpi", "pdf"),
    ("/api/images/to-pdf", "files", "margin", "img"),
    ("/api/image/convert", "files", "quality", "img"),
    ("/api/image/compress", "files", "quality", "img"),
    ("/api/image/resize", "files", "width", "img"),
    ("/api/image/resize", "files", "height", "img"),
]


@pytest.mark.regression
@pytest.mark.parametrize("value", ["1e999", "-1e999", "inf", "-inf", "nan"])
@pytest.mark.parametrize(("url", "field", "name", "kind"), CASES)
def test_integer_field_non_finite_is_400(url, field, name, kind, value):
    client = TestClient(create_app())
    data = make_pdf(2) if kind == "pdf" else make_image("PNG")
    r = client.post(url, data={name: value}, files=[(field, ("a.bin", data, "x"))])
    assert r.status_code == 400, r.text
    assert "error" in r.json()
