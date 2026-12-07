"""Testes de tools/_image_codec.py."""

from __future__ import annotations

import io
import zlib

import numpy as np
import pikepdf
import pypdfium2 as pdfium
import pytest
from PIL import Image, ImageDraw

from livreconvert.core.errors import InvalidInputError
from livreconvert.tools import _image_codec as codec


def _noise(w=256, h=256, mode="RGB", seed=0):
    rng = np.random.default_rng(seed)
    n = 3 if mode == "RGB" else 1
    arr = rng.integers(0, 256, (h, w, n), dtype=np.uint8)
    if mode == "L":
        arr = arr[:, :, 0]
    return Image.fromarray(arr, mode)


def _smooth(w=300, h=300):
    x = np.linspace(0, 255, w)
    y = np.linspace(0, 255, h)
    r = np.tile(x, (h, 1))
    g = np.tile(y[:, None], (1, w))
    b = (r + g) / 2
    return Image.fromarray(np.dstack([r, g, b]).astype(np.uint8), "RGB")


def _text_scan(w=400, h=300):
    img = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(img)
    for row in range(10, h - 20, 24):
        for col in range(10, w - 40, 30):
            d.rectangle([col, row, col + 18, row + 8], fill=0)
    return img


def test_ssim_identical():
    a = _smooth()
    assert codec.ssim(a, a.copy()) == pytest.approx(1.0, abs=1e-6)


def test_ssim_constant_images():
    a = Image.new("L", (100, 100), 128)
    assert codec.ssim(a, a.copy()) == pytest.approx(1.0, abs=1e-6)


def test_ssim_tiny_images():
    a = Image.new("RGB", (5, 5), (10, 20, 30))
    assert codec.ssim(a, a.copy()) == pytest.approx(1.0, abs=1e-6)
    assert codec.ssim(a, Image.new("RGB", (5, 5), (200, 200, 200))) < 1.0


def test_ssim_different_is_low_and_noise_ordering():
    a = _smooth()
    other = _noise(300, 300)
    assert codec.ssim(a, other) < 0.5
    rng = np.random.default_rng(1)
    base = np.asarray(a).astype(np.int16)
    light = Image.fromarray(np.clip(base + rng.normal(0, 3, base.shape), 0, 255).astype(np.uint8))
    heavy = Image.fromarray(np.clip(base + rng.normal(0, 40, base.shape), 0, 255).astype(np.uint8))
    assert codec.ssim(a, light) > codec.ssim(a, heavy)


def test_ssim_resizes_b_and_downscales_large():
    a = _smooth(1000, 800)
    b = a.resize((500, 400))
    v = codec.ssim(a, b)
    assert 0.5 < v <= 1.0


def test_jpeg_adaptive_respects_min_ssim_and_smaller():
    img = _smooth()
    data, q = codec.encode_jpeg_adaptive(img, 0.95, 20, 95)
    assert 20 <= q <= 95
    dec = Image.open(io.BytesIO(data))
    dec.load()
    assert codec.ssim(img, dec) >= 0.95
    hi, _ = codec.encode_jpeg_adaptive(img, 0.999999, 95, 95)
    assert len(data) < len(hi)


def test_jpeg_adaptive_fallback_to_qmax():
    img = _noise(200, 200)
    data, q = codec.encode_jpeg_adaptive(img, 0.99999, 30, 60)
    assert q == 60
    assert data[:2] == b"\xff\xd8"


def test_jpeg_adaptive_gray_and_cmyk():
    gray = _smooth().convert("L")
    d, _q = codec.encode_jpeg_adaptive(gray, 0.95, 30, 90)
    assert Image.open(io.BytesIO(d)).mode == "L"
    cmyk = _smooth().convert("CMYK")
    d, _q = codec.encode_jpeg_adaptive(cmyk, 0.95, 30, 90)
    out = Image.open(io.BytesIO(d))
    out.load()
    assert out.mode == "CMYK"
    assert codec.ssim(cmyk.convert("RGB"), out.convert("RGB")) >= 0.9


def test_jpeg_subsampling_444_at_high_q():
    img = _smooth()
    d, q = codec.encode_jpeg_adaptive(img, 0.9999, 95, 95)
    assert q == 95
    from PIL import JpegImagePlugin

    assert JpegImagePlugin.get_sampling(Image.open(io.BytesIO(d))) == 0


@pytest.mark.parametrize("mode", ["RGBA", "P", "1", "LA"])
def test_jpeg_rejects_modes(mode):
    img = Image.new(mode, (50, 50))
    with pytest.raises(InvalidInputError):
        codec.encode_jpeg_adaptive(img, 0.9, 30, 90)


def test_is_bitonal_cases():
    assert codec.is_bitonal(_text_scan())
    assert codec.is_bitonal(_text_scan().convert("RGB"))
    assert codec.is_bitonal(Image.new("1", (300, 300)))
    assert not codec.is_bitonal(_noise(300, 300))
    assert not codec.is_bitonal(_smooth())
    assert not codec.is_bitonal(_smooth().convert("L"))
    assert not codec.is_bitonal(_text_scan(150, 150))
    assert not codec.is_bitonal(Image.new("1", (100, 300)))
    red = Image.new("RGB", (300, 300), (255, 0, 0))
    assert not codec.is_bitonal(red)


def _render_g4(src: Image.Image, g4: bytes) -> np.ndarray:
    w, h = src.size
    pdf = pikepdf.new()
    stream = pikepdf.Stream(pdf, g4)
    stream["/Type"] = pikepdf.Name.XObject
    stream["/Subtype"] = pikepdf.Name.Image
    stream["/Width"] = w
    stream["/Height"] = h
    stream["/ColorSpace"] = pikepdf.Name.DeviceGray
    stream["/BitsPerComponent"] = 1
    stream["/Filter"] = pikepdf.Name.CCITTFaxDecode
    stream["/DecodeParms"] = pikepdf.Dictionary(K=-1, Columns=w, Rows=h, BlackIs1=False)
    page = pdf.add_blank_page(page_size=(w, h))
    page.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im0=stream))
    page.Contents = pdf.make_stream(f"q {w} 0 0 {h} 0 0 cm /Im0 Do Q".encode())
    buf = io.BytesIO()
    pdf.save(buf)
    doc = pdfium.PdfDocument(buf.getvalue())
    bmp = doc[0].render(scale=1.0, grayscale=True).to_pil().convert("L")
    return np.asarray(bmp)


def test_g4_roundtrip_through_pdf_render():
    src = _text_scan(320, 240)
    g4 = codec.encode_g4(src)
    assert g4 is not None
    assert not g4.startswith((b"II", b"MM"))  # sem cabeçalho TIFF
    out = _render_g4(src, g4)
    expected = np.asarray(src.point(lambda v: 255 if v >= 128 else 0))
    assert out.shape == expected.shape
    # preto continua preto, branco continua branco
    assert (out[expected == 0] < 64).mean() > 0.99
    assert (out[expected == 255] > 192).mean() > 0.99


def test_g4_inverted_polarity_not_swapped():
    src = Image.new("L", (256, 256), 0)  # tudo preto, faixa branca
    ImageDraw.Draw(src).rectangle([0, 100, 255, 150], fill=255)
    out = _render_g4(src, codec.encode_g4(src))
    assert out[10, 10] < 64
    assert out[125, 10] > 192


def test_g4_accepts_rgb_and_mode_1():
    assert codec.encode_g4(_text_scan().convert("RGB"))
    assert codec.encode_g4(_text_scan().convert("1"))


def test_g4_failure_returns_none():
    assert codec.encode_g4(None) is None  # type: ignore[arg-type]


@pytest.mark.parametrize("mode", ["L", "RGB", "CMYK"])
def test_flate_roundtrip(mode):
    img = _smooth(64, 48).convert(mode)
    data = codec.encode_flate_lossless(img)
    assert zlib.decompress(data) == img.tobytes()


def test_flate_rejects_mode():
    with pytest.raises(InvalidInputError):
        codec.encode_flate_lossless(Image.new("RGBA", (4, 4)))


# ---------------------------------------------------------------- velocidade (bug 020)


def _count_scores(monkeypatch) -> dict:
    calls = {"n": 0}
    real = codec._SsimRef.score

    def counting(self, b):
        calls["n"] += 1
        return real(self, b)

    monkeypatch.setattr(codec._SsimRef, "score", counting)
    return calls


def test_ssim_measured_at_512_px():
    assert codec._MAX_SIDE == 512
    ref = codec._SsimRef(_smooth(1400, 1000))
    assert max(ref._x.shape) == 512


def test_tiny_images_use_fixed_quality_without_ssim(monkeypatch):
    calls = _count_scores(monkeypatch)
    for size in [(63, 200), (200, 63), (60, 60)]:
        data, q = codec.encode_jpeg_adaptive(_smooth(*size), 0.99, 30, 90)
        assert q == 60
        assert data[:2] == b"\xff\xd8"
    assert calls["n"] == 0


def test_must_beat_hopeless_image_skips_ssim(monkeypatch):
    calls = _count_scores(monkeypatch)
    img = _noise(300, 300)
    data, q = codec.encode_jpeg_adaptive(img, 0.99, 30, 90, must_beat=100)
    assert q == 30  # a menor qualidade possível
    assert calls["n"] == 0
    assert data[:2] == b"\xff\xd8"


def test_must_beat_does_not_change_result_when_reachable():
    img = _smooth()
    plain = codec.encode_jpeg_adaptive(img, 0.95, 20, 95)
    with_gain = codec.encode_jpeg_adaptive(img, 0.95, 20, 95, must_beat=10**9)
    assert plain == with_gain


def test_search_scores_at_most_four_when_qmax_passes(monkeypatch):
    calls = _count_scores(monkeypatch)
    img = _smooth(400, 300)
    codec.encode_jpeg_adaptive(img, 0.5, 20, 95)
    assert calls["n"] <= 4


def test_search_scores_two_when_qmax_fails(monkeypatch):
    calls = _count_scores(monkeypatch)
    codec.encode_jpeg_adaptive(_noise(200, 200), 0.99999, 30, 60)
    assert calls["n"] == 2


def test_candidate_decoded_with_draft_when_large(monkeypatch):
    from PIL import JpegImagePlugin

    seen: list[tuple[str, tuple[int, int]]] = []
    real = JpegImagePlugin.JpegImageFile.draft

    def spy(self, mode, size):
        out = real(self, mode, size)
        seen.append((self.mode, self.size))
        return out

    monkeypatch.setattr(JpegImagePlugin.JpegImageFile, "draft", spy)
    img = _smooth(1600, 1200)
    codec.encode_jpeg_adaptive(img, 0.9, 30, 90)
    assert seen
    assert all(w < 1600 and h < 1200 for _m, (w, h) in seen)  # decodificado em escala reduzida
    assert all(w >= 512 * 0.99 or h >= 384 * 0.99 for _m, (w, h) in seen)


def test_draft_score_close_to_full_decode_score():
    img = _smooth(1600, 1200)
    data = codec._jpeg(img, 40, fast=True)
    ref = codec._SsimRef(img)
    with Image.open(io.BytesIO(data)) as full:
        full.load()
        exact = ref.score(full)
    assert abs(ref.score_jpeg(data) - exact) < 0.01


def test_fast_and_optimized_jpeg_have_same_pixels():
    img = _smooth()
    fast = Image.open(io.BytesIO(codec._jpeg(img, 70, fast=True)))
    opt = Image.open(io.BytesIO(codec._jpeg(img, 70)))
    assert np.array_equal(np.asarray(fast), np.asarray(opt))
    assert len(codec._jpeg(img, 70)) <= len(codec._jpeg(img, 70, fast=True))
