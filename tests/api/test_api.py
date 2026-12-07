"""Testes HTTP da API (TestClient)."""

from __future__ import annotations

import io
import re
import zipfile
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from livreconvert.api import app as app_module
from livreconvert.api.app import create_app

from ..conftest import make_image, make_pdf


@pytest.fixture
def client():
    return TestClient(create_app())


def pdf_file(name="relatorio.pdf", pages=3):
    return (name, make_pdf(pages), "application/pdf")


def npages(data: bytes) -> int:
    return len(PdfReader(io.BytesIO(data)).pages)


def disp(r) -> tuple[str, str]:
    h = r.headers["content-disposition"]
    ascii_name = re.search(r'filename="([^"]*)"', h).group(1)
    utf = unquote(re.search(r"filename\*=UTF-8''([^;]+)", h).group(1))
    return ascii_name, utf


def zip_names(r) -> list[str]:
    return zipfile.ZipFile(io.BytesIO(r.content)).namelist()


# ---------- meta ----------


def test_health(client):
    j = client.get("/api/health").json()
    assert j["status"] == "ok" and j["version"] == "0.1.1" and isinstance(j["libreoffice"], bool)


def test_static_index_and_security_headers(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"
    csp = r.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert "content-security-policy" in client.get("/api/health").headers


def test_tools_catalog_schema(client):
    tools = client.get("/api/tools").json()
    routes = {r.path: r for r in client.app.routes if hasattr(r, "methods") and "POST" in r.methods}
    ids = set()
    for t in tools:
        assert t["id"] not in ids
        ids.add(t["id"])
        assert t["group"] in {"pdf", "convert", "image", "security"}
        assert t["file_field"] in {"file", "files"}
        assert t["multiple"] == (t["file_field"] == "files")
        assert t["accept"] and t["name"] and t["description"] and t["icon"]
        assert t["requires"] in (None, "libreoffice")
        assert t["endpoint"] in routes
        params = {p.name for p in routes[t["endpoint"]].dependant.body_params}
        assert t["file_field"] in params
        for o in t["options"]:
            assert o["name"] in params
            assert o["type"] in {"select", "text", "password", "number", "checkbox", "color"}
            if o["type"] == "select":
                assert o["default"] in {c["value"] for c in o["choices"]}
    for ep in routes:
        if ep.startswith("/api/"):
            assert any(t["endpoint"] == ep for t in tools), ep
    lo = {t["id"] for t in tools if t["requires"]}
    assert lo == {"pdf-to-docx", "office-to-pdf"}


# ---------- PDF ----------


def test_merge(client):
    r = client.post(
        "/api/pdf/merge", files=[("files", pdf_file("a.pdf", 2)), ("files", pdf_file("b.pdf", 3))]
    )
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert disp(r)[1] == "merged.pdf" and npages(r.content) == 5


def test_split_each_zip(client):
    r = client.post("/api/pdf/split", files={"file": pdf_file()})
    assert r.headers["content-type"] == "application/zip"
    assert disp(r)[1] == "relatorio_paginas.zip" and len(zip_names(r)) == 3


def test_split_ranges(client):
    r = client.post(
        "/api/pdf/split", files={"file": pdf_file()}, data={"mode": "ranges", "ranges": "1-2,3"}
    )
    assert len(zip_names(r)) == 2


def test_extract_delete_rotate_reorder(client):
    f = {"file": pdf_file()}
    r = client.post("/api/pdf/extract", files=f, data={"pages": "1-2"})
    assert npages(r.content) == 2 and disp(r)[1] == "relatorio_extraido.pdf"
    r = client.post("/api/pdf/delete", files=f, data={"pages": "1"})
    assert npages(r.content) == 2
    r = client.post("/api/pdf/rotate", files=f, data={"angle": "90"})
    assert PdfReader(io.BytesIO(r.content)).pages[0].rotation == 90
    r = client.post("/api/pdf/rotate", files=f)  # padrão
    assert r.status_code == 200
    r = client.post("/api/pdf/reorder", files=f, data={"order": "3,1,2"})
    assert npages(r.content) == 3


def test_compress_repair(client):
    r = client.post("/api/pdf/compress", files={"file": pdf_file()}, data={"level": "high"})
    assert r.status_code == 200 and disp(r)[1] == "relatorio_comprimido.pdf"
    r = client.post("/api/pdf/repair", files={"file": pdf_file()})
    assert npages(r.content) == 3


def test_protect_unlock_roundtrip(client):
    r = client.post(
        "/api/pdf/protect",
        files={"file": pdf_file()},
        data={"password": "abc", "allow_copy": "true"},
    )
    assert r.status_code == 200
    enc = r.content
    assert PdfReader(io.BytesIO(enc)).is_encrypted
    bad = client.post("/api/pdf/unlock", files={"file": ("x.pdf", enc)}, data={"password": "no"})
    assert bad.status_code == 401 and "error" in bad.json()
    ok = client.post("/api/pdf/unlock", files={"file": ("x.pdf", enc)}, data={"password": "abc"})
    assert ok.status_code == 200 and npages(ok.content) == 3
    info = client.post("/api/pdf/info", files={"file": ("x.pdf", enc)}, data={"password": "abc"})
    assert info.json()["pages"] == 3


def test_protect_requires_password(client):
    r = client.post("/api/pdf/protect", files={"file": pdf_file()})
    assert r.status_code == 400


def test_watermark_and_numbers(client):
    r = client.post(
        "/api/pdf/watermark",
        files={"file": pdf_file()},
        data={"text": "Confidencial", "opacity": "0.5"},
    )
    assert r.status_code == 200 and npages(r.content) == 3
    assert client.post("/api/pdf/watermark", files={"file": pdf_file()}).status_code == 400
    r = client.post(
        "/api/pdf/page-numbers",
        files={"file": pdf_file()},
        data={"fmt": "{n}/{total}", "start": ""},
    )
    assert (
        r.status_code == 200 and "3/3" in PdfReader(io.BytesIO(r.content)).pages[2].extract_text()
    )


def test_to_images(client):
    r = client.post("/api/pdf/to-images", files={"file": pdf_file()}, data={"dpi": "50"})
    assert r.headers["content-type"] == "application/zip" and len(zip_names(r)) == 3
    r = client.post(
        "/api/pdf/to-images",
        files={"file": pdf_file()},
        data={"pages": "2", "fmt": "jpg", "dpi": "50"},
    )
    assert r.headers["content-type"] == "image/jpeg" and disp(r)[1].endswith(".jpg")


def test_to_text(client):
    r = client.post("/api/pdf/to-text", files={"file": pdf_file()})
    assert r.headers["content-type"].startswith("text/plain")
    assert disp(r)[1] == "relatorio.txt" and "Página 1" in r.content.decode("utf-8")


def test_info_json_no_disposition(client):
    r = client.post("/api/pdf/info", files={"file": pdf_file()})
    assert r.headers["content-type"].startswith("application/json")
    assert "content-disposition" not in r.headers and r.json()["pages"] == 3


# ---------- imagens ----------


def test_images_to_pdf(client):
    r = client.post(
        "/api/images/to-pdf",
        files=[("files", ("a.png", make_image("PNG"))), ("files", ("b.jpg", make_image("JPEG")))],
        data={"page_size": "A4"},
    )
    assert npages(r.content) == 2 and disp(r)[1] == "imagens.pdf"


def test_image_ops_single_and_zip(client):
    png = make_image("PNG")
    r = client.post(
        "/api/image/convert", files=[("files", ("foto.png", png))], data={"target_fmt": "jpg"}
    )
    assert r.headers["content-type"] == "image/jpeg" and disp(r)[1] == "foto.jpg"
    r = client.post(
        "/api/image/resize",
        files=[("files", ("foto.png", png))],
        data={"percent": "50", "width": ""},
    )
    assert r.headers["content-type"] == "image/png" and disp(r)[1] == "foto_redimensionado.png"
    r = client.post(
        "/api/image/compress", files=[("files", ("foto.png", png))], data={"quality": "50"}
    )
    assert r.status_code == 200
    r = client.post(
        "/api/image/rotate",
        files=[("files", ("a.png", png)), ("files", ("a.png", png))],
        data={"angle": "90"},
    )
    assert r.headers["content-type"] == "application/zip"
    assert len(set(zip_names(r))) == 2


def test_resize_bad_number(client):
    r = client.post(
        "/api/image/resize", files=[("files", ("a.png", make_image()))], data={"width": "abc"}
    )
    assert r.status_code == 400


# ---------- Office ----------


def test_libreoffice_missing_501(client, monkeypatch):
    monkeypatch.setattr(app_module, "libreoffice_available", lambda: False)
    r = client.post("/api/office/to-pdf", files=[("files", ("a.docx", b"x"))])
    assert r.status_code == 501 and "LibreOffice" in r.json()["error"]
    r = client.post("/api/pdf/to-docx", files={"file": pdf_file()})
    assert r.status_code == 501
    assert client.get("/api/health").json()["libreoffice"] is False


# ---------- erros ----------


def test_garbage_400(client):
    r = client.post("/api/pdf/compress", files={"file": ("x.pdf", b"isto nao e pdf")})
    assert r.status_code == 400 and isinstance(r.json()["error"], str)
    r = client.post("/api/image/rotate", files=[("files", ("x.png", b"lixo"))])
    assert r.status_code == 400


def test_empty_file_400(client):
    assert client.post("/api/pdf/repair", files={"file": ("x.pdf", b"")}).status_code == 400


def test_missing_file_400(client):
    r = client.post("/api/pdf/compress")
    assert r.status_code == 400 and "arquivo" in r.json()["error"].lower()
    assert client.post("/api/pdf/merge", data={"x": "1"}).status_code == 400


def test_oversize_413(client, monkeypatch):
    monkeypatch.setenv("LIVRECONVERT_MAX_MB", "0.001")
    r = client.post("/api/pdf/compress", files={"file": pdf_file(pages=30)})
    assert r.status_code == 413 and "limite" in r.json()["error"]
    # Content-Length muito acima do limite: rejeitado antes de processar
    r = client.post("/api/pdf/compress", files={"file": ("a.pdf", b"0" * (3 * 1024 * 1024))})
    assert r.status_code == 413


def test_too_many_files_413(client, monkeypatch):
    monkeypatch.setenv("LIVRECONVERT_MAX_FILES", "2")
    files = [("files", pdf_file(f"{i}.pdf", 1)) for i in range(3)]
    assert client.post("/api/pdf/merge", files=files).status_code == 413


def test_unknown_exception_500(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("segredo interno")

    monkeypatch.setattr(app_module.pdf_optimize, "repair_pdf", boom)
    c = TestClient(create_app(), raise_server_exceptions=False)
    r = c.post("/api/pdf/repair", files={"file": pdf_file()})
    assert r.status_code == 500
    assert r.json() == {"error": "Erro interno ao processar o arquivo."}


def test_unknown_route_json_404(client):
    r = client.get("/api/nao-existe")
    assert r.status_code == 404 and "error" in r.json()


# ---------- nomes ----------


def test_unicode_filename_header(client):
    r = client.post("/api/pdf/compress", files={"file": ("relatório açaí.pdf", make_pdf(1))})
    ascii_name, utf = disp(r)
    assert utf == "relatório açaí_comprimido.pdf"
    assert ascii_name.isascii() and ascii_name.endswith("_comprimido.pdf")
    assert "relatorio" in ascii_name


def test_path_traversal_name_sanitized(client):
    r = client.post("/api/pdf/compress", files={"file": ("../../etc/passwd.pdf", make_pdf(1))})
    assert disp(r)[1] == "passwd_comprimido.pdf"


def test_safe_stem():
    assert app_module.safe_stem("C:\\x\\y\\doc.final.pdf") == "doc.final"
    assert app_module.safe_stem("") == "arquivo"
    assert app_module.safe_stem(None) == "arquivo"
    assert app_module.safe_stem("a\0b\x1f.pdf") == "ab"
