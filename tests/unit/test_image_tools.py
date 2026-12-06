import io

import pytest
from PIL import Image

from livreconvert.core.errors import InvalidInputError
from livreconvert.tools.image_tools import (
    SUPPORTED_FORMATS,
    compress_image,
    convert_image,
    resize_image,
    rotate_image,
)


def _open(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img.load()
    return img


def _rgba_png(color=(255, 0, 0, 255), size=(40, 30)) -> bytes:
    """PNG RGBA com alfa controlável (ex.: alfa 0 = totalmente transparente)."""
    buf = io.BytesIO()
    Image.new("RGBA", size, color).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def sources(image_factory):
    return {
        "png": image_factory("PNG"),
        "jpg": image_factory("JPEG"),
        "webp": image_factory("WEBP"),
        "bmp": image_factory("BMP"),
        "gif": image_factory("GIF"),
        "tiff": image_factory("TIFF"),
    }


PIL_NAMES = {
    "png": "PNG",
    "jpg": "JPEG",
    "jpeg": "JPEG",
    "webp": "WEBP",
    "bmp": "BMP",
    "gif": "GIF",
    "tiff": "TIFF",
}


def test_supported_formats_set():
    assert SUPPORTED_FORMATS == {"png", "jpg", "jpeg", "webp", "bmp", "gif", "tiff"}


@pytest.mark.parametrize("src", ["png", "jpg", "webp", "bmp", "gif", "tiff"])
@pytest.mark.parametrize("target", sorted(PIL_NAMES))
def test_convert_every_pair(sources, src, target):
    out = convert_image(sources[src], target)
    assert _open(out).format == PIL_NAMES[target]


@pytest.mark.parametrize("target", ["PNG", "Jpg", " webp ", "TIFF"])
def test_convert_target_is_case_insensitive(png, target):
    expected = PIL_NAMES[target.strip().lower()]
    assert _open(convert_image(png, target)).format == expected


def test_convert_quality_applies_to_jpeg(png):
    big = convert_image(png, "jpg", quality=95)
    small = convert_image(png, "jpg", quality=10)
    assert len(small) < len(big)


def test_convert_rgba_to_jpeg_is_white_where_transparent():
    data = _rgba_png(color=(255, 0, 0, 0))  # totalmente transparente
    out = _open(convert_image(data, "jpg", quality=95)).convert("RGB")
    r, g, b = out.getpixel((5, 5))
    assert min(r, g, b) > 240


def test_convert_rgba_to_bmp_is_white_where_transparent():
    data = _rgba_png(color=(0, 0, 255, 0))
    out = _open(convert_image(data, "bmp")).convert("RGB")
    assert out.getpixel((0, 0)) == (255, 255, 255)


def test_convert_palette_with_transparency_all_targets():
    img = Image.new("P", (30, 20))
    img.putpalette([0, 0, 0, 255, 0, 0] + [0] * (256 * 3 - 6))
    img.info["transparency"] = 0
    buf = io.BytesIO()
    img.save(buf, format="PNG", transparency=0)
    data = buf.getvalue()
    for target in sorted(PIL_NAMES):
        assert _open(convert_image(data, target)).format == PIL_NAMES[target]


@pytest.mark.parametrize("mode", ["P", "1", "I;16", "L", "LA"])
def test_convert_unusual_modes_do_not_crash(mode):
    buf = io.BytesIO()
    Image.new(mode, (20, 20), 1 if mode != "I;16" else 30000).save(buf, format="PNG")
    data = buf.getvalue()
    for target in sorted(PIL_NAMES):
        assert _open(convert_image(data, target)).format == PIL_NAMES[target]


def test_convert_cmyk_to_png_and_webp():
    buf = io.BytesIO()
    Image.new("CMYK", (20, 20), (0, 0, 0, 0)).save(buf, format="TIFF")
    data = buf.getvalue()
    assert _open(convert_image(data, "png")).mode in ("RGB", "RGBA")
    assert _open(convert_image(data, "webp")).format == "WEBP"


@pytest.mark.parametrize("quality", [0, 96, -1, 1.5, True, "90"])
def test_convert_invalid_quality(png, quality):
    with pytest.raises(InvalidInputError):
        convert_image(png, "jpg", quality=quality)


@pytest.mark.parametrize("quality", [1, 95])
def test_convert_quality_bounds_ok(png, quality):
    assert _open(convert_image(png, "jpg", quality=quality)).format == "JPEG"


def test_convert_unsupported_target(png):
    with pytest.raises(InvalidInputError):
        convert_image(png, "pdf")


def test_resize_by_width_keeps_aspect(png):
    out = _open(resize_image(png, width=160))
    assert out.size == (160, 100)
    assert out.format == "PNG"


def test_resize_by_height_keeps_aspect(png):
    assert _open(resize_image(png, height=50)).size == (80, 50)


def test_resize_percent_50_halves(png):
    assert _open(resize_image(png, percent=50)).size == (160, 100)


def test_resize_width_and_height_exact(png):
    assert _open(resize_image(png, width=100, height=33)).size == (100, 33)


def test_resize_without_keep_aspect_uses_original_other_side(png):
    assert _open(resize_image(png, width=100, keep_aspect=False)).size == (100, 200)


@pytest.mark.parametrize("src", ["png", "jpg", "webp", "bmp", "gif", "tiff"])
def test_resize_keeps_input_format(sources, src):
    assert _open(resize_image(sources[src], percent=50)).format == PIL_NAMES[src]


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"width": 0},
        {"height": -5},
        {"width": True},
        {"percent": 0},
        {"percent": 1001},
        {"percent": 50, "width": 100},
        {"percent": "50"},
    ],
)
def test_resize_invalid_params(png, kwargs):
    with pytest.raises(InvalidInputError):
        resize_image(png, **kwargs)


@pytest.mark.parametrize("quality", [1, 50, 95])
def test_compress_never_larger(sources, quality):
    for data in sources.values():
        assert len(compress_image(data, quality=quality)) <= len(data)


def test_compress_jpeg_lower_quality_is_smaller(image_factory):
    noisy = image_factory("JPEG", size=(400, 300))
    out = compress_image(noisy, quality=30)
    assert len(out) <= len(noisy)
    assert _open(out).format == "JPEG"


def test_compress_png_low_quality_quantizes_and_keeps_format(png):
    out = compress_image(png, quality=10)
    assert _open(out).format == "PNG"
    assert len(out) <= len(png)


def test_compress_returns_original_when_not_smaller(monkeypatch):
    import livreconvert.tools.image_tools as mod

    original = _rgba_png(size=(2, 2))
    monkeypatch.setattr(mod, "_encode", lambda *a, **k: original + b"\x00" * 100)
    assert compress_image(original, quality=95) == original


@pytest.mark.parametrize("quality", [0, 96])
def test_compress_invalid_quality(png, quality):
    with pytest.raises(InvalidInputError):
        compress_image(png, quality=quality)


def test_rotate_90_swaps_width_and_height(png):
    out = _open(rotate_image(png, 90))
    assert out.size == (200, 320)
    assert out.format == "PNG"


def test_rotate_270_swaps_width_and_height(png):
    assert _open(rotate_image(png, 270)).size == (200, 320)


def test_rotate_clockwise_direction():
    # Faixa vermelha no topo; após 90° horário ela vai para a direita.
    img = Image.new("RGB", (40, 20), (255, 255, 255))
    img.paste((255, 0, 0), (0, 0, 40, 5))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    out = _open(rotate_image(buf.getvalue(), 90)).convert("RGB")
    assert out.size == (20, 40)
    assert out.getpixel((out.width - 1, 0))[0] > 200  # canto superior direito é vermelho
    assert out.getpixel((0, 0)) != (255, 0, 0)


def test_rotate_fills_white_for_non_alpha(image_factory):
    data = image_factory("PNG", size=(100, 40), color=(0, 0, 0))
    out = _open(rotate_image(data, 45)).convert("RGB")
    assert out.getpixel((0, 0)) == (255, 255, 255)


def test_rotate_jpeg_keeps_format(jpg):
    assert _open(rotate_image(jpg, 180)).format == "JPEG"


@pytest.mark.parametrize("angle", ["90", None, True, float("nan")])
def test_rotate_invalid_angle(png, angle):
    with pytest.raises(InvalidInputError):
        rotate_image(png, angle)


GARBAGE = b"isto nao e uma imagem" * 10


@pytest.mark.parametrize(
    "call",
    [
        lambda d: convert_image(d, "png"),
        lambda d: resize_image(d, percent=50),
        lambda d: compress_image(d),
        lambda d: rotate_image(d, 90),
    ],
)
@pytest.mark.parametrize("data", [GARBAGE, b""])
def test_garbage_or_empty_raises_invalid_input(call, data):
    with pytest.raises(InvalidInputError):
        call(data)


def test_truncated_png_raises_invalid_input(png):
    with pytest.raises(InvalidInputError):
        convert_image(png[: len(png) // 3], "jpg")
