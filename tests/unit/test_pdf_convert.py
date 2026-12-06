"""Testes de tools/pdf_convert.py."""

from __future__ import annotations

import io

import pypdf
import pytest
from PIL import Image

from livreconvert.core.errors import InvalidInputError
from livreconvert.tools.pdf_convert import images_to_pdf, pdf_to_images, pdf_to_text

A4_PT = (595.2755905511812, 841.8897637795276)
LETTER_PT = (612.0, 792.0)


def _open_image(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img.load()
    return img


# --- pdf_to_images -----------------------------------------------------------------------------


def test_pdf_to_images_all_pages_png(pdf3: bytes) -> None:
    out = pdf_to_images(pdf3, fmt="png", dpi=150)
    assert [name for name, _ in out] == ["page_001.png", "page_002.png", "page_003.png"]
    expected_width = 595 * 150 / 72
    for _, content in out:
        img = _open_image(content)
        assert img.format == "PNG"
        assert abs(img.width - expected_width) <= 2


def test_pdf_to_images_spec_uses_real_page_number(pdf3: bytes) -> None:
    out = pdf_to_images(pdf3, spec="2")
    assert len(out) == 1
    name, content = out[0]
    assert name == "page_002.png"
    assert _open_image(content).format == "PNG"


def test_pdf_to_images_jpg_format(pdf3: bytes) -> None:
    out = pdf_to_images(pdf3, fmt="JPG", dpi=72, spec="1")
    name, content = out[0]
    assert name == "page_001.jpg"
    img = _open_image(content)
    assert img.format == "JPEG"
    assert img.mode == "RGB"


def test_pdf_to_images_jpeg_alias(pdf3: bytes) -> None:
    out = pdf_to_images(pdf3, fmt="jpeg", dpi=72, spec="3")
    assert out[0][0] == "page_003.jpg"
    assert _open_image(out[0][1]).format == "JPEG"


@pytest.mark.parametrize("fmt", ["gif", "", "pdf"])
def test_pdf_to_images_invalid_fmt(pdf3: bytes, fmt: str) -> None:
    with pytest.raises(InvalidInputError):
        pdf_to_images(pdf3, fmt=fmt)


@pytest.mark.parametrize("dpi", [35, 601, 0, -10, "150", True])
def test_pdf_to_images_invalid_dpi(pdf3: bytes, dpi) -> None:
    with pytest.raises(InvalidInputError):
        pdf_to_images(pdf3, dpi=dpi)


@pytest.mark.parametrize("spec", ["9", "0", "abc", "3-1"])
def test_pdf_to_images_invalid_spec(pdf3: bytes, spec: str) -> None:
    with pytest.raises(InvalidInputError):
        pdf_to_images(pdf3, spec=spec)


def test_pdf_to_images_garbage_raises_invalid_input() -> None:
    with pytest.raises(InvalidInputError):
        pdf_to_images(b"isto nao e um pdf")


def test_pdf_to_images_empty_raises_invalid_input() -> None:
    with pytest.raises(InvalidInputError):
        pdf_to_images(b"")


# --- images_to_pdf -----------------------------------------------------------------------------


def test_images_to_pdf_two_images_two_pages(png: bytes, jpg: bytes) -> None:
    pdf = images_to_pdf([png, jpg])
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) == 2


def test_images_to_pdf_fit_page_matches_image_size(png: bytes) -> None:
    pdf = images_to_pdf([png], page_size="fit", margin=0)
    box = pypdf.PdfReader(io.BytesIO(pdf)).pages[0].mediabox
    assert float(box.width) == pytest.approx(320)
    assert float(box.height) == pytest.approx(200)


def test_images_to_pdf_fit_margin_adds_to_page(png: bytes) -> None:
    pdf = images_to_pdf([png], page_size="fit", margin=10)
    box = pypdf.PdfReader(io.BytesIO(pdf)).pages[0].mediabox
    assert float(box.width) == pytest.approx(340)
    assert float(box.height) == pytest.approx(220)


def test_images_to_pdf_rgba_image(image_factory) -> None:
    rgba = image_factory("PNG", mode="RGBA")
    pdf = images_to_pdf([rgba])
    assert len(pypdf.PdfReader(io.BytesIO(pdf)).pages) == 1


def test_images_to_pdf_palette_with_transparency() -> None:
    img = Image.new("P", (40, 30))
    img.info["transparency"] = 0
    buf = io.BytesIO()
    img.save(buf, format="PNG", transparency=0)
    pdf = images_to_pdf([buf.getvalue()])
    assert len(pypdf.PdfReader(io.BytesIO(pdf)).pages) == 1


def test_images_to_pdf_cmyk_image() -> None:
    buf = io.BytesIO()
    Image.new("CMYK", (30, 30), (0, 255, 0, 0)).save(buf, format="JPEG")
    pdf = images_to_pdf([buf.getvalue()])
    assert len(pypdf.PdfReader(io.BytesIO(pdf)).pages) == 1


def test_images_to_pdf_a4_mediabox(image_factory) -> None:
    portrait = image_factory("PNG", size=(200, 300))
    pdf = images_to_pdf([portrait], page_size="A4", margin=20)
    box = pypdf.PdfReader(io.BytesIO(pdf)).pages[0].mediabox
    assert float(box.width) == pytest.approx(A4_PT[0], abs=0.5)
    assert float(box.height) == pytest.approx(A4_PT[1], abs=0.5)


def test_images_to_pdf_letter_case_insensitive(image_factory) -> None:
    portrait = image_factory("PNG", size=(200, 300))
    pdf = images_to_pdf([portrait], page_size="LETTER")
    box = pypdf.PdfReader(io.BytesIO(pdf)).pages[0].mediabox
    assert float(box.width) == pytest.approx(LETTER_PT[0], abs=0.5)
    assert float(box.height) == pytest.approx(LETTER_PT[1], abs=0.5)


def test_images_to_pdf_wide_image_gets_landscape_page(image_factory) -> None:
    wide = image_factory("PNG", size=(800, 200))
    pdf = images_to_pdf([wide], page_size="A4")
    box = pypdf.PdfReader(io.BytesIO(pdf)).pages[0].mediabox
    assert float(box.width) == pytest.approx(A4_PT[1], abs=0.5)
    assert float(box.height) == pytest.approx(A4_PT[0], abs=0.5)


def test_images_to_pdf_tall_image_gets_portrait_page(image_factory) -> None:
    tall = image_factory("PNG", size=(200, 800))
    pdf = images_to_pdf([tall], page_size="A4")
    box = pypdf.PdfReader(io.BytesIO(pdf)).pages[0].mediabox
    assert float(box.width) == pytest.approx(A4_PT[0], abs=0.5)
    assert float(box.height) == pytest.approx(A4_PT[1], abs=0.5)


def test_images_to_pdf_empty_list_raises() -> None:
    with pytest.raises(InvalidInputError):
        images_to_pdf([])


def test_images_to_pdf_invalid_image_bytes_raises(png: bytes) -> None:
    with pytest.raises(InvalidInputError, match="2"):
        images_to_pdf([png, b"nao sou imagem"])


@pytest.mark.parametrize("page_size", ["B5", ""])
def test_images_to_pdf_invalid_page_size(png: bytes, page_size: str) -> None:
    with pytest.raises(InvalidInputError):
        images_to_pdf([png], page_size=page_size)


@pytest.mark.parametrize("margin", [-1, 201])
def test_images_to_pdf_invalid_margin(png: bytes, margin: int) -> None:
    with pytest.raises(InvalidInputError):
        images_to_pdf([png], margin=margin)


# --- pdf_to_text -------------------------------------------------------------------------------


def test_pdf_to_text_contains_all_pages(pdf3: bytes) -> None:
    text = pdf_to_text(pdf3)
    assert "Página 1" in text
    assert "Página 3" in text
    assert text.count("\f") == 2


def test_pdf_to_text_garbage_raises_invalid_input() -> None:
    with pytest.raises(InvalidInputError):
        pdf_to_text(b"nada de pdf aqui")
