"""Bug 015: imagem gigante (bomba de descompressão) em PDF pequeno era decodificada inteira.

Um fluxo Flate de 1 bit com 11000x11000 px ocupa ~20 KB no arquivo, mas ``as_pil_image`` +
``convert('L')`` + ``convert('RGB')`` (em ``is_bitonal``) alocam ~1 GB e levam dezenas de
segundos; com 40000x40000 o processo morre por falta de memória. A compressão agora ignora
imagens acima de ``_MAX_IMAGE_PIXELS`` (a imagem fica como estava).
"""

from __future__ import annotations

import io
import time
import zlib

import pikepdf
import pytest
from pikepdf import Dictionary, Name

from livreconvert.tools.pdf_optimize import compress_pdf

pytestmark = pytest.mark.regression

SIDE = 11000  # 121 Mpx


def _bomb_pdf() -> bytes:
    pdf = pikepdf.new()
    raw = bytes(SIDE // 8 * SIDE)
    image = pdf.make_stream(
        zlib.compress(raw, 1),
        Type=Name.XObject,
        Subtype=Name.Image,
        Width=SIDE,
        Height=SIDE,
        ColorSpace=Name.DeviceGray,
        BitsPerComponent=1,
        Filter=Name.FlateDecode,
    )
    page = pdf.add_blank_page(page_size=(400, 400))
    page.Resources = Dictionary(XObject=Dictionary(Im0=image))
    page.Contents = pdf.make_stream(b"q 300 0 0 300 20 20 cm /Im0 Do Q")
    buf = io.BytesIO()
    pdf.save(buf)
    return buf.getvalue()


def test_pixel_bomb_is_skipped_quickly_and_left_untouched():
    data = _bomb_pdf()
    started = time.monotonic()
    out = compress_pdf(data, "medium")
    assert time.monotonic() - started < 8
    with pikepdf.open(io.BytesIO(out)) as pdf:
        images = [
            o
            for o in pdf.objects
            if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == Name.Image
        ]
        assert [(int(i.Width), int(i.Height)) for i in images] == [(SIDE, SIDE)]
