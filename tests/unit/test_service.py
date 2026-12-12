"""Testes da camada compartilhada `livreconvert.service` (sem HTTP, sem Qt)."""

from __future__ import annotations

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from livreconvert import service
from livreconvert.api.app import create_app
from livreconvert.api.catalog import build_catalog
from livreconvert.core.errors import (
    DependencyMissingError,
    InvalidInputError,
    LivreConvertError,
)
from livreconvert.service import FileResult, InfoResult, run_tool
from tests.conftest import make_image, make_pdf

try:
    from livreconvert.tools.office import libreoffice_available

    HAS_LO = libreoffice_available()
except Exception:  # noqa: BLE001
    HAS_LO = False


def _zip_names(data: bytes) -> list[str]:
    return zipfile.ZipFile(io.BytesIO(data)).namelist()


def test_registry_covers_whole_catalog():
    assert set(service.tool_ids()) == {t["id"] for t in build_catalog()}


# ---------- cada ferramenta ----------


def test_pdf_merge(pdf3):
    r = run_tool("pdf-merge", [("a.pdf", pdf3), ("b.pdf", pdf3)])
    assert (r.filename, r.media_type) == ("merged.pdf", "application/pdf")
    assert r.data.startswith(b"%PDF")


def test_pdf_split_each_and_ranges(pdf3):
    r = run_tool("pdf-split", [("doc.pdf", pdf3)])
    assert r.filename == "doc_paginas.zip" and r.media_type == "application/zip"
    assert len(_zip_names(r.data)) == 3
    r = run_tool("pdf-split", [("doc.pdf", pdf3)], {"mode": "ranges", "ranges": "1-2,3"})
    assert len(_zip_names(r.data)) == 2


@pytest.mark.parametrize(
    ("tool", "params", "suffix"),
    [
        ("pdf-extract", {"pages": "1-2"}, "extraido"),
        ("pdf-delete", {"pages": "1"}, "sem_paginas"),
        ("pdf-rotate", {"angle": "180"}, "girado"),
        ("pdf-reorder", {"order": "3,1,2"}, "reordenado"),
        ("pdf-compress", {"level": "low"}, "comprimido"),
        ("pdf-repair", {}, "reparado"),
        ("pdf-protect", {"password": "segredo"}, "protegido"),
        ("pdf-watermark", {"text": "X"}, "marca_dagua"),
        ("pdf-page-numbers", {}, "numerado"),
    ],
)
def test_single_pdf_tools(pdf3, tool, params, suffix):
    r = run_tool(tool, [("meu doc.pdf", pdf3)], params)
    assert isinstance(r, FileResult)
    assert r.filename == f"meu doc_{suffix}.pdf"
    assert r.media_type == "application/pdf"
    assert r.data.startswith(b"%PDF")


def test_pdf_unlock_roundtrip(pdf3):
    locked = run_tool("pdf-protect", [("a.pdf", pdf3)], {"password": "pw"})
    r = run_tool("pdf-unlock", [("a.pdf", locked.data)], {"password": "pw"})
    assert r.filename == "a_desbloqueado.pdf"


def test_pdf_info(pdf3):
    r = run_tool("pdf-info", [("a.pdf", pdf3)])
    assert isinstance(r, InfoResult)
    assert r.info["pages"] == 3


def test_pdf_to_images_zip_and_single(pdf3):
    r = run_tool("pdf-to-images", [("a.pdf", pdf3)], {"fmt": "jpg", "dpi": 50})
    assert r.filename == "a_imagens.zip" and len(_zip_names(r.data)) == 3
    r = run_tool("pdf-to-images", [("a.pdf", make_pdf(1))], {"dpi": "50"})
    assert r.filename.startswith("a_") and r.filename.endswith(".png")
    assert r.media_type == "image/png"


def test_pdf_to_text(pdf3):
    r = run_tool("pdf-to-text", [("a.pdf", pdf3)])
    assert r.filename == "a.txt" and r.media_type == "text/plain; charset=utf-8"
    assert "Página 1" in r.data.decode("utf-8")


def test_images_to_pdf(png):
    r = run_tool("images-to-pdf", [("foto.png", png)])
    assert r.filename == "foto.pdf"
    r = run_tool("images-to-pdf", [("a.png", png), ("b.png", png)], {"page_size": "A4"})
    assert r.filename == "imagens.pdf"


def test_image_convert_single_and_batch(png):
    r = run_tool("image-convert", [("a.png", png)], {"target_fmt": "jpg", "quality": 80})
    assert r.filename == "a.jpg" and r.media_type == "image/jpeg"
    r = run_tool("image-convert", [("a.png", png), ("a.png", png)], {"target_fmt": "webp"})
    assert r.filename == "imagens_convertidas.zip"
    assert sorted(_zip_names(r.data)) == ["a.webp", "a_2.webp"]


def test_image_resize_compress_rotate(png, jpg):
    r = run_tool("image-resize", [("a.png", png)], {"width": 100, "keep_aspect": True})
    assert r.filename == "a_redimensionado.png"
    r = run_tool("image-resize", [("a.png", png)], {"percent": 50.0})
    assert r.filename == "a_redimensionado.png"
    r = run_tool("image-compress", [("a.jpg", jpg), ("b.jpg", jpg)])
    assert r.filename == "imagens_comprimidas.zip"
    r = run_tool("image-rotate", [("a.jpg", jpg)], {"angle": 90})
    assert r.filename == "a_girado.jpg"


@pytest.mark.skipif(not HAS_LO, reason="LibreOffice não instalado")
def test_office_tools():  # pragma: no cover - depende do LibreOffice
    r = run_tool("office-to-pdf", [("a.txt", b"ola")])
    assert r.filename == "a.pdf"
    r = run_tool("pdf-to-docx", [("a.pdf", make_pdf(1))])
    assert r.filename == "a.docx"


# ---------- erros ----------


def test_unknown_tool():
    with pytest.raises(InvalidInputError):
        run_tool("nao-existe", [("a.pdf", b"x")])


def test_no_files_and_empty_file(pdf3):
    with pytest.raises(InvalidInputError, match="Nenhum arquivo"):
        run_tool("pdf-repair", [])
    with pytest.raises(InvalidInputError, match="'a' está vazio"):
        run_tool("pdf-repair", [("a.pdf", b"")])


def test_limits(monkeypatch, pdf3):
    monkeypatch.setenv("LIVRECONVERT_MAX_FILES", "1")
    with pytest.raises(LivreConvertError, match="Máximo de 1 arquivos") as e:
        run_tool("pdf-merge", [("a.pdf", pdf3), ("b.pdf", pdf3)])
    assert e.value.http_status == 413
    monkeypatch.setenv("LIVRECONVERT_MAX_FILES", "50")
    monkeypatch.setenv("LIVRECONVERT_MAX_MB", "0.001")
    with pytest.raises(LivreConvertError, match="excedem o limite") as e:
        run_tool("pdf-repair", [("a.pdf", pdf3 * 5)])
    assert e.value.http_status == 413


def test_single_file_tool_rejects_many(pdf3):
    with pytest.raises(InvalidInputError):
        run_tool("pdf-repair", [("a.pdf", pdf3), ("b.pdf", pdf3)])


def test_required_params():
    pdf = make_pdf(1)
    with pytest.raises(InvalidInputError, match="senha"):
        run_tool("pdf-protect", [("a.pdf", pdf)], {"password": "  "})
    with pytest.raises(InvalidInputError, match="marca d'água"):
        run_tool("pdf-watermark", [("a.pdf", pdf)], {"text": None})


def test_corrupt_pdf_is_library_error_free():
    with pytest.raises(LivreConvertError):
        run_tool("pdf-repair", [("a.pdf", b"nao e um pdf")])


def test_unexpected_exception_is_wrapped(monkeypatch, pdf3):
    def boom(_):
        raise RuntimeError("segredo interno")

    monkeypatch.setattr(service.pdf_optimize, "repair_pdf", boom)
    with pytest.raises(LivreConvertError, match="Erro interno") as e:
        run_tool("pdf-repair", [("a.pdf", pdf3)])
    assert "segredo" not in str(e.value)


def test_libreoffice_missing(monkeypatch, pdf3):
    monkeypatch.setattr(service, "libreoffice_available", lambda: False)
    with pytest.raises(DependencyMissingError):
        run_tool("pdf-to-docx", [("a.pdf", pdf3)])
    with pytest.raises(DependencyMissingError):
        run_tool("office-to-pdf", [("a.txt", b"x")])


# ---------- parâmetros tipados ----------


@pytest.mark.parametrize("value", [True, "true", "1", "sim", 1])
def test_bool_param_true(value):
    assert service.p_bool(value, False) is True


@pytest.mark.parametrize("value", [False, "false", "0", "não", 0])
def test_bool_param_false(value):
    assert service.p_bool(value, True) is False


def test_bool_defaults_and_invalid():
    assert service.p_bool(None, True) is True
    assert service.p_bool("", False) is False
    with pytest.raises(InvalidInputError):
        service.p_bool("talvez", True)


def test_int_and_float_params():
    assert service.p_int(90, 1, "x") == 90
    assert service.p_int(2.9, 1, "x") == 2
    assert service.p_int("45", 1, "x") == 45
    assert service.p_int(None, 7, "x") == 7
    assert service.p_float(0.5, 1, "x") == 0.5
    for bad in ("abc", "inf", "nan"):
        with pytest.raises(InvalidInputError):
            service.p_int(bad, 1, "x")
    with pytest.raises(InvalidInputError):
        service.p_float("abc", 1, "x")


def test_typed_checkbox_changes_resize_result():
    img = make_image(size=(200, 100))
    from PIL import Image

    def dims(keep):
        r = run_tool("image-resize", [("a.png", img)], {"width": 100, "keep_aspect": keep})
        return Image.open(io.BytesIO(r.data)).size

    assert dims(True) == (100, 50)
    assert dims(False) == (100, 100)


def test_typed_bool_protect_flags(pdf3):
    from pypdf import PdfReader

    r = run_tool(
        "pdf-protect",
        [("a.pdf", pdf3)],
        {"password": "p", "allow_print": False, "allow_copy": True},
    )
    reader = PdfReader(io.BytesIO(r.data))
    assert reader.is_encrypted


def test_blank_params_use_defaults(pdf3):
    r = run_tool("pdf-rotate", [("a.pdf", pdf3)], {"angle": "", "pages": None})
    assert r.filename == "a_girado.pdf"


# ---------- equivalência com a API HTTP ----------


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app())


def test_http_equivalence_file_and_zip(client, pdf3, png):
    cases = [
        ("pdf-rotate", "/api/pdf/rotate", "file", [("x.pdf", pdf3)], {"angle": "270"}),
        ("pdf-split", "/api/pdf/split", "file", [("x.pdf", pdf3)], {}),
        ("pdf-to-text", "/api/pdf/to-text", "file", [("x.pdf", pdf3)], {}),
        ("image-compress", "/api/image/compress", "files", [("x.png", png), ("y.png", png)], {}),
        ("image-convert", "/api/image/convert", "files", [("x.png", png)], {"target_fmt": "jpg"}),
    ]
    for tool_id, url, field, files, params in cases:
        resp = client.post(
            url,
            files=[(field, (n, d)) for n, d in files],
            data=params,
        )
        assert resp.status_code == 200, resp.text
        res = run_tool(tool_id, files, params)
        assert resp.headers["content-type"].split(";")[0] == res.media_type.split(";")[0]
        assert res.filename in resp.headers["content-disposition"]
        if res.media_type != "application/zip":
            assert resp.content == res.data
        else:
            assert sorted(_zip_names(resp.content)) == sorted(_zip_names(res.data))


def test_http_equivalence_info_and_errors(client, pdf3):
    resp = client.post("/api/pdf/info", files={"file": ("x.pdf", pdf3)})
    assert resp.json() == json.loads(json.dumps(run_tool("pdf-info", [("x.pdf", pdf3)]).info))
    resp = client.post("/api/pdf/protect", files={"file": ("x.pdf", pdf3)})
    with pytest.raises(InvalidInputError) as e:
        run_tool("pdf-protect", [("x.pdf", pdf3)])
    assert resp.status_code == e.value.http_status
    assert json.loads(resp.content)["error"] == str(e.value)
