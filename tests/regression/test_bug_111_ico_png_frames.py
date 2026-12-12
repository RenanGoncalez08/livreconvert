"""Bug 111: ``packaging/icon.ico`` era gravado pelo Pillow com todos os tamanhos (16 a 256) em PNG.
O shell do Windows (ícone de atalho e barra de tarefas) e o System.Drawing leem lixo nos tamanhos
pequenos. O padrão é BMP de 32 bits com alfa para tamanhos menores que 256 e PNG só para 256.
Este teste lê o cabeçalho do ICO gerado e confere o formato de cada frame."""

from __future__ import annotations

import importlib.util
import struct
from pathlib import Path

import pytest
from PIL import Image

pytestmark = pytest.mark.regression

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "make_icons.py"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SIZES = [16, 24, 32, 48, 64, 128, 256]
BODY = (200, 30, 40)


def _load_script():
    spec = importlib.util.spec_from_file_location("make_icons", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _synthetic_master(size: int = 1024) -> Image.Image:
    """Quadrado sólido com borda transparente de 1/8 em todos os lados."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    m = size // 8
    img.paste(BODY + (255,), (m, m, size - m, size - m))
    return img


def _read_frames(data: bytes):
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert reserved == 0 and kind == 1
    frames = []
    for i in range(count):
        w, h, _colors, _res, _planes, bpp, length, offset = struct.unpack_from(
            "<BBBBHHII", data, 6 + 16 * i
        )
        frames.append(
            {
                "width": w or 256,
                "height": h or 256,
                "bpp": bpp,
                "data": data[offset : offset + length],
            }
        )
    return frames


def _write(tmp_path: Path) -> Path:
    mod = _load_script()
    path = tmp_path / "icon.ico"
    mod.write_ico(_synthetic_master(), path, SIZES)
    return path


def test_small_frames_are_bmp_32bpp_with_doubled_height(tmp_path):
    frames = _read_frames(_write(tmp_path).read_bytes())
    assert [f["width"] for f in frames] == SIZES

    for f in frames:
        s = f["width"]
        if s == 256:
            continue
        data = f["data"]
        assert not data.startswith(PNG_SIGNATURE), f"frame {s}px comprimido em PNG"
        bi_size, bi_width, bi_height, _planes, bit_count = struct.unpack_from("<IiiHH", data, 0)
        assert bi_size == 40
        assert bi_width == s
        assert bi_height == 2 * s, f"frame {s}px: biHeight deve ser 2*h"
        assert bit_count == 32 == f["bpp"], f"frame {s}px: biBitCount {bit_count}"
        # BGRA sem compressão + máscara AND de 1 bit alinhada a 32 bits por linha
        mask_stride = ((s + 31) // 32) * 4
        assert len(data) == 40 + s * s * 4 + mask_stride * s


def test_256_frame_is_png(tmp_path):
    frames = _read_frames(_write(tmp_path).read_bytes())
    big = next(f for f in frames if f["width"] == 256)
    assert big["data"].startswith(PNG_SIGNATURE)
    with Image.open(_write(tmp_path)) as im:
        im.size = (256, 256)
        im.load()
        assert im.size == (256, 256)


def test_pillow_reopens_each_size_with_expected_center_color(tmp_path):
    path = _write(tmp_path)
    with Image.open(path) as im:
        assert {tuple(s) for s in im.info["sizes"]} == {(s, s) for s in SIZES}
        for s in SIZES:
            im.size = (s, s)
            im.load()
            frame = im.convert("RGBA")
            assert frame.size == (s, s)
            c = s // 2
            r, g, b, a = frame.getpixel((c, c))
            assert a == 255, f"{s}px: centro transparente"
            assert max(abs(r - BODY[0]), abs(g - BODY[1]), abs(b - BODY[2])) <= 6, (
                f"{s}px: centro {(r, g, b)} != {BODY}"
            )
            # borda transparente continua transparente (tolerância do filtro LANCZOS)
            assert frame.getpixel((0, 0))[3] <= 16, f"{s}px: canto não transparente"
