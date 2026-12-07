"""Bug 014: imagens com /SMask ou /Mask (stream) nunca eram recomprimidas.

``PdfImage.as_pil_image()`` devolve RGBA quando há SMask/Mask (junta o alfa); o código rejeitava
o modo RGBA e saía sem tocar na imagem base. Resultado: PNGs com transparência (o caso mais
pesado de PDFs reais) ficavam intactos, e o teste existente só passava pelo ganho do Flate.
"""

from __future__ import annotations

import io
import zlib

import numpy as np
import pikepdf
import pypdfium2 as pdfium
import pytest
from pikepdf import Dictionary, Name

from livreconvert.tools.pdf_optimize import compress_pdf

pytestmark = pytest.mark.regression

N = 900


def _photo() -> np.ndarray:
    rng = np.random.default_rng(3)
    y, x = np.mgrid[0:N, 0:N]
    base = np.stack([x * 255 / N, y * 255 / N, (x + y) * 255 / (2 * N)], -1)
    return np.clip(base + rng.normal(0, 12, (N, N, 3)), 0, 255).astype(np.uint8)


def _image(pdf, raw: bytes, w=N, h=N, cs=Name.DeviceRGB, **extra):
    return pdf.make_stream(
        zlib.compress(raw),
        Type=Name.XObject,
        Subtype=Name.Image,
        Width=w,
        Height=h,
        ColorSpace=cs,
        BitsPerComponent=8,
        Filter=Name.FlateDecode,
        **extra,
    )


def _build(kind: str) -> bytes:
    pdf = pikepdf.new()
    if kind == "smask":
        ramp = (np.add.outer(np.arange(300), np.arange(300)) * 255 // 600).astype(np.uint8)
        mask = _image(pdf, ramp.tobytes(), 300, 300, Name.DeviceGray)
        base = _image(pdf, _photo().tobytes(), SMask=mask)
    else:
        bits = (np.indices((N, N)).sum(0) // 60 % 2).astype(np.uint8)
        stencil = pdf.make_stream(
            zlib.compress(np.packbits(bits, axis=1).tobytes()),
            Type=Name.XObject,
            Subtype=Name.Image,
            Width=N,
            Height=N,
            ImageMask=True,
            BitsPerComponent=1,
            Filter=Name.FlateDecode,
        )
        base = _image(pdf, _photo().tobytes(), Mask=stencil)
    page = pdf.add_blank_page(page_size=(400, 400))
    page.Resources = Dictionary(XObject=Dictionary(Im0=base))
    page.Contents = pdf.make_stream(
        b"0.8 0.9 0.3 rg 0 0 400 400 re f q 360 0 0 360 20 20 cm /Im0 Do Q"
    )
    buf = io.BytesIO()
    pdf.save(buf)
    return buf.getvalue()


def _render(data: bytes) -> np.ndarray:
    doc = pdfium.PdfDocument(data)
    try:
        return np.asarray(doc[0].render(scale=1.0).to_pil().convert("RGB")).astype(float)
    finally:
        doc.close()


@pytest.mark.parametrize("kind", ["smask", "stencil"])
def test_base_image_with_mask_is_recompressed_to_jpeg(kind):
    data = _build(kind)
    out = compress_pdf(data, "medium")
    assert len(out) < len(data) * 0.5
    with pikepdf.open(io.BytesIO(out)) as pdf:
        filters = [
            str(o.get("/Filter"))
            for o in pdf.objects
            if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == Name.Image
        ]
        assert "/DCTDecode" in filters
    assert np.abs(_render(data) - _render(out)).mean() < 3.0
