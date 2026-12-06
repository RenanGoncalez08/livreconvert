"""Testes da CLI."""

from __future__ import annotations

import io

from pypdf import PdfReader

from livreconvert.cli import build_parser, main

from ..conftest import make_image, make_pdf


def _pdf(tmp_path, name="a.pdf", pages=3):
    p = tmp_path / name
    p.write_bytes(make_pdf(pages))
    return p


def _n(path):
    return len(PdfReader(io.BytesIO(path.read_bytes())).pages)


def test_merge(tmp_path):
    out = tmp_path / "o.pdf"
    assert (
        main(
            ["merge", str(_pdf(tmp_path, "a.pdf", 2)), str(_pdf(tmp_path, "b.pdf")), "-o", str(out)]
        )
        == 0
    )
    assert _n(out) == 5


def test_split(tmp_path):
    d = tmp_path / "out"
    assert main(["split", str(_pdf(tmp_path)), "-o", str(d)]) == 0
    assert len(list(d.glob("*.pdf"))) == 3


def test_compress_rotate_protect_unlock(tmp_path):
    src = str(_pdf(tmp_path))
    assert main(["compress", src, "-l", "high"]) == 0
    assert (tmp_path / "a_comprimido.pdf").exists()
    assert main(["rotate", src, "-a", "180", "-o", str(tmp_path / "r.pdf")]) == 0
    assert PdfReader(str(tmp_path / "r.pdf")).pages[0].rotation == 180
    enc = tmp_path / "e.pdf"
    assert main(["protect", src, "-p", "pw", "-o", str(enc)]) == 0
    assert PdfReader(str(enc)).is_encrypted
    dec = tmp_path / "d.pdf"
    assert main(["unlock", str(enc), "-p", "pw", "-o", str(dec)]) == 0
    assert _n(dec) == 3


def test_watermark_numbers_text(tmp_path):
    src = str(_pdf(tmp_path))
    assert main(["watermark", src, "-t", "X", "-o", str(tmp_path / "w.pdf")]) == 0
    assert main(["page-numbers", src, "-o", str(tmp_path / "n.pdf")]) == 0
    assert main(["to-text", src, "-o", str(tmp_path / "t.txt")]) == 0
    assert "Página 1" in (tmp_path / "t.txt").read_text(encoding="utf-8")


def test_images(tmp_path):
    src = str(_pdf(tmp_path))
    d = tmp_path / "imgs"
    assert main(["to-images", src, "--dpi", "50", "-o", str(d)]) == 0
    assert len(list(d.glob("*.png"))) == 3
    img = tmp_path / "i.png"
    img.write_bytes(make_image("PNG"))
    assert main(["convert-image", str(img), "-f", "jpg"]) == 0
    assert (tmp_path / "i.jpg").exists()
    out = tmp_path / "i.pdf"
    assert main(["images-to-pdf", str(img), str(tmp_path / "i.jpg"), "-o", str(out)]) == 0
    assert _n(out) == 2


def test_errors_exit_1(tmp_path, capsys):
    assert main(["compress", str(tmp_path / "nao_existe.pdf")]) == 1
    assert "Erro" in capsys.readouterr().err
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"lixo")
    assert main(["compress", str(bad)]) == 1
    assert capsys.readouterr().err.startswith("Erro")


def test_office_without_libreoffice(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("livreconvert.tools.office.find_soffice", lambda: None)
    f = tmp_path / "a.docx"
    f.write_bytes(b"x")
    assert main(["office-to-pdf", str(f)]) == 1
    assert "LibreOffice" in capsys.readouterr().err


def test_serve_defaults():
    a = build_parser().parse_args(["serve"])
    assert a.host == "127.0.0.1" and a.port == 8000
