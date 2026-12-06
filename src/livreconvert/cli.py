"""Linha de comando: ``livreconvert <comando>`` ou ``python -m livreconvert <comando>``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .core.errors import LivreConvertError


def _read(path: str) -> bytes:
    p = Path(path)
    if not p.is_file():
        raise LivreConvertError(f"Arquivo não encontrado: {path}")
    return p.read_bytes()


def _write(out: str | None, default: Path, data: bytes) -> Path:
    target = Path(out) if out else default
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    print(f"Salvo: {target}")
    return target


def _write_many(out: str | None, src: Path, items: list[tuple[str, bytes]]) -> None:
    """Vários arquivos de saída vão para um diretório (-o, ou <nome>_saida ao lado da entrada)."""
    outdir = Path(out) if out else src.with_name(f"{src.stem}_saida")
    outdir.mkdir(parents=True, exist_ok=True)
    for name, data in items:
        target = outdir / f"{src.stem}_{name}" if len(items) > 1 else outdir / name
        target.write_bytes(data)
        print(f"Salvo: {target}")


def _suffixed(path: str, suffix: str, ext: str | None = None) -> Path:
    p = Path(path)
    return p.with_name(f"{p.stem}_{suffix}{ext or p.suffix}")


def _cmd_serve(a: argparse.Namespace) -> None:
    import uvicorn

    uvicorn.run("livreconvert.api.app:app", host=a.host, port=a.port)


def _cmd_merge(a):
    from .tools.pdf_organize import merge_pdfs

    _write(a.output, Path("merged.pdf"), merge_pdfs([_read(f) for f in a.files]))


def _cmd_split(a):
    from .tools.pdf_organize import split_pdf

    src = Path(a.file)
    _write_many(a.output, src, split_pdf(_read(a.file), a.mode, a.ranges))


def _cmd_compress(a):
    from .tools.pdf_optimize import compress_pdf

    _write(a.output, _suffixed(a.file, "comprimido"), compress_pdf(_read(a.file), a.level))


def _cmd_rotate(a):
    from .tools.pdf_organize import rotate_pdf

    _write(a.output, _suffixed(a.file, "girado"), rotate_pdf(_read(a.file), a.angle, a.pages))


def _cmd_protect(a):
    from .tools.pdf_security import protect_pdf

    out = protect_pdf(
        _read(a.file), a.password, allow_print=not a.no_print, allow_copy=a.allow_copy
    )
    _write(a.output, _suffixed(a.file, "protegido"), out)


def _cmd_unlock(a):
    from .tools.pdf_security import unlock_pdf

    _write(a.output, _suffixed(a.file, "desbloqueado"), unlock_pdf(_read(a.file), a.password))


def _cmd_watermark(a):
    from .tools.pdf_edit import add_watermark

    out = add_watermark(
        _read(a.file), a.text, font_size=a.font_size, opacity=a.opacity, angle=a.angle,
        color=a.color, spec=a.pages,
    )  # fmt: skip
    _write(a.output, _suffixed(a.file, "marca_dagua"), out)


def _cmd_page_numbers(a):
    from .tools.pdf_edit import add_page_numbers

    out = add_page_numbers(
        _read(a.file), position=a.position, start=a.start, fmt=a.fmt, font_size=a.font_size,
        spec=a.pages,
    )  # fmt: skip
    _write(a.output, _suffixed(a.file, "numerado"), out)


def _cmd_to_images(a):
    from .tools.pdf_convert import pdf_to_images

    imgs = pdf_to_images(_read(a.file), fmt=a.fmt, dpi=a.dpi, spec=a.pages, password=a.password)
    _write_many(a.output, Path(a.file), imgs)


def _cmd_images_to_pdf(a):
    from .tools.pdf_convert import images_to_pdf

    out = images_to_pdf([_read(f) for f in a.files], page_size=a.page_size, margin=a.margin)
    _write(a.output, Path("imagens.pdf"), out)


def _cmd_to_text(a):
    from .tools.pdf_convert import pdf_to_text

    text = pdf_to_text(_read(a.file), a.password)
    _write(a.output, _suffixed(a.file, "texto", ".txt").with_name(Path(a.file).stem + ".txt"),
           text.encode("utf-8"))  # fmt: skip


def _cmd_convert_image(a):
    from .tools.image_tools import convert_image

    fmt = a.format.lower().lstrip(".")
    ext = ".jpg" if fmt == "jpeg" else f".{fmt}"
    out = convert_image(_read(a.file), fmt, a.quality)
    default = Path(a.file).with_suffix(ext)
    if default.resolve() == Path(a.file).resolve():
        default = _suffixed(a.file, "convertido", ext)
    _write(a.output, default, out)


def _cmd_office_to_pdf(a):
    from .tools.office import office_to_pdf

    out = office_to_pdf(_read(a.file), Path(a.file).name)
    _write(a.output, Path(a.file).with_suffix(".pdf"), out)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="livreconvert", description="LivreConvert: ferramentas de PDF, imagens e Office."
    )
    p.add_argument("--version", action="version", version=f"livreconvert {__version__}")
    sub = p.add_subparsers(dest="command", required=True, metavar="comando")

    def cmd(name, fn, help_, file_arg="file", many=False):
        sp = sub.add_parser(name, help=help_, description=help_)
        if file_arg:
            if many:
                sp.add_argument("files", nargs="+", metavar="arquivo", help="arquivos de entrada")
            else:
                sp.add_argument("file", metavar="arquivo", help="arquivo de entrada")
        if name != "serve":
            sp.add_argument(
                "-o", "--output", help="arquivo (ou diretório, se houver vários) de saída"
            )
        sp.set_defaults(func=fn)
        return sp

    s = cmd("serve", _cmd_serve, "Inicia o servidor web", file_arg=None)
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)

    cmd("merge", _cmd_merge, "Junta PDFs", many=True)

    s = cmd("split", _cmd_split, "Divide um PDF")
    s.add_argument("--mode", choices=["each", "ranges"], default="each")
    s.add_argument("--ranges", help='ex.: "1-3,4-5" (modo ranges)')

    s = cmd("compress", _cmd_compress, "Comprime um PDF")
    s.add_argument("-l", "--level", choices=["low", "medium", "high"], default="medium")

    s = cmd("rotate", _cmd_rotate, "Gira páginas de um PDF")
    s.add_argument("-a", "--angle", type=int, choices=[90, 180, 270, -90], default=90)
    s.add_argument("--pages", help="páginas (padrão: todas)")

    s = cmd("protect", _cmd_protect, "Protege um PDF com senha")
    s.add_argument("-p", "--password", required=True)
    s.add_argument("--no-print", action="store_true", help="proibir impressão")
    s.add_argument("--allow-copy", action="store_true", help="permitir copiar conteúdo")

    s = cmd("unlock", _cmd_unlock, "Remove a senha de um PDF")
    s.add_argument("-p", "--password", default="")

    s = cmd("watermark", _cmd_watermark, "Adiciona marca d'água de texto")
    s.add_argument("-t", "--text", required=True)
    s.add_argument("--font-size", type=float, default=48)
    s.add_argument("--opacity", type=float, default=0.3)
    s.add_argument("--angle", type=float, default=45)
    s.add_argument("--color", default="#888888")
    s.add_argument("--pages")

    s = cmd("page-numbers", _cmd_page_numbers, "Numera as páginas de um PDF")
    s.add_argument("--position", default="bottom-center")
    s.add_argument("--start", type=int, default=1)
    s.add_argument("--fmt", default="{n}")
    s.add_argument("--font-size", type=float, default=12)
    s.add_argument("--pages")

    s = cmd("to-images", _cmd_to_images, "Converte páginas de PDF em imagens")
    s.add_argument("--fmt", choices=["png", "jpg"], default="png")
    s.add_argument("--dpi", type=int, default=150)
    s.add_argument("--pages")
    s.add_argument("-p", "--password", default="")

    s = cmd("images-to-pdf", _cmd_images_to_pdf, "Junta imagens em um PDF", many=True)
    s.add_argument("--page-size", choices=["fit", "A4", "letter"], default="fit")
    s.add_argument("--margin", type=int, default=0)

    s = cmd("to-text", _cmd_to_text, "Extrai o texto de um PDF")
    s.add_argument("-p", "--password", default="")

    s = cmd("convert-image", _cmd_convert_image, "Converte o formato de uma imagem")
    s.add_argument("-f", "--format", required=True, help="png, jpg, webp, bmp, gif, tiff")
    s.add_argument("-q", "--quality", type=int, default=90)

    cmd("office-to-pdf", _cmd_office_to_pdf, "Converte documento Office em PDF (LibreOffice)")
    return p


def _tolerant_streams() -> None:
    """Consoles não-UTF-8 (ex.: cp1252) não podem derrubar a CLI ao imprimir nomes Unicode."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass


def main(argv: list[str] | None = None) -> int:
    _tolerant_streams()
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except LivreConvertError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Erro ao ler/gravar arquivo: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
