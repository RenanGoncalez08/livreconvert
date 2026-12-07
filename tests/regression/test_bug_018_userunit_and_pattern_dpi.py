"""Bug 018: o DPI efetivo ignorava ``/UserUnit`` e imagens usadas em padrões (tiling patterns).

* Página com ``/UserUnit 2`` (1 unidade = 2/72") parecia ter o dobro do DPI real e a imagem era
  reduzida para metade do alvo (um PDF "150 dpi" virava 75 dpi).
* Imagem desenhada pequena na página E usada grande num padrão de preenchimento: só o uso pequeno
  era visto e a imagem era reduzida, borrando o padrão.
"""

from __future__ import annotations

import io
import zlib

import numpy as np
import pikepdf
import pytest
from pikepdf import Dictionary, Name

from livreconvert.core.pdf_placement import image_display_sizes
from livreconvert.tools.pdf_optimize import compress_pdf

pytestmark = pytest.mark.regression

N = 1200


def _image(pdf):
    rng = np.random.default_rng(3)
    y, x = np.mgrid[0:N, 0:N]
    base = np.stack([x * 255 / N, y * 255 / N, (x + y) * 255 / (2 * N)], -1)
    raw = np.clip(base + rng.normal(0, 12, (N, N, 3)), 0, 255).astype(np.uint8).tobytes()
    return pdf.make_stream(
        zlib.compress(raw),
        Type=Name.XObject,
        Subtype=Name.Image,
        Width=N,
        Height=N,
        ColorSpace=Name.DeviceRGB,
        BitsPerComponent=8,
        Filter=Name.FlateDecode,
    )


def _save(pdf) -> bytes:
    buf = io.BytesIO()
    pdf.save(buf)
    return buf.getvalue()


def _image_widths(data: bytes) -> list[int]:
    with pikepdf.open(io.BytesIO(data)) as pdf:
        return [
            int(o.Width)
            for o in pdf.objects
            if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == Name.Image
        ]


def test_user_unit_scales_display_size():
    pdf = pikepdf.new()
    image = _image(pdf)
    page = pdf.add_blank_page(page_size=(400, 400))
    page.UserUnit = 2
    page.Resources = Dictionary(XObject=Dictionary(Im0=image))
    page.Contents = pdf.make_stream(b"q 360 0 0 360 20 20 cm /Im0 Do Q")
    sizes = image_display_sizes(pdf)
    assert sizes[image.objgen] == pytest.approx((720.0, 720.0))
    # 1200 px em 720 pt = 120 dpi (< 225): não pode ser reduzida no nível medium
    assert _image_widths(compress_pdf(_save(pdf), "medium")) == [N]


def test_image_used_large_in_tiling_pattern_is_not_downsampled():
    pdf = pikepdf.new()
    image = _image(pdf)
    pattern = pdf.make_stream(
        b"q 400 0 0 400 0 0 cm /I Do Q",
        Type=Name.Pattern,
        PatternType=1,
        PaintType=1,
        TilingType=1,
        BBox=[0, 0, 400, 400],
        XStep=400,
        YStep=400,
        Resources=Dictionary(XObject=Dictionary(I=image)),
    )
    page = pdf.add_blank_page(page_size=(600, 600))
    page.Resources = Dictionary(XObject=Dictionary(Im0=image), Pattern=Dictionary(P1=pattern))
    page.Contents = pdf.make_stream(
        b"q 50 0 0 50 0 0 cm /Im0 Do Q /Pattern cs /P1 scn 100 100 400 400 re f"
    )
    sizes = image_display_sizes(pdf)
    assert sizes[image.objgen][0] == pytest.approx(400.0)
    assert _image_widths(compress_pdf(_save(pdf), "medium")) == [N]


def test_unreadable_page_content_protects_its_images():
    """Se o content stream de uma página não pode ser lido, suas imagens não são reduzidas
    com base só nas outras páginas (o uso grande pode estar justamente na ilegível)."""
    pdf = pikepdf.new()
    image = _image(pdf)
    small = pdf.add_blank_page(page_size=(500, 500))
    small.Resources = Dictionary(XObject=Dictionary(Im0=image))
    small.Contents = pdf.make_stream(b"q 50 0 0 50 0 0 cm /Im0 Do Q")
    broken = pdf.add_blank_page(page_size=(500, 500))
    broken.Resources = Dictionary(XObject=Dictionary(Im0=image))
    broken.Contents = pdf.make_stream(b"q 400 0 0 400 0 0 cm /Im0 Do Q BI /W 99999 ID zz")
    sizes = image_display_sizes(pdf)
    # ou a página quebrada foi lida (360 pt), ou a imagem foi marcada como "uso desconhecido"
    assert sizes[image.objgen][0] >= 400.0
    assert _image_widths(compress_pdf(_save(pdf), "medium")) == [N]
