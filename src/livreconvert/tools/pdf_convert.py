"""Conversões de PDF: PDF -> imagens, imagens -> PDF, PDF -> texto."""

from __future__ import annotations

import io
import warnings

import pypdf
import pypdfium2
from PIL import Image, ImageOps
from reportlab.lib.pagesizes import A4, landscape, letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from ..core.errors import InvalidInputError, PasswordError
from ..core.locks import PDFIUM_LOCK, QPDF_LOCK
from ..core.pages import parse_page_spec
from ..core.pdfio import open_pdf
from .image_tools import MAX_PIXELS

_IMAGE_FORMATS = {"png": ("PNG", "png"), "jpg": ("JPEG", "jpg"), "jpeg": ("JPEG", "jpg")}
_PAGE_SIZES = {"a4": A4, "letter": letter}
_DPI_RANGE = (36, 600)
_MARGIN_RANGE = (0, 200)


def pdf_to_images(
    data: bytes,
    fmt: str = "png",
    dpi: int = 150,
    spec: str | None = None,
    password: str = "",
) -> list[tuple[str, bytes]]:
    """Renderiza páginas do PDF como imagens PNG ou JPEG.

    ``fmt`` é "png", "jpg" ou "jpeg" (sem diferença de case). ``dpi`` vai de 36 a 600.
    ``spec`` é um intervalo 1-based ("1-3,5"); ``None`` renderiza todas as páginas.
    Devolve ``[("page_001.png", bytes), ...]`` com o número 1-based da página no nome.
    """
    key = fmt.lower() if isinstance(fmt, str) else ""
    if key not in _IMAGE_FORMATS:
        raise InvalidInputError(f"Formato de imagem inválido: {fmt!r} (use png ou jpg).")
    lo, hi = _DPI_RANGE
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not lo <= dpi <= hi:
        raise InvalidInputError(f"DPI deve ser um inteiro entre {lo} e {hi}.")

    pil_format, ext = _IMAGE_FORMATS[key]
    # ordem de travas: QPDF_LOCK sempre antes de PDFIUM_LOCK (core/locks.py)
    with QPDF_LOCK, open_pdf(data, password) as pdf:
        indices = parse_page_spec(spec, len(pdf.pages))

    with PDFIUM_LOCK:  # bug 013: PDFium não é thread-safe
        try:
            doc = pypdfium2.PdfDocument(data, password=password or None)
        except pypdfium2.PdfiumError as exc:
            raise InvalidInputError("Não foi possível abrir o PDF para renderizar.") from exc
        try:
            out: list[tuple[str, bytes]] = []
            for index in indices:
                page = doc[index]
                try:
                    pw, ph = page.get_size()
                    scale = dpi / 72
                    if pw * scale * ph * scale > MAX_PIXELS:
                        raise InvalidInputError(
                            f"Página {index + 1} gera imagem grande demais com {dpi} dpi; "
                            "reduza o DPI."
                        )
                    img = page.render(scale=dpi / 72).to_pil()
                finally:
                    page.close()
                if pil_format == "JPEG":
                    img = img.convert("RGB")
                buf = io.BytesIO()
                if pil_format == "JPEG":
                    img.save(buf, format="JPEG", quality=90)
                else:
                    img.save(buf, format="PNG")
                out.append((f"page_{index + 1:03d}.{ext}", buf.getvalue()))
            return out
        finally:
            doc.close()


def _load_image(index: int, data: bytes) -> Image.Image:
    """Abre uma imagem, aplica EXIF e converte para RGB (fundo branco onde há transparência)."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as raw:
                if raw.width * raw.height > MAX_PIXELS:
                    raise InvalidInputError(
                        f"Imagem {index} grande demais "
                        f"(máximo de {MAX_PIXELS // 1_000_000} milhões de pixels)."
                    )
                img = ImageOps.exif_transpose(raw)
                img.load()
    except InvalidInputError:
        raise
    except Exception as exc:  # Pillow levanta tipos variados para dados inválidos
        raise InvalidInputError(f"Imagem {index} inválida ou não suportada.") from exc

    try:
        has_alpha = img.mode in ("RGBA", "LA") or (
            img.mode == "P" and "transparency" in img.info
        )
        if has_alpha:
            rgba = img.convert("RGBA")
            background = Image.new("RGB", rgba.size, (255, 255, 255))
            background.paste(rgba, mask=rgba.getchannel("A"))
            return background
        return img.convert("RGB")
    except (OSError, ValueError) as exc:
        raise InvalidInputError(f"Não foi possível converter a imagem {index}.") from exc


def images_to_pdf(
    images: list[bytes],
    page_size: str = "fit",
    margin: int = 0,
) -> bytes:
    """Monta um PDF com uma página por imagem.

    ``page_size="fit"`` faz a página do tamanho da imagem (1 px = 1 pt) mais a margem.
    ``"A4"`` e ``"letter"`` (sem diferença de case) usam o papel indicado, em paisagem quando a
    imagem é mais larga que alta, com a imagem centralizada e ajustada mantendo a proporção.
    ``margin`` é em pontos, de 0 a 200.
    """
    if not images:
        raise InvalidInputError("Nenhuma imagem informada.")
    key = page_size.lower() if isinstance(page_size, str) else ""
    if key != "fit" and key not in _PAGE_SIZES:
        raise InvalidInputError(
            f"Tamanho de página inválido: {page_size!r} (use fit, A4 ou letter)."
        )
    lo, hi = _MARGIN_RANGE
    if isinstance(margin, bool) or not isinstance(margin, int | float):
        raise InvalidInputError("Margem deve ser um número.")
    if not lo <= margin <= hi:
        raise InvalidInputError(f"Margem deve ficar entre {lo} e {hi} pt.")

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for number, data in enumerate(images, start=1):
        img = _load_image(number, data)
        w, h = img.size
        reader = ImageReader(img)
        if key == "fit":
            page_w, page_h = w + 2 * margin, h + 2 * margin
            draw_w, draw_h = w, h
            x, y = margin, margin
        else:
            base = _PAGE_SIZES[key]
            page_w, page_h = landscape(base) if w > h else base
            avail_w, avail_h = page_w - 2 * margin, page_h - 2 * margin
            scale = min(avail_w / w, avail_h / h)
            draw_w, draw_h = w * scale, h * scale
            x = (page_w - draw_w) / 2
            y = (page_h - draw_h) / 2
        c.setPageSize((page_w, page_h))
        c.drawImage(reader, x, y, width=draw_w, height=draw_h)
        c.showPage()
    c.save()
    return buf.getvalue()


def _normalize_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _pypdf_page_text(data: bytes, password: str, index: int) -> str:
    """Fallback página a página (só usado quando o PDFium falha numa página)."""
    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            reader.decrypt(password or "")
        return _normalize_text(reader.pages[index].extract_text() or "")
    except Exception:  # noqa: BLE001 - pypdf levanta tipos variados; página vira vazia
        return ""


def pdf_to_text(data: bytes, password: str = "") -> str:
    """Extrai o texto de todas as páginas, separadas por ``\\f``.

    Usa pypdfium2 (rápido e sem o limite de tokens do pypdf, bug 011); se o PDFium falhar numa
    página, cai para o pypdf só naquela página.
    """
    with QPDF_LOCK:  # ordem de travas: QPDF_LOCK antes de PDFIUM_LOCK
        with open_pdf(data, password):
            pass  # valida o arquivo e a senha; erros já vêm traduzidos
        with PDFIUM_LOCK:  # bug 013
            try:
                doc = pypdfium2.PdfDocument(data, password=password or None)
            except pypdfium2.PdfiumError as exc:
                if "assword" in str(exc):
                    raise PasswordError(
                        "PDF protegido por senha." if not password else "Senha incorreta."
                    ) from exc
                return _pypdf_all_pages(data, password)
            try:
                texts: list[str] = []
                for index in range(len(doc)):
                    try:
                        page = doc[index]
                        try:
                            textpage = page.get_textpage()
                            try:
                                texts.append(_normalize_text(textpage.get_text_range()))
                            finally:
                                textpage.close()
                        finally:
                            page.close()
                    except Exception:  # noqa: BLE001 - PdfiumError e afins: tenta o pypdf
                        texts.append(_pypdf_page_text(data, password, index))
                return "\f".join(texts)
            finally:
                doc.close()


def _pypdf_all_pages(data: bytes, password: str) -> str:
    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            reader.decrypt(password or "")
        return "\f".join(_normalize_text(p.extract_text() or "") for p in reader.pages)
    except Exception as exc:  # pypdf levanta tipos variados para PDFs malformados
        raise InvalidInputError("Não foi possível extrair o texto do PDF.") from exc
