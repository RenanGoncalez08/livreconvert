"""Testes de tools/pdf_optimize.py."""

from __future__ import annotations

import io
import random

import pikepdf
import pytest
from PIL import Image
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from livreconvert.core.errors import InvalidInputError, PasswordError
from livreconvert.tools.pdf_optimize import compress_pdf, repair_pdf
from tests.conftest import make_pdf


def pdf_with_noise_image(mode: str = "RGB", size: int = 1800) -> bytes:
    rnd = random.Random(1)
    img = Image.frombytes(
        mode, (size, size), bytes(rnd.getrandbits(8) for _ in range(size * size * len(mode)))
    )
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawString(72, 800, "Texto com imagem")
    c.drawImage(ImageReader(img), 50, 100, width=500, height=500)
    c.showPage()
    c.drawString(72, 800, "Segunda página")
    c.showPage()
    c.save()
    return buf.getvalue()


def text_of(data: bytes) -> str:
    return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)


@pytest.fixture(scope="module")
def noisy() -> bytes:
    return pdf_with_noise_image()


@pytest.mark.parametrize("level", ["low", "medium", "high"])
def test_compress_shrinks_image_pdf(noisy, level):
    out = compress_pdf(noisy, level)
    assert len(out) < len(noisy)
    assert len(PdfReader(io.BytesIO(out)).pages) == 2
    assert "Texto com imagem" in text_of(out) and "Segunda página" in text_of(out)


def test_compress_high_smaller_than_low(noisy):
    assert len(compress_pdf(noisy, "high")) < len(compress_pdf(noisy, "low"))


def test_compress_image_is_still_decodable_jpeg(noisy):
    out = compress_pdf(noisy, "high")
    with pikepdf.open(io.BytesIO(out)) as pdf:
        images = [o for o in pdf.objects if isinstance(o, pikepdf.Stream) and "/Width" in o]
        assert images
        assert max(int(i.Width) for i in images) <= 1200
        assert pikepdf.PdfImage(images[0]).as_pil_image().size[0] <= 1200


def test_compress_never_grows_text_only(pdf3):
    for level in ("low", "medium", "high"):
        out = compress_pdf(pdf3, level)
        assert len(out) <= len(pdf3)
        assert "Página 2" in text_of(out)


def test_compress_skips_image_with_alpha_safely():
    img = Image.new("RGBA", (400, 400), (10, 200, 30, 128))
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawImage(ImageReader(img), 50, 100, width=300, height=300, mask="auto")
    c.drawString(72, 800, "Alfa")
    c.showPage()
    c.save()
    out = compress_pdf(buf.getvalue(), "high")
    assert len(out) <= len(buf.getvalue())
    assert "Alfa" in text_of(out)


def test_compress_grayscale_image():
    out = compress_pdf(pdf_with_noise_image("L", 1500), "medium")
    assert len(PdfReader(io.BytesIO(out)).pages) == 2


def test_compress_invalid_level(pdf3):
    with pytest.raises(InvalidInputError):
        compress_pdf(pdf3, "extreme")


def test_compress_errors_on_input(pdf3):
    enc = io.BytesIO()
    with pikepdf.open(io.BytesIO(pdf3)) as pdf:
        pdf.save(enc, encryption=pikepdf.Encryption(user="u", owner="o"))
    with pytest.raises(PasswordError):
        compress_pdf(enc.getvalue())
    with pytest.raises(InvalidInputError):
        compress_pdf(b"garbage")
    with pytest.raises(InvalidInputError):
        compress_pdf(b"")


def test_repair_roundtrip(pdf3):
    out = repair_pdf(pdf3)
    assert len(PdfReader(io.BytesIO(out)).pages) == 3
    assert "Página 3" in text_of(out)


def test_repair_truncated_xref():
    data = make_pdf(2)
    broken = data.replace(b"startxref", b"startxxxx")
    out = repair_pdf(broken)
    assert len(PdfReader(io.BytesIO(out)).pages) == 2


def test_repair_errors():
    with pytest.raises(InvalidInputError):
        repair_pdf(b"garbage")
    with pytest.raises(InvalidInputError):
        repair_pdf(b"")
