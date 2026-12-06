"""Fixtures compartilhadas: geram arquivos de exemplo em memória (sem binários no repo)."""

from __future__ import annotations

import io

import pytest
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def make_pdf(pages: int = 3, text: str = "Página", size=A4) -> bytes:
    """PDF com `pages` páginas; cada uma contém o texto "<text> N"."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=size)
    for i in range(1, pages + 1):
        c.setFont("Helvetica", 24)
        c.drawString(72, size[1] - 100, f"{text} {i}")
        c.showPage()
    c.save()
    return buf.getvalue()


def make_image(fmt: str = "PNG", size=(320, 200), color=(200, 30, 30), mode="RGB") -> bytes:
    img = Image.new(mode, size, color if mode != "RGBA" else (*color, 128))
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture
def pdf3() -> bytes:
    return make_pdf(3)


@pytest.fixture
def pdf_factory():
    return make_pdf


@pytest.fixture
def png() -> bytes:
    return make_image("PNG")


@pytest.fixture
def jpg() -> bytes:
    return make_image("JPEG")


@pytest.fixture
def image_factory():
    return make_image
