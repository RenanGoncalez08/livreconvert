"""Gera os ícones do app a partir da arte-mestra ``packaging/icon-source.png``.

Uso:
  python scripts/make_icons.py                      # regenera os ícones a partir da arte-mestra
  python scripts/make_icons.py --import arte.webp   # importa uma arte nova (fundo branco) e regenera

``--import`` recorta o quadrado arredondado da arte, torna transparente o fundo branco ao redor
(só o que está ligado às bordas da imagem, então o branco do desenho é preservado), suaviza a
borda e grava a arte-mestra em 1024x1024.

Saídas (relativas a --out-dir, padrão: raiz do repo):
  packaging/icon.png                    512x512
  src/livreconvert/api/static/icon.png  512x512
  packaging/icon.ico                    16, 24, 32, 48, 64, 128, 256
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "packaging" / "icon-source.png"
MASTER_SIZE = 1024
PNG_SIZE = 512
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]


def import_art(path: Path) -> Image.Image:
    """Arte com fundo branco -> RGBA quadrada 1024 px, transparente fora da forma."""
    rgb = Image.open(path).convert("RGB")
    lum = rgb.convert("L")
    # pixels quase brancos ligados às bordas = fundo
    light = lum.point(lambda v: 255 if v > 245 else 0)
    w, h = light.size
    framed = Image.new("L", (w + 2, h + 2), 255)
    framed.paste(light, (1, 1))
    from PIL import ImageDraw

    ImageDraw.floodfill(framed, (0, 0), 128)
    outside = framed.crop((1, 1, w + 1, h + 1)).point(lambda v: 255 if v == 128 else 0)
    # faixa de transição: alfa estimado pela luminância (branco -> forma escura)
    band = outside.filter(ImageFilter.MaxFilter(9))
    soft = lum.point(lambda v: max(0, min(255, round((255 - v) * 255 / 200))))
    alpha = ImageChops.invert(band)  # dentro da forma: 255
    alpha.paste(soft, mask=ImageChops.subtract(band, outside))  # só a faixa
    alpha.paste(0, mask=outside)
    # remove a contaminação de branco na faixa (despremultiplica)
    px, ap = rgb.load(), alpha.load()
    bp = ImageChops.subtract(band, outside).load()
    for y in range(h):
        for x in range(w):
            a = ap[x, y]
            if bp[x, y] and 0 < a < 255:
                f = a / 255
                px[x, y] = tuple(max(0, min(255, round((c - (1 - f) * 255) / f))) for c in px[x, y])
    art = rgb.convert("RGBA")
    art.putalpha(alpha)
    bbox = alpha.point(lambda v: 255 if v > 8 else 0).getbbox()
    if bbox is None:
        raise SystemExit("Arte vazia: nada além do fundo branco.")
    art = art.crop(bbox)
    side = max(art.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(art, ((side - art.width) // 2, (side - art.height) // 2))
    return square.resize((MASTER_SIZE, MASTER_SIZE), Image.LANCZOS)


def write_outputs(master: Image.Image, out_dir: Path) -> None:
    png = ImageOps.contain(master, (PNG_SIZE, PNG_SIZE), Image.LANCZOS)
    for rel in ("packaging/icon.png", "src/livreconvert/api/static/icon.png"):
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        png.save(dest, optimize=True)
    ico = out_dir / "packaging" / "icon.ico"
    ico.parent.mkdir(parents=True, exist_ok=True)
    master.save(ico, sizes=[(s, s) for s in ICO_SIZES])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--import", dest="art", type=Path, help="arte nova com fundo branco")
    ap.add_argument("--source", type=Path, default=SOURCE, help="arte-mestra RGBA")
    ap.add_argument("--out-dir", type=Path, default=ROOT)
    args = ap.parse_args(argv)
    if args.art:
        master = import_art(args.art)
        args.source.parent.mkdir(parents=True, exist_ok=True)
        master.save(args.source, optimize=True)
    master = Image.open(args.source).convert("RGBA")
    write_outputs(master, args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
