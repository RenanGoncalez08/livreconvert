"""Otimização de PDFs: compressão e reparo."""

from __future__ import annotations

import contextlib
import io

import pikepdf
from pikepdf import Name, PdfImage
from PIL import Image

from livreconvert.core.errors import InvalidInputError
from livreconvert.core.locks import with_qpdf_lock
from livreconvert.core.pdfio import open_pdf, save_pdf

# nível -> (lado maior máximo em px ou None, qualidade JPEG)
_LEVELS: dict[str, tuple[int | None, int]] = {
    "low": (None, 85),
    "medium": (1754, 70),  # ~150 dpi numa página A4
    "high": (1200, 50),  # ~100 dpi numa página A4
}
_MIN_PIXELS = 10_000  # imagens minúsculas não valem o esforço


def _referenced_masks(pdf: pikepdf.Pdf) -> set[tuple[int, int]]:
    """objgen das imagens usadas como /SMask ou /Mask de outras (não mexemos nelas)."""
    masks: set[tuple[int, int]] = set()
    for obj in pdf.objects:
        if isinstance(obj, pikepdf.Stream) and obj.get("/Subtype") == Name.Image:
            for key in ("/SMask", "/Mask"):
                ref = obj.get(key)
                if isinstance(ref, pikepdf.Stream) and ref.objgen != (0, 0):
                    masks.add(ref.objgen)
    return masks


def _recompress_image(obj: pikepdf.Stream, max_side: int | None, quality: int) -> bool:
    """Recodifica uma imagem como JPEG se ficar menor. Devolve True se substituiu."""
    if obj.get("/ImageMask") or "/SMask" in obj or "/Mask" in obj or "/Decode" in obj:
        return False
    if int(obj.get("/Width", 0)) * int(obj.get("/Height", 0)) < _MIN_PIXELS:
        return False
    original_size = len(obj.read_raw_bytes())
    img = PdfImage(obj).as_pil_image()
    if img.mode == "P":
        img = img.convert("RGB")
    if img.mode not in ("RGB", "L"):
        return False
    if max_side and max(img.size) > max_side:
        scale = max_side / max(img.size)
        size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
        img = img.resize(size, Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    jpeg = buf.getvalue()
    if len(jpeg) >= original_size:
        return False
    for key in ("/DecodeParms", "/Decode", "/Filter", "/SMask", "/Mask", "/Intent"):
        if key in obj:
            del obj[key]
    obj.Width, obj.Height = img.width, img.height
    obj.BitsPerComponent = 8
    obj.ColorSpace = Name.DeviceRGB if img.mode == "RGB" else Name.DeviceGray
    obj.write(jpeg, filter=Name.DCTDecode)
    return True


@with_qpdf_lock
def compress_pdf(data: bytes, level: str = "medium") -> bytes:
    """Reduz o tamanho do PDF recomprimindo imagens e streams.

    ``level`` ∈ {low, medium, high}. Nunca devolve algo maior que a entrada: nesse caso
    devolve a entrada intacta. Imagens que não puderem ser processadas são mantidas.
    """
    if level not in _LEVELS:
        raise InvalidInputError("Nível inválido; use low, medium ou high.")
    max_side, quality = _LEVELS[level]
    pdf = open_pdf(data)
    try:
        masks = _referenced_masks(pdf)
        seen: set[tuple[int, int]] = set()
        for obj in list(pdf.objects):
            if not isinstance(obj, pikepdf.Stream) or obj.get("/Subtype") != Name.Image:
                continue
            if obj.objgen in seen or obj.objgen in masks:
                continue
            seen.add(obj.objgen)
            # uma imagem ruim nunca derruba a compressão
            with contextlib.suppress(Exception):
                _recompress_image(obj, max_side, quality)
        out = save_pdf(
            pdf,
            compress_streams=True,
            object_stream_mode=pikepdf.ObjectStreamMode.generate,
            recompress_flate=True,
        )
    except (pikepdf.PdfError, ValueError, OSError) as exc:
        raise InvalidInputError("Não foi possível comprimir este PDF.") from exc
    return out if len(out) < len(data) else data


@with_qpdf_lock
def repair_pdf(data: bytes) -> bytes:
    """Reescreve o PDF com pikepdf (reconstrói xref e estrutura quando possível)."""
    pdf = open_pdf(data)
    try:
        return save_pdf(pdf)
    except (pikepdf.PdfError, ValueError, OSError) as exc:
        raise InvalidInputError("Não foi possível reparar este PDF.") from exc
