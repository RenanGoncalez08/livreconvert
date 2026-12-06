"""Testes de tools/pdf_edit.py."""

from __future__ import annotations

import io

import pikepdf
import pytest
from pypdf import PdfReader

from livreconvert.core.errors import InvalidInputError, PasswordError
from livreconvert.tools.pdf_edit import add_page_numbers, add_watermark
from tests.conftest import make_pdf


def texts(data: bytes) -> list[str]:
    return [p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages]


def encrypted(data: bytes) -> bytes:
    out = io.BytesIO()
    with pikepdf.open(io.BytesIO(data)) as pdf:
        pdf.save(out, encryption=pikepdf.Encryption(user="u", owner="o"))
    return out.getvalue()


def test_watermark_selected_pages_only(pdf3):
    out = add_watermark(pdf3, "CONFIDENCIAL", angle=0, spec="2")
    t = texts(out)
    assert len(t) == 3
    assert "CONFIDENCIAL" not in t[0] and "CONFIDENCIAL" in t[1] and "CONFIDENCIAL" not in t[2]
    assert all(f"Página {i + 1}" in t[i] for i in range(3))


def test_watermark_accents_roundtrip(pdf3):
    out = add_watermark(pdf3, "Não é ação, coração", angle=0)
    assert all("Não é ação, coração" in t for t in texts(out))


def test_watermark_rotated_45_keeps_original_text(pdf3):
    out = add_watermark(pdf3, "RASCUNHO")
    assert len(PdfReader(io.BytesIO(out)).pages) == 3
    assert "Página 1" in texts(out)[0]


def _blank_pdf(size, rotate: int = 0) -> bytes:
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=size)
    if rotate:
        pdf.pages[0].Rotate = rotate
    buf = io.BytesIO()
    pdf.save(buf)
    return buf.getvalue()


def _ink_bbox(data: bytes) -> tuple[tuple[int, int], tuple[int, int, int, int]]:
    """Renderiza a 1ª página e devolve (tamanho, bbox) dos pixels não brancos."""
    import pypdfium2 as pdfium

    page = pdfium.PdfDocument(data)[0]
    img = page.render(scale=1).to_pil().convert("L").point(lambda v: 255 if v < 250 else 0)
    bbox = img.getbbox()
    assert bbox is not None
    return img.size, bbox


@pytest.mark.parametrize("rot", [0, 90, 180, 270])
@pytest.mark.parametrize("size", [(595, 842), (300, 200)])
def test_watermark_upright_and_centered_as_seen(rot, size):
    out = add_watermark(_blank_pdf(size, rot), "CENTRO", font_size=40, angle=0, opacity=1)
    (w, h), (x0, y0, x1, y1) = _ink_bbox(out)
    assert x1 - x0 > 2 * (y1 - y0)  # texto horizontal para quem vê a página
    assert abs((x0 + x1) / 2 - w / 2) < 4 and abs((y0 + y1) / 2 - h / 2) < 4


def test_watermark_mixed_page_sizes():
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(595, 842))
    pdf.add_blank_page(page_size=(200, 300))
    buf = io.BytesIO()
    pdf.save(buf)
    out = add_watermark(buf.getvalue(), "MISTO", angle=0)
    assert all("MISTO" in t for t in texts(out))


def test_page_numbers_position_as_seen_on_rotated_page():
    out = add_page_numbers(_blank_pdf((595, 842), 90), position="top-left", fmt="MMMM")
    (w, h), (x0, y0, _x1, _y1) = _ink_bbox(out)
    assert x0 < w / 4 and y0 < h / 4  # canto superior esquerdo como o usuário vê


@pytest.mark.parametrize("rot", [0, 90, 180, 270])
def test_watermark_all_rotations_keep_page(rot):
    with pikepdf.open(io.BytesIO(make_pdf(1))) as pdf:
        pdf.pages[0].Rotate = rot
        buf = io.BytesIO()
        pdf.save(buf)
    out = add_watermark(buf.getvalue(), "X Marca")
    assert "Página 1" in texts(out)[0]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"text": ""},
        {"text": "   "},
        {"text": "ok", "opacity": 1.5},
        {"text": "ok", "opacity": -0.1},
        {"text": "ok", "font_size": 3},
        {"text": "ok", "font_size": 401},
        {"text": "ok", "color": "red"},
        {"text": "ok", "color": "#12345"},
        {"text": "ok", "spec": "9"},
        {"text": "日本語"},
        {"text": "ok", "angle": float("nan")},
    ],
)
def test_watermark_invalid_params(pdf3, kwargs):
    with pytest.raises(InvalidInputError):
        add_watermark(pdf3, **kwargs)


def test_watermark_errors_on_input(pdf3):
    with pytest.raises(PasswordError):
        add_watermark(encrypted(pdf3), "x")
    with pytest.raises(InvalidInputError):
        add_watermark(b"lixo", "x")
    with pytest.raises(InvalidInputError):
        add_watermark(b"", "x")


def test_page_numbers_n_total(pdf3):
    out = add_page_numbers(pdf3, fmt="{n}/{total}")
    t = texts(out)
    for i in range(3):
        assert f"{i + 1}/3" in t[i]
        assert f"Página {i + 1}" in t[i]


def test_page_numbers_start_and_spec(pdf3):
    out = add_page_numbers(pdf3, start=10, fmt="Pág. {n}", spec="2-3")
    t = texts(out)
    assert "Pág." not in t[0]
    assert "Pág. 11" in t[1] and "Pág. 12" in t[2]


@pytest.mark.parametrize(
    "position",
    [f"{v}-{h}" for v in ("top", "bottom") for h in ("left", "center", "right")],
)
def test_page_numbers_positions(pdf3, position):
    out = add_page_numbers(pdf3, position=position, fmt="N{n}")
    assert "N2" in texts(out)[1]


def test_page_numbers_on_rotated_page():
    with pikepdf.open(io.BytesIO(make_pdf(2))) as pdf:
        pdf.pages[0].Rotate = 270
        buf = io.BytesIO()
        pdf.save(buf)
    out = add_page_numbers(buf.getvalue(), fmt="#{n}")
    t = texts(out)
    assert "#1" in t[0] and "#2" in t[1]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"position": "middle"},
        {"position": "bottom"},
        {"fmt": "{x}"},
        {"fmt": "{0}"},
        {"fmt": "{n"},
        {"fmt": "{n:05d}"},
        {"fmt": "{n!r}"},
        {"fmt": "{n.real}"},
        {"fmt": ""},
        {"font_size": 2},
        {"start": "1"},
        {"spec": "0"},
    ],
)
def test_page_numbers_invalid_params(pdf3, kwargs):
    with pytest.raises(InvalidInputError):
        add_page_numbers(pdf3, **kwargs)


def test_page_numbers_errors_on_input(pdf3):
    with pytest.raises(PasswordError):
        add_page_numbers(encrypted(pdf3))
    with pytest.raises(InvalidInputError):
        add_page_numbers(b"nao e pdf")
