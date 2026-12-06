"""Bug 007 (seção 2): o catálogo anunciava qualidade até 100, mas as ferramentas aceitam 1-95."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from livreconvert.api.app import create_app
from livreconvert.api.catalog import build_catalog

from ..conftest import make_image, make_pdf

pytestmark = pytest.mark.regression

_REQUIRED = {"pages": "1", "order": "3,1,2", "text": "X", "password": "pw"}


def _numeric_extremes():
    for t in build_catalog():
        if t["requires"]:
            continue
        for o in t["options"]:
            if o["type"] == "number":
                for key in ("min", "max"):
                    if o.get(key) is not None:
                        yield pytest.param(t, o, o[key], id=f"{t['id']}-{o['name']}-{key}")


@pytest.mark.parametrize(("tool", "opt", "value"), list(_numeric_extremes()))
def test_catalog_min_max_are_accepted_by_server(tool, opt, value):
    client = TestClient(create_app())
    if tool["accept"] == [".pdf"]:
        data, name = make_pdf(3), "a.pdf"
    else:
        data, name = make_image("PNG"), "a.png"
    form = {o["name"]: _REQUIRED[o["name"]] for o in tool["options"] if o.get("required")}
    form[opt["name"]] = str(value)
    n = 2 if tool["min_files"] > 1 else 1
    r = client.post(
        tool["endpoint"], data=form, files=[(tool["file_field"], (name, data, "x"))] * n
    )
    assert r.status_code == 200, r.text
