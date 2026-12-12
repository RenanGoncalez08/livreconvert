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
        # Fundo azul-petróleo escuro fora do documento e das setas.
        r, g, b, a = im.getpixel((60, 256))
        assert a == 255 and r < 20 and 40 < g < 80 and 55 < b < 95


def test_make_icons_ico_sizes(tmp_path):
    mod = _load_script()
    mod.main(["--out-dir", str(tmp_path)])

    with Image.open(tmp_path / "packaging" / "icon.ico") as im:
        sizes = {(w, h) for w, h in im.info["sizes"]}
    assert sizes == {(s, s) for s in (16, 24, 32, 48, 64, 128, 256)}



def _white_bg_art(size=600):
    from PIL import ImageDraw

    art = Image.new("RGB", (size, size), (255, 255, 255))
    d = ImageDraw.Draw(art)
    d.rounded_rectangle([100, 120, 500, 500], radius=90, fill=(5, 71, 87))
    d.rectangle([200, 220, 400, 400], fill=(255, 255, 255))  # branco do desenho
    return art


def test_import_art_removes_only_outer_white(tmp_path):
    mod = _load_script()
    src = tmp_path / "arte.png"
    _white_bg_art().save(src)
    master = mod.import_art(src)
    assert master.size == (1024, 1024) and master.mode == "RGBA"
    assert master.getpixel((0, 0))[3] == 0
    # o branco interno (ligado só à forma, não à borda) continua opaco
    r, g, b, a = master.getpixel((512, 512))
    assert a == 255 and min(r, g, b) > 240
    # sem halo branco: pixels semitransparentes da borda têm cor da forma, não branca
    halo = [
        master.getpixel((x, y))
        for y in range(0, 1024, 7)
        for x in range(0, 1024, 7)
        if 0 < master.getpixel((x, y))[3] < 255
    ]
    assert halo and all(p[0] < 60 for p in halo)


def test_import_writes_master_and_outputs(tmp_path):
    mod = _load_script()
    src = tmp_path / "arte.png"
    _white_bg_art().save(src)
    master = tmp_path / "icon-source.png"
    assert mod.main(["--import", str(src), "--source", str(master), "--out-dir", str(tmp_path)]) == 0
    assert master.is_file()
    with Image.open(tmp_path / "packaging" / "icon.png") as im:
        assert im.size == (512, 512) and im.getpixel((0, 0))[3] == 0
