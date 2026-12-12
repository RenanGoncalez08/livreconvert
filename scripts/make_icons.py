"""Redesenha o ícone do app com Pillow, espelhando static/favicon.svg (viewBox 64x64).

Desenha em 1024x1024 (escala 16) para anti-aliasing e reduz com LANCZOS.
Saídas (relativas a --out-dir, padrão: raiz do repo):
  packaging/icon.png
  src/livreconvert/api/static/icon.png
  packaging/icon.ico   (16, 24, 32, 48, 64, 128, 256)
"""
from __future__ import annotations

import argparse
import itertools
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent

SCALE = 16  # 64 unidades do SVG * 16 = 1024 px
CANVAS = 64 * SCALE
PNG_SIZE = 512
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]

TEAL = (0x15, 0x5E, 0x75, 255)
FOLD = (0x9C, 0xC7, 0xD4, 255)
WHITE = (255, 255, 255, 255)

STROKE_W = 3.5


def _p(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    return [(x * SCALE, y * SCALE) for x, y in points]


def _stroke(draw: ImageDraw.ImageDraw, points: list[tuple[float, float]], width: float) -> None:
    """Polilinha com caps e joins arredondados (linhas + círculos nos vértices)."""
    pts = _p(points)
    w = width * SCALE
    r = w / 2
    for a, b in itertools.pairwise(pts):
        draw.line([a, b], fill=WHITE, width=round(w))
    for x, y in pts:
        draw.ellipse([x - r, y - r, x + r, y + r], fill=WHITE)


def render() -> Image.Image:
    """Gera a imagem mestra 1024x1024 RGBA (transparente fora do retângulo arredondado)."""
    img = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # <rect width=64 height=64 rx=12 fill=#155E75/>
    draw.rounded_rectangle([0, 0, CANVAS - 1, CANVAS - 1], radius=12 * SCALE, fill=TEAL)

    # <path d="M18 10h18l10 10v14H18z" fill="#fff"/>
    draw.polygon(_p([(18, 10), (36, 10), (46, 20), (46, 34), (18, 34)]), fill=WHITE)

    # <path d="M36 10v10h10z" fill="#9CC7D4"/>  (dobra do canto)
    draw.polygon(_p([(36, 10), (36, 20), (46, 20)]), fill=FOLD)

    # Setas: M22 41h22l-5-5  e  M42 51H20l5 5 (stroke 3.5, caps/joins redondos)
    _stroke(draw, [(22, 41), (44, 41), (39, 36)], STROKE_W)
    _stroke(draw, [(42, 51), (20, 51), (25, 56)], STROKE_W)

    return img


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT,
        help="raiz onde gravar packaging/ e src/livreconvert/api/static/ (padrão: raiz do repo)",
    )
    args = parser.parse_args(argv)
    out_root: Path = args.out_dir.resolve()

    master = render()
    png = master.resize((PNG_SIZE, PNG_SIZE), Image.Resampling.LANCZOS)
    small = master.resize((256, 256), Image.Resampling.LANCZOS)

    targets = [
        out_root / "packaging" / "icon.png",
        out_root / "src" / "livreconvert" / "api" / "static" / "icon.png",
    ]
    for path in targets:
        path.parent.mkdir(parents=True, exist_ok=True)
        png.save(path, format="PNG")
        print(f"gravado: {path}")

    ico_path = out_root / "packaging" / "icon.ico"
    ico_path.parent.mkdir(parents=True, exist_ok=True)
    # 256 px é o maior tamanho pedido: o Pillow reduz a partir dele para cada tamanho.
    small.save(ico_path, format="ICO", sizes=[(s, s) for s in ICO_SIZES])
    print(f"gravado: {ico_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
