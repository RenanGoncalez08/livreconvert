"""Testes de tools/pdf_optimize.py."""

from __future__ import annotations

import dataclasses
import io
import random

import numpy as np
import pikepdf
import pypdfium2 as pdfium
import pytest
from pikepdf import Name
from PIL import Image, ImageCms
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from livreconvert.core.errors import InvalidInputError, PasswordError
from livreconvert.tools._image_codec import ssim
from livreconvert.tools.pdf_optimize import _LEVELS, Level, compress_pdf, repair_pdf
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


# ---------------------------------------------------------------- compressão v2 (seção 5)


def photo(w: int, h: int, seed: int = 3) -> Image.Image:
    """Imagem 'foto': gradientes suaves + ruído leve (comprime bem como JPEG)."""
    rng = np.random.default_rng(seed)
    small = rng.integers(0, 256, (h // 40 + 2, w // 40 + 2, 3), dtype=np.uint8)
    base = Image.fromarray(small).resize((w, h), Image.BICUBIC)
    arr = np.asarray(base).astype(np.int16) + rng.integers(-6, 7, (h, w, 3))
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def pdf_with_image(
    img: Image.Image | bytes,
    draw_w: float,
    draw_h: float,
    *,
    mode: str = "RGB",
    size: tuple[int, int] | None = None,
    colorspace=Name.DeviceRGB,
    page=(595, 842),
    count: int = 1,
    extra: dict | None = None,
) -> bytes:
    """PDF de uma página com `count` imagens (objetos separados) desenhadas em draw_w x draw_h."""
    if isinstance(img, Image.Image):
        raw, size = img.tobytes(), img.size
    else:
        raw = img
    assert size is not None
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=page)
    xobjs = pikepdf.Dictionary()
    content = b""
    for i in range(count):
        stream = pdf.make_stream(
            raw,
            Type=Name.XObject,
            Subtype=Name.Image,
            Width=size[0],
            Height=size[1],
            ColorSpace=colorspace,
            BitsPerComponent=8,
        )
        for key, value in (extra or {}).items():
            stream[key] = value
        xobjs[f"/Im{i}"] = stream
        content += f"q {draw_w} 0 0 {draw_h} {20 + i * 5} {20 + i * 5} cm /Im{i} Do Q\n".encode()
    pdf.pages[0].Resources = pikepdf.Dictionary(XObject=xobjs)
    pdf.pages[0].Contents = pdf.make_stream(content)
    buf = io.BytesIO()
    pdf.save(buf, compress_streams=True)
    return buf.getvalue()


def image_objects(data: bytes) -> list[dict]:
    """Lista de dicts com Width/Height/Filter/ColorSpace das imagens de um PDF."""
    out = []
    with pikepdf.open(io.BytesIO(data)) as pdf:
        for o in pdf.objects:
            if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == Name.Image:
                f = o.get("/Filter")
                out.append(
                    {
                        "w": int(o.Width),
                        "h": int(o.Height),
                        "filter": str(f) if f is not None else "",
                        "smask": "/SMask" in o,
                        "decode": "/Decode" in o,
                        "mask_only": o.get("/ColorSpace") == Name.DeviceGray and "/Matte" not in o,
                    }
                )
    return out


def render(data: bytes, scale: float = 1.0) -> Image.Image:
    doc = pdfium.PdfDocument(data)
    try:
        return doc[0].render(scale=scale).to_pil().convert("RGB")
    finally:
        doc.close()


def test_levels_table():
    assert dataclasses.is_dataclass(Level)
    assert _LEVELS["low"] == Level(300, 450, 0.985, 60, 95, False)
    assert _LEVELS["medium"] == Level(150, 225, 0.965, 40, 92, True)
    assert _LEVELS["high"] == Level(100, 150, 0.94, 25, 85, True)
    with pytest.raises(dataclasses.FrozenInstanceError):
        _LEVELS["low"].target_dpi = 1  # type: ignore[misc]


def test_downsamples_image_drawn_small():
    data = pdf_with_image(photo(1200, 1200), 100, 100)  # ~864 dpi
    out = compress_pdf(data, "medium")
    (info,) = [i for i in image_objects(out)]
    assert info["w"] <= 220  # ~150 dpi em 100 pt = 208 px
    assert len(out) < len(data) / 5


def test_does_not_downsample_image_at_150dpi_medium():
    # A4 a 150 dpi = 1240 x 1754 px, desenhada em página inteira
    data = pdf_with_image(photo(1240, 1754), 595, 842)
    out = compress_pdf(data, "medium")
    (info,) = image_objects(out)
    assert (info["w"], info["h"]) == (1240, 1754)
    assert info["filter"] == "/DCTDecode"
    assert len(out) < len(data)


def test_unseen_image_only_capped_at_3000px():
    data = pdf_with_image(photo(800, 800), 100, 100)
    # remove a referência de desenho: a imagem continua nos recursos mas ninguém a desenha
    with pikepdf.open(io.BytesIO(data)) as pdf:
        pdf.pages[0].Contents = pdf.make_stream(b"")
        buf = io.BytesIO()
        pdf.save(buf)
    out = compress_pdf(buf.getvalue(), "high")
    (info,) = image_objects(out)
    assert (info["w"], info["h"]) == (800, 800)  # nunca vista: não reduz abaixo de 3000


def scan_like(w: int = 1650, h: int = 2200) -> Image.Image:
    img = Image.new("L", (w, h), 255)
    px = np.asarray(img).copy()
    for y in range(150, h - 150, 70):  # "linhas de texto"
        for x in range(150, w - 150, 40):
            if (x * 7 + y * 3) % 5:
                px[y : y + 30, x : x + 22] = 0
    return Image.fromarray(px).convert("RGB")


@pytest.mark.parametrize("level", ["medium", "high"])
def test_text_scan_becomes_ccitt_g4(level):
    data = pdf_with_image(scan_like(), 595, 842)  # ~200 dpi
    out = compress_pdf(data, level)
    (info,) = image_objects(out)
    assert info["filter"] == "/CCITTFaxDecode"
    assert len(out) < len(data) / 4
    # renderizado fica parecido com o original (G4 não inverteu preto/branco)
    assert ssim(render(data), render(out)) >= 0.9


def test_text_scan_not_ccitt_in_low():
    out = compress_pdf(pdf_with_image(scan_like(), 595, 842), "low")
    (info,) = image_objects(out)
    assert info["filter"] != "/CCITTFaxDecode"


def rgba_pdf() -> bytes:
    rgb = photo(600, 600, seed=5)
    alpha = Image.linear_gradient("L").resize((600, 600))
    rgba = rgb.convert("RGBA")
    rgba.putalpha(alpha)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFillColorRGB(1, 0, 0)
    c.rect(0, 0, 595, 842, fill=1, stroke=0)  # fundo vermelho: transparência visível
    c.drawImage(ImageReader(rgba), 50, 200, width=300, height=300, mask="auto")
    c.showPage()
    c.save()
    return buf.getvalue()


def test_smask_image_is_compressed_and_alpha_preserved():
    data = rgba_pdf()
    out = compress_pdf(data, "medium")
    assert len(out) < len(data)
    infos = image_objects(out)
    assert any(i["smask"] for i in infos)
    a, b = np.asarray(render(data)).astype(int), np.asarray(render(out)).astype(int)
    assert np.abs(a - b).mean() < 3.0
    # no canto esquerdo (alpha ~0) o vermelho do fundo domina; no direito a foto aparece
    assert ssim(render(data), render(out)) >= 0.9


def smooth_cmyk(w: int = 300, h: int = 300) -> bytes:
    a = np.zeros((h, w, 4), dtype=np.uint8)
    a[..., 0] = np.linspace(0, 255, w)[None, :]
    a[..., 1] = np.linspace(255, 0, h)[:, None]
    a[..., 2] = 100
    a[..., 3] = np.linspace(0, 120, w)[None, :]
    return a.tobytes()


def test_cmyk_colors_survive_compression():
    data = pdf_with_image(smooth_cmyk(), 300, 300, size=(300, 300), colorspace=Name.DeviceCMYK)
    out = compress_pdf(data, "high")
    (info,) = image_objects(out)
    assert info["filter"] == "/DCTDecode"
    assert info["decode"]  # Pillow grava CMYK invertido: /Decode compensa
    a, b = render(data), render(out)
    assert np.abs(np.asarray(a).astype(int) - np.asarray(b).astype(int)).mean() < 6.0
    assert ssim(a, b) >= 0.95


def test_visual_ssim_medium_photo_pdf():
    data = pdf_with_image(photo(1600, 1200), 500, 375)
    out = compress_pdf(data, "medium")
    assert len(out) < len(data)
    assert ssim(render(data, 1.5), render(out, 1.5)) >= 0.9


def test_level_sizes_ordered_low_medium_high():
    data = pdf_with_image(photo(1600, 1200), 500, 375)
    low, med, high = (len(compress_pdf(data, lv)) for lv in ("low", "medium", "high"))
    assert low >= med >= high


def test_duplicate_images_deduped():
    data = pdf_with_image(photo(600, 600), 200, 200, count=3)
    out = compress_pdf(data, "medium")
    assert len(image_objects(out)) == 1
    assert len(out) < len(data) / 2


def test_corrupted_image_does_not_abort_and_others_still_compressed():
    good = photo(1200, 1200)
    pdf = pikepdf.open(io.BytesIO(pdf_with_image(good, 100, 100)))
    bad = pdf.make_stream(
        b"\x00not-a-flate-stream" * 700,
        Type=Name.XObject,
        Subtype=Name.Image,
        Width=200,
        Height=200,
        ColorSpace=Name.DeviceRGB,
        BitsPerComponent=8,
        Filter=Name.FlateDecode,
    )
    pdf.pages[0].Resources.XObject["/Bad"] = bad
    buf = io.BytesIO()
    pdf.save(buf)
    out = compress_pdf(buf.getvalue(), "medium")
    assert len(out) < len(buf.getvalue())
    assert any(i["w"] <= 220 for i in image_objects(out))


def test_low_quality_dct_not_recompressed_for_small_gain():
    buf = io.BytesIO()
    photo(500, 500).save(buf, format="JPEG", quality=30)
    jpeg = buf.getvalue()
    data = pdf_with_image(jpeg, 400, 400, size=(500, 500), extra={"/Filter": Name.DCTDecode})
    out = compress_pdf(data, "low")
    with pikepdf.open(io.BytesIO(out)) as pdf:
        (im,) = [
            o
            for o in pdf.objects
            if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == Name.Image
        ]
        assert im.read_raw_bytes() == jpeg


def test_icc_colorspace_kept_when_channels_match():
    data = pdf_with_image(photo(900, 900), 300, 300)
    with pikepdf.open(io.BytesIO(data)) as pdf:
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        icc = pdf.make_stream(profile, N=3, Alternate=Name.DeviceRGB)
        for o in pdf.objects:
            if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == Name.Image:
                o.ColorSpace = pikepdf.Array([Name.ICCBased, icc])
        buf = io.BytesIO()
        pdf.save(buf)
    out = compress_pdf(buf.getvalue(), "medium")
    with pikepdf.open(io.BytesIO(out)) as pdf:
        (im,) = [
            o
            for o in pdf.objects
            if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == Name.Image
        ]
        assert str(im.ColorSpace[0]) == "/ICCBased"
        assert str(im.Filter) == "/DCTDecode"


def test_output_never_larger_for_incompressible_input():
    data = pdf_with_image(Image.new("RGB", (120, 120), (5, 5, 5)), 100, 100)
    for level in ("low", "medium", "high"):
        assert len(compress_pdf(data, level)) <= len(data)


# ---------------------------------------------------------------- paralelismo (bug 020)


def many_photos_pdf(n: int, w: int = 160, h: int = 120, *, alpha_every: int = 0) -> bytes:
    """n imagens distintas (objetos separados) numa página; opcionalmente com SMask."""
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(595, 842))
    xobjs = pikepdf.Dictionary()
    content = b""
    for i in range(n):
        stream = pdf.make_stream(
            photo(w, h, seed=100 + i).tobytes(),
            Type=Name.XObject,
            Subtype=Name.Image,
            Width=w,
            Height=h,
            ColorSpace=Name.DeviceRGB,
            BitsPerComponent=8,
        )
        if alpha_every and i % alpha_every == 0:
            alpha = np.tile(np.linspace(0, 255, w, dtype=np.uint8), (h, 1))
            stream.SMask = pdf.make_stream(
                alpha.tobytes(),
                Type=Name.XObject,
                Subtype=Name.Image,
                Width=w,
                Height=h,
                ColorSpace=Name.DeviceGray,
                BitsPerComponent=8,
            )
        xobjs[f"/Im{i}"] = stream
        content += f"q 80 0 0 60 {10 + (i % 6) * 90} {10 + (i // 6) * 65} cm /Im{i} Do Q\n".encode()
    pdf.pages[0].Resources = pikepdf.Dictionary(XObject=xobjs)
    pdf.pages[0].Contents = pdf.make_stream(content)
    buf = io.BytesIO()
    pdf.save(buf, compress_streams=True)
    return buf.getvalue()


def image_streams(data: bytes) -> list[tuple]:
    """(w, h, filtro, bytes crus, bytes crus do SMask) de cada imagem, na ordem dos objetos."""
    out = []
    with pikepdf.open(io.BytesIO(data)) as pdf:
        for o in pdf.objects:
            if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == Name.Image:
                sm = o.get("/SMask")
                out.append(
                    (
                        int(o.Width),
                        int(o.Height),
                        str(o.get("/Filter")),
                        o.read_raw_bytes(),
                        sm.read_raw_bytes() if sm is not None else b"",
                    )
                )
    return out


def test_parallel_output_identical_to_sequential():
    data = many_photos_pdf(24, alpha_every=3)
    seq = compress_pdf(data, "low", _workers=1)
    par = compress_pdf(data, "low", _workers=4)
    assert len(seq) < len(data)
    assert image_streams(seq) == image_streams(par)
    assert any(s[4] for s in image_streams(par))  # SMasks também passaram pelo caminho paralelo


def test_workers_param_is_clamped():
    data = many_photos_pdf(3)
    assert image_streams(compress_pdf(data, "low", _workers=0)) == image_streams(
        compress_pdf(data, "low", _workers=1)
    )


def test_worker_exception_skips_only_that_image(monkeypatch):
    from livreconvert.tools import pdf_optimize as po

    real = po.encode_jpeg_adaptive
    state = {"n": 0}

    def flaky(img, *args, **kwargs):
        state["n"] += 1
        if state["n"] == 2:
            raise RuntimeError("boom")
        return real(img, *args, **kwargs)

    monkeypatch.setattr(po, "encode_jpeg_adaptive", flaky)
    data = many_photos_pdf(6)
    out = compress_pdf(data, "low", _workers=1)
    filters = [s[2] for s in image_streams(out)]
    assert len(filters) == 6
    assert filters.count("/DCTDecode") == 5  # exatamente a imagem que falhou foi mantida
    assert len(out) < len(data)


def test_inflight_pixels_are_bounded_and_output_unchanged(monkeypatch):
    from livreconvert.tools import pdf_optimize as po

    data = many_photos_pdf(16)
    expected = image_streams(compress_pdf(data, "low", _workers=4))
    peak = {"now": 0, "max": 0}
    real_encode = po._encode_image

    def tracking(job, level):
        peak["now"] += job.pixels
        peak["max"] = max(peak["max"], peak["now"])
        try:
            return real_encode(job, level)
        finally:
            peak["now"] -= job.pixels

    monkeypatch.setattr(po, "_encode_image", tracking)
    monkeypatch.setattr(po, "_MAX_INFLIGHT_PIXELS", 3 * 160 * 120)
    got = image_streams(compress_pdf(data, "low", _workers=4))
    assert got == expected
    assert peak["max"] <= 3 * 160 * 120


def test_default_workers_bounded():
    from livreconvert.tools import pdf_optimize as po

    assert 1 <= po._default_workers() <= 4
