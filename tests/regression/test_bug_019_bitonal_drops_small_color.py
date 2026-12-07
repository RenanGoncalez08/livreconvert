"""Bug 019: ``is_bitonal`` aceitava páginas P&B com um carimbo/logo colorido pequeno (< 0,5 % dos
pixels) e a compressão (medium/high) as convertia para CCITT G4 -- o carimbo vermelho virava preto
sem aviso. Qualquer cor forte (mais que uma poeira de pixels) agora impede a conversão."""

from __future__ import annotations

import io
import zlib

import pikepdf
import pytest
from pikepdf import Dictionary, Name
from PIL import Image, ImageDraw

from livreconvert.tools._image_codec import is_bitonal
from livreconvert.tools.pdf_optimize import compress_pdf

pytestmark = pytest.mark.regression


def _page_with_stamp() -> Image.Image:
    img = Image.new("RGB", (1650, 2200), "white")
    draw = ImageDraw.Draw(img)
    for i in range(60):
        draw.rectangle((100, 100 + i * 30, 1500 - (i % 7) * 90, 112 + i * 30), fill="black")
    draw.rectangle((1000, 1000, 1099, 1099), fill=(220, 0, 0))  # carimbo: 0,28 % dos pixels
    return img


def test_small_colored_stamp_is_not_bitonal():
    assert not is_bitonal(_page_with_stamp())


def test_pure_black_and_white_page_is_still_bitonal():
    img = _page_with_stamp()
    draw = ImageDraw.Draw(img)
    draw.rectangle((1000, 1000, 1099, 1099), fill="black")
    assert is_bitonal(img)


def test_compress_keeps_color_of_stamp():
    img = _page_with_stamp()
    pdf = pikepdf.new()
    image = pdf.make_stream(
        zlib.compress(img.tobytes()),
        Type=Name.XObject,
        Subtype=Name.Image,
        Width=img.width,
        Height=img.height,
        ColorSpace=Name.DeviceRGB,
        BitsPerComponent=8,
        Filter=Name.FlateDecode,
    )
    page = pdf.add_blank_page(page_size=(595, 842))
    page.Resources = Dictionary(XObject=Dictionary(Im0=image))
    page.Contents = pdf.make_stream(b"q 595 0 0 842 0 0 cm /Im0 Do Q")
    buf = io.BytesIO()
    pdf.save(buf)
    out = compress_pdf(buf.getvalue(), "medium")
    with pikepdf.open(io.BytesIO(out)) as res:
        filters = {
            str(o.get("/Filter"))
            for o in res.objects
            if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == Name.Image
        }
    assert "/CCITTFaxDecode" not in filters
