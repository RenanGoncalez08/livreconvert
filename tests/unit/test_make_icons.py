import importlib.util
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "make_icons.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("make_icons", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_make_icons_writes_expected_files(tmp_path):
    mod = _load_script()
    assert mod.main(["--out-dir", str(tmp_path)]) == 0

    png = tmp_path / "packaging" / "icon.png"
    static_png = tmp_path / "src" / "livreconvert" / "api" / "static" / "icon.png"
    ico = tmp_path / "packaging" / "icon.ico"
    assert png.is_file() and static_png.is_file() and ico.is_file()

    for path in (png, static_png):
        with Image.open(path) as im:
            assert im.size == (512, 512)
            assert im.mode == "RGBA"


def test_make_icons_png_pixels(tmp_path):
    mod = _load_script()
    mod.main(["--out-dir", str(tmp_path)])

    with Image.open(tmp_path / "packaging" / "icon.png") as im:
        # Canto fora do retângulo arredondado é transparente.
        assert im.getpixel((0, 0))[3] == 0
        # Topo central (SVG (32, 20)) cai dentro do documento branco.
        r, g, b, a = im.getpixel((256, 160))
        assert a == 255 and r > 240 and g > 240 and b > 240
        # Fundo teal (SVG (8, 32)) fora do documento e das setas.
        r, g, b, a = im.getpixel((64, 256))
        assert a == 255 and abs(r - 0x15) < 6 and abs(g - 0x5E) < 6 and abs(b - 0x75) < 6


def test_make_icons_ico_sizes(tmp_path):
    mod = _load_script()
    mod.main(["--out-dir", str(tmp_path)])

    with Image.open(tmp_path / "packaging" / "icon.ico") as im:
        sizes = {(w, h) for w, h in im.info["sizes"]}
    assert sizes == {(s, s) for s in (16, 24, 32, 48, 64, 128, 256)}

