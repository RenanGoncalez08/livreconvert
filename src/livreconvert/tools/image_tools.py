"""Operações com imagens (Pillow). Entrada e saída são `bytes`; nada é gravado em disco."""

from __future__ import annotations

import io
import math
import warnings

from PIL import Image, ImageOps

from livreconvert.core.errors import InvalidInputError

SUPPORTED_FORMATS = {"png", "jpg", "jpeg", "webp", "bmp", "gif", "tiff"}

# Nome aceito pela API -> identificador do Pillow.
_PIL_FORMATS = {
    "png": "PNG",
    "jpg": "JPEG",
    "jpeg": "JPEG",
    "webp": "WEBP",
    "bmp": "BMP",
    "gif": "GIF",
    "tiff": "TIFF",
}

# Formatos que podem ser gravados (saída). "MPO" (JPEG de câmera) é regravado como JPEG.
_WRITABLE = {"JPEG", "PNG", "WEBP", "BMP", "GIF", "TIFF"}
_SOURCE_ALIASES = {"MPO": "JPEG"}

# Limite de pixels aceito na entrada e na saída (evita estourar memória / bombas de descompressão).
MAX_PIXELS = 50_000_000

_WHITE = (255, 255, 255)
_WHITE_TRANSPARENT = (255, 255, 255, 0)


def _check_quality(quality: int) -> None:
    if isinstance(quality, bool) or not isinstance(quality, int) or not 1 <= quality <= 95:
        raise InvalidInputError("qualidade deve ser um inteiro entre 1 e 95")


def _has_alpha(img: Image.Image) -> bool:
    return img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info


def _to_8bit(img: Image.Image) -> Image.Image:
    """Reduz imagens de 16/32 bits para 8 bits (sem o clipping que `convert` faria)."""
    if img.mode.startswith("I"):
        img = img.point(lambda v: v / 256)
        return img.convert("L")
    if img.mode == "F":
        return img.convert("L")
    return img


def _flatten_rgb(img: Image.Image) -> Image.Image:
    """Converte para RGB, colando transparência sobre fundo branco."""
    img = _to_8bit(img)
    if _has_alpha(img):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, _WHITE)
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return img.convert("RGB")


def _prepare(img: Image.Image, pil_fmt: str) -> Image.Image:
    """Ajusta o modo da imagem para o que o formato de destino aceita."""
    if pil_fmt in ("JPEG", "BMP"):
        return _flatten_rgb(img)
    if pil_fmt == "WEBP":
        if img.mode in ("RGB", "RGBA"):
            return img
        img = _to_8bit(img)
        return img.convert("RGBA") if _has_alpha(img) else img.convert("RGB")
    if pil_fmt == "PNG" or pil_fmt == "TIFF":
        accepted = {"1", "L", "LA", "P", "RGB", "RGBA"}
        if pil_fmt == "TIFF":
            accepted.add("CMYK")
        if img.mode in accepted:
            return img
    elif pil_fmt == "GIF" and img.mode in ("P", "L"):
        return img
    # Demais modos (CMYK, I, I;16, F, YCbCr...): converte para RGB/RGBA.
    img = _to_8bit(img)
    return img.convert("RGBA") if _has_alpha(img) else img.convert("RGB")


def _load(data: bytes) -> tuple[Image.Image, str]:
    """Abre a imagem, aplica a orientação EXIF e devolve (imagem, formato de origem)."""
    if not data:
        raise InvalidInputError("arquivo de imagem vazio")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as src:
                src_fmt = src.format or ""
                if src.width * src.height > MAX_PIXELS:
                    raise InvalidInputError(
                        f"imagem grande demais (máximo de {MAX_PIXELS // 1_000_000} milhões de pixels)"
                    )
                src.load()
                img = ImageOps.exif_transpose(src)
    except InvalidInputError:
        raise
    except Exception as exc:  # Pillow lança tipos variados para dados corrompidos
        raise InvalidInputError(f"imagem inválida ou corrompida: {exc}") from exc
    if img is None:
        raise InvalidInputError("imagem inválida ou corrompida")
    pil_fmt = _SOURCE_ALIASES.get(src_fmt, src_fmt)
    if pil_fmt not in _WRITABLE:
        raise InvalidInputError(f"formato de imagem não suportado: {src_fmt or 'desconhecido'}")
    return img, pil_fmt


def _encode(img: Image.Image, pil_fmt: str, quality: int = 90) -> bytes:
    """Grava a imagem no formato indicado com opções adequadas a cada formato."""
    opts: dict = {}
    if pil_fmt in ("JPEG", "WEBP"):
        opts["quality"] = quality
    if pil_fmt in ("JPEG", "WEBP", "PNG", "GIF"):
        opts["optimize"] = True
    buf = io.BytesIO()
    img.save(buf, format=pil_fmt, **opts)
    return buf.getvalue()


def convert_image(data: bytes, target_fmt: str, quality: int = 90) -> bytes:
    """Converte a imagem para `target_fmt` (png, jpg, jpeg, webp, bmp, gif, tiff).

    Transparência vira fundo branco em JPEG e BMP. `quality` (1-95) vale para JPEG/WEBP.
    """
    key = str(target_fmt).strip().lower()
    if key not in SUPPORTED_FORMATS:
        raise InvalidInputError(f"formato de destino não suportado: {target_fmt}")
    _check_quality(quality)
    pil_fmt = _PIL_FORMATS[key]
    img, _ = _load(data)
    return _encode(_prepare(img, pil_fmt), pil_fmt, quality)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def resize_image(
    data: bytes,
    width: int | None = None,
    height: int | None = None,
    percent: float | None = None,
    keep_aspect: bool = True,
) -> bytes:
    """Redimensiona a imagem, mantendo o formato de entrada.

    Use `percent` (1-1000) OU `width`/`height`. Com `keep_aspect` e só uma dimensão,
    a outra é calculada pela proporção. Com as duas dimensões, o tamanho é exato.
    """
    has_dims = width is not None or height is not None
    if percent is not None and has_dims:
        raise InvalidInputError("informe percentual ou largura/altura, não ambos")
    if percent is None and not has_dims:
        raise InvalidInputError("informe percentual, largura ou altura")

    img, pil_fmt = _load(data)
    src_w, src_h = img.size

    if percent is not None:
        if not _is_number(percent) or not 1 <= percent <= 1000:
            raise InvalidInputError("percentual deve estar entre 1 e 1000")
        new_w = max(1, round(src_w * percent / 100))
        new_h = max(1, round(src_h * percent / 100))
    else:
        for name, value in (("largura", width), ("altura", height)):
            if value is not None and (not _is_number(value) or value <= 0):
                raise InvalidInputError(f"{name} deve ser um número positivo")
        if (width or 0) > MAX_PIXELS or (height or 0) > MAX_PIXELS:
            raise InvalidInputError("largura/altura grande demais")
        if width is not None and height is not None:
            new_w, new_h = round(width), round(height)
        elif width is not None:
            new_w = round(width)
            new_h = max(1, round(src_h * width / src_w)) if keep_aspect else src_h
        else:
            new_h = round(height)
            new_w = max(1, round(src_w * height / src_h)) if keep_aspect else src_w

    if new_w * new_h > MAX_PIXELS:
        raise InvalidInputError(
            f"tamanho de saída grande demais (máximo de {MAX_PIXELS // 1_000_000} milhões de pixels)"
        )
    resized = img.resize((max(1, new_w), max(1, new_h)), Image.Resampling.LANCZOS)
    return _encode(_prepare(resized, pil_fmt), pil_fmt, 90)


def compress_image(data: bytes, quality: int = 70) -> bytes:
    """Reduz o tamanho do arquivo mantendo o formato.

    JPEG/WEBP são recodificados com `quality` (1-95). PNG usa otimização e, com
    quality < 50, quantização para 256 cores. Se o resultado não for menor,
    devolve os bytes originais.
    """
    _check_quality(quality)
    img, pil_fmt = _load(data)

    if pil_fmt == "PNG" and quality < 50:
        prepared = _prepare(img, "PNG")
        if prepared.mode in ("RGB", "RGBA"):
            prepared = prepared.quantize(colors=256, method=Image.Quantize.FASTOCTREE)
        out = _encode(prepared, pil_fmt)
    else:
        out = _encode(_prepare(img, pil_fmt), pil_fmt, quality)

    return out if len(out) < len(data) else data


def rotate_image(data: bytes, angle: float) -> bytes:
    """Gira a imagem `angle` graus no sentido horário, expandindo a tela. Mantém o formato.

    Áreas novas ficam brancas (ou transparentes, em imagens com alfa).
    """
    if not _is_number(angle):
        raise InvalidInputError("ângulo deve ser um número")
    img, pil_fmt = _load(data)
    if img.mode not in ("RGB", "RGBA"):
        img = _to_8bit(img)
        img = img.convert("RGBA") if _has_alpha(img) else img.convert("RGB")
    fill = _WHITE_TRANSPARENT if img.mode == "RGBA" else _WHITE
    # Pillow gira no sentido anti-horário; por isso o sinal invertido.
    rotated = img.rotate(-angle, expand=True, resample=Image.Resampling.BICUBIC, fillcolor=fill)
    return _encode(_prepare(rotated, pil_fmt), pil_fmt, 90)
