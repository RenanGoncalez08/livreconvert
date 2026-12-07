"""Otimização de PDFs: compressão (v2, por DPI efetivo + SSIM) e reparo."""

from __future__ import annotations

import contextlib
import math
import os
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass

import pikepdf
from pikepdf import Array, Dictionary, Name, PdfImage
from PIL import Image

from livreconvert.core.errors import InvalidInputError
from livreconvert.core.locks import with_qpdf_lock
from livreconvert.core.pdf_placement import effective_dpi, image_display_sizes
from livreconvert.core.pdfio import open_pdf, save_pdf
from livreconvert.tools._image_codec import (
    encode_flate_lossless,
    encode_g4,
    encode_jpeg_adaptive,
    is_bitonal,
)
from livreconvert.tools._pdf_cleanup import dedupe_streams, strip_junk


@dataclass(frozen=True)
class Level:
    """Parâmetros de um nível de compressão."""

    target_dpi: int
    downsample_above_dpi: int
    min_ssim: float
    q_min: int
    q_max: int
    bitonal: bool


_LEVELS: dict[str, Level] = {
    "low": Level(300, 450, 0.985, 60, 95, False),
    "medium": Level(150, 225, 0.965, 40, 92, True),
    "high": Level(100, 150, 0.94, 25, 85, True),
}
_MIN_PIXELS = 10_000  # imagens minúsculas não valem o esforço
_MAX_IMAGE_PIXELS = 100_000_000  # acima disso (bomba de descompressão) a imagem fica como está
_MAX_UNSEEN_SIDE = 3000  # imagens que nunca aparecem: só limitamos o lado maior
_DCT_MIN_GAIN = 0.10  # imagem já JPEG só é trocada se ficar >= 10 % menor
_FLATE_LEVEL = 9
_MAX_WORKERS = 4
_MAX_INFLIGHT_PIXELS = 150_000_000  # pixels decodificados simultâneos (memória limitada)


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


def _trivial_decode(obj: pikepdf.Stream) -> bool:
    """True se não há /Decode ou se ele é a identidade ([0 1 0 1 ...])."""
    if "/Decode" not in obj:
        return True
    try:
        values = [float(v) for v in obj.Decode]
    except Exception:  # noqa: BLE001
        return False
    return all(v == float(i % 2) for i, v in enumerate(values))


def _colorspace_kind(obj: pikepdf.Stream) -> str | None:
    """'gray' | 'rgb' | 'cmyk' | 'indexed' | None (espaço não tratado)."""
    cs = obj.get("/ColorSpace")
    if cs is None:
        return None
    try:
        if isinstance(cs, Name):
            return {
                "/DeviceGray": "gray",
                "/CalGray": "gray",
                "/DeviceRGB": "rgb",
                "/CalRGB": "rgb",
                "/DeviceCMYK": "cmyk",
            }.get(str(cs))
        if isinstance(cs, Array) and len(cs) >= 1:
            head = str(cs[0])
            if head in ("/CalGray",):
                return "gray"
            if head in ("/CalRGB",):
                return "rgb"
            if head == "/ICCBased":
                return {1: "gray", 3: "rgb", 4: "cmyk"}.get(int(cs[1].N))
            if head in ("/Indexed", "/I"):
                base = cs[1]
                if isinstance(base, Name) and str(base) in ("/DeviceRGB", "/DeviceGray"):
                    return "indexed"
                if isinstance(base, Array) and str(base[0]) in ("/ICCBased", "/CalRGB", "/CalGray"):
                    return "indexed"
    except Exception:  # noqa: BLE001
        return None
    return None


def _raw_len(stream: pikepdf.Object) -> int:
    return len(stream.read_raw_bytes())


def _scaled(size: tuple[int, int], factor: float) -> tuple[int, int]:
    return max(1, round(size[0] * factor)), max(1, round(size[1] * factor))


def _target_size(
    obj: pikepdf.Stream,
    level: Level,
    display: dict[tuple[int, int], tuple[float, float]],
) -> tuple[int, int]:
    """Tamanho final em pixels pelo DPI efetivo (ou teto de 3000 px se nunca aparece)."""
    w, h = int(obj.Width), int(obj.Height)
    shown = display.get(obj.objgen)
    if shown is None:
        longest = max(w, h)
        if longest > _MAX_UNSEEN_SIDE:
            return _scaled((w, h), _MAX_UNSEEN_SIDE / longest)
        return w, h
    dpi = effective_dpi(w, h, shown)
    if math.isfinite(dpi) and dpi > level.downsample_above_dpi:
        return _scaled((w, h), level.target_dpi / dpi)
    return w, h


def _output_colorspace(obj: pikepdf.Stream, mode: str) -> object:
    """Mantém um /ICCBased com o mesmo número de canais; senão Device*."""
    channels = {"L": 1, "RGB": 3, "CMYK": 4}[mode]
    cs = obj.get("/ColorSpace")
    if isinstance(cs, Array) and len(cs) == 2 and str(cs[0]) == "/ICCBased":
        with contextlib.suppress(Exception):
            if int(cs[1].N) == channels:
                return cs
    return {"L": Name.DeviceGray, "RGB": Name.DeviceRGB, "CMYK": Name.DeviceCMYK}[mode]


@dataclass
class _Job:
    """Uma imagem preparada (fase serial) para ser codificada (fase paralela)."""

    obj: pikepdf.Stream
    img: Image.Image | None
    orig_size: tuple[int, int]
    new_size: tuple[int, int]
    old_size: int
    was_dct: bool
    drop_alpha: bool
    allow_g4: bool
    smask: pikepdf.Stream | None
    alpha: Image.Image | None
    smask_wh: tuple[int, int]
    smask_old_size: int
    pixels: int


@dataclass
class _Encoded:
    """Resultado da codificação de um _Job (só bytes e metadados; sem objetos pikepdf)."""

    data: bytes
    g4_used: bool
    size: tuple[int, int]
    mode: str
    smask_flate: bytes | None
    smask_size: tuple[int, int]


def _prepare_smask(
    smask: pikepdf.Stream | None,
) -> tuple[Image.Image | None, tuple[int, int], int]:
    """Decodifica o SMask (serial, usa pikepdf). Devolve (alfa L | None, (w, h), bytes crus)."""
    if smask is None:
        return None, (0, 0), 0
    try:
        sw, sh = int(smask.get("/Width", 0)), int(smask.get("/Height", 0))
        if "/Matte" in smask or not _trivial_decode(smask) or sw * sh > _MAX_IMAGE_PIXELS:
            return None, (sw, sh), 0
        alpha = PdfImage(smask).as_pil_image()
        return alpha, (sw, sh), _raw_len(smask)
    except Exception:  # noqa: BLE001 - SMask ruim: mantém o original
        return None, (0, 0), 0


def _prepare_image(
    obj: pikepdf.Stream,
    level: Level,
    display: dict[tuple[int, int], tuple[float, float]],
) -> _Job | None:
    """Fase serial: valida e lê os dados da imagem (precisa de pikepdf/qpdf)."""
    if obj.get("/ImageMask") or not _trivial_decode(obj):
        return None
    mask = obj.get("/Mask")
    if isinstance(mask, Array):  # color key
        return None
    w, h = int(obj.get("/Width", 0)), int(obj.get("/Height", 0))
    if w * h < _MIN_PIXELS or w * h > _MAX_IMAGE_PIXELS:
        return None
    kind = _colorspace_kind(obj)
    if kind is None:
        return None
    smask = obj.get("/SMask")
    if smask is not None and not isinstance(smask, pikepdf.Stream):
        return None

    was_dct = Name.DCTDecode in _filters(obj)
    if kind == "cmyk" and was_dct and b"Adobe" in obj.read_raw_bytes()[:512]:
        return None  # CMYK Adobe (invertido): semântica ambígua entre decodificadores
    old_size = _raw_len(obj)
    img = PdfImage(obj).as_pil_image()
    alpha, smask_wh, smask_old_size = _prepare_smask(smask)
    return _Job(
        obj=obj,
        img=img,
        orig_size=(w, h),
        new_size=_target_size(obj, level, display),
        old_size=old_size,
        was_dct=was_dct,
        drop_alpha=smask is not None or isinstance(mask, pikepdf.Stream),
        allow_g4=level.bitonal and smask is None,
        smask=smask,
        alpha=alpha,
        smask_wh=smask_wh,
        smask_old_size=smask_old_size,
        pixels=w * h + smask_wh[0] * smask_wh[1],
    )


def _encode_smask(
    alpha: Image.Image, old_size: int, new_size: tuple[int, int]
) -> bytes | None:
    """Alfa sem perdas (Flate) na resolução nova; None se não ficar menor que o original."""
    if alpha.mode != "L":
        alpha = alpha.convert("L")
    if alpha.size != new_size:
        alpha = alpha.resize(new_size, Image.LANCZOS)
    flate = encode_flate_lossless(alpha)
    return flate if len(flate) < old_size else None


def _encode_image(job: _Job, level: Level) -> _Encoded | None:
    """Fase paralela: só Pillow/numpy/zlib, sem tocar em pikepdf. Qualquer erro -> None."""
    try:
        img = job.img
        assert img is not None
        if img.mode in ("RGBA", "LA") and job.drop_alpha:
            # pikepdf junta SMask/Mask como canal alfa; o alfa continua no objeto original
            img = img.convert("RGB" if img.mode == "RGBA" else "L")
        if img.mode == "P":
            img = img.convert("RGB")
        if img.mode == "1":
            img = img.convert("L")
        if img.mode not in ("L", "RGB", "CMYK"):
            return None

        use_g4 = job.allow_g4 and is_bitonal(img)
        if job.new_size != img.size:
            img = img.resize(job.new_size, Image.LANCZOS)

        data: bytes | None = None
        g4_used = False
        if use_g4:
            data = encode_g4(img)
            g4_used = data is not None
        if data is None:
            gain = _DCT_MIN_GAIN if job.was_dct else 0.0
            keep = job.old_size + (job.smask_old_size if job.alpha is not None else 0)
            data, _q = encode_jpeg_adaptive(
                img, level.min_ssim, level.q_min, level.q_max, must_beat=keep * (1.0 - gain)
            )

        smask_flate = None
        smask_size = (0, 0)
        if job.alpha is not None:
            with contextlib.suppress(Exception):
                smask_size = _scaled_smask(job.smask_wh, job.orig_size, img.size)
                smask_flate = _encode_smask(job.alpha, job.smask_old_size, smask_size)
        return _Encoded(data, g4_used, img.size, img.mode, smask_flate, smask_size)
    except Exception:  # noqa: BLE001 - uma imagem ruim nunca derruba a compressão
        return None
    finally:
        job.img = None  # libera os pixels decodificados
        job.alpha = None


def _apply_image(pdf: pikepdf.Pdf, job: _Job, enc: _Encoded) -> bool:
    """Fase serial: grava no PDF se ficou menor. Devolve True se substituiu."""
    obj = job.obj
    g4_used = enc.g4_used
    gain_needed = _DCT_MIN_GAIN if job.was_dct and not g4_used else 0.0
    old_total = job.old_size
    new_total = len(enc.data)
    if enc.smask_flate is not None:
        old_total += job.smask_old_size
        new_total += len(enc.smask_flate)
    if new_total >= old_total * (1.0 - gain_needed):
        return False

    new_smask = None
    if enc.smask_flate is not None:
        new_smask = pdf.make_stream(
            enc.smask_flate,
            Type=Name.XObject,
            Subtype=Name.Image,
            Width=enc.smask_size[0],
            Height=enc.smask_size[1],
            ColorSpace=Name.DeviceGray,
            BitsPerComponent=8,
            Filter=Name.FlateDecode,
        )

    width, height = enc.size
    colorspace = Name.DeviceGray if g4_used else _output_colorspace(obj, enc.mode)
    for key in ("/DecodeParms", "/Decode", "/Filter", "/DL"):
        if key in obj:
            del obj[key]
    obj.Width, obj.Height = width, height
    obj.ColorSpace = colorspace
    if g4_used:
        obj.BitsPerComponent = 1
        obj.write(
            enc.data,
            filter=Name.CCITTFaxDecode,
            decode_parms=Dictionary(K=-1, Columns=width, Rows=height, BlackIs1=False),
        )
    else:
        obj.BitsPerComponent = 8
        obj.write(enc.data, filter=Name.DCTDecode)
        if enc.mode == "CMYK":
            # Pillow grava JPEG CMYK invertido (Adobe APP14): /Decode compensa
            obj.Decode = Array([1, 0, 1, 0, 1, 0, 1, 0])
    if new_smask is not None:
        obj.SMask = new_smask
    return True


def _filters(obj: pikepdf.Stream) -> list[Name]:
    f = obj.get("/Filter")
    if f is None:
        return []
    if isinstance(f, Name):
        return [f]
    return list(f)


def _scaled_smask(
    smask_wh: tuple[int, int], old: tuple[int, int], new: tuple[int, int]
) -> tuple[int, int]:
    """Tamanho novo do SMask: mesma escala aplicada à imagem base."""
    if new == old:
        return smask_wh
    return _scaled(smask_wh, new[0] / old[0])


def _set_flate_level(level: int) -> None:
    with contextlib.suppress(Exception):
        pikepdf.settings.set_flate_compression_level(level)


def _default_workers() -> int:
    return max(1, min(_MAX_WORKERS, os.cpu_count() or 1))


def _recompress_all(pdf: pikepdf.Pdf, params: Level, workers: int) -> None:
    """Fases: (a) serial: lê imagens; (b) paralela: reamostra/codifica; (c) serial: grava.

    Os resultados são aplicados na ordem dos objetos, então a saída não depende de ``workers``.
    A memória é limitada: no máx. ~``_MAX_INFLIGHT_PIXELS`` de pixels decodificados em voo.
    """
    try:
        display = image_display_sizes(pdf)
    except Exception:  # noqa: BLE001
        display = {}
    masks = _referenced_masks(pdf)
    seen: set[tuple[int, int]] = set()
    pending: deque[tuple[_Job, Future[_Encoded | None]]] = deque()
    inflight = 0
    pool = ThreadPoolExecutor(max_workers=workers) if workers > 1 else None

    def drain_one() -> None:
        nonlocal inflight
        job, fut = pending.popleft()
        inflight -= job.pixels
        enc = fut.result()
        if enc is not None:
            with contextlib.suppress(Exception):
                _apply_image(pdf, job, enc)

    try:
        for obj in list(pdf.objects):
            if not isinstance(obj, pikepdf.Stream) or obj.get("/Subtype") != Name.Image:
                continue
            if obj.objgen in seen or obj.objgen in masks:
                continue
            seen.add(obj.objgen)
            job = None
            with contextlib.suppress(Exception):  # uma imagem ruim nunca derruba a compressão
                job = _prepare_image(obj, params, display)
            if job is None:
                continue
            while pending and inflight + job.pixels > _MAX_INFLIGHT_PIXELS:
                drain_one()
            inflight += job.pixels
            if pool is None:
                fut: Future[_Encoded | None] = Future()
                fut.set_result(_encode_image(job, params))
            else:
                fut = pool.submit(_encode_image, job, params)
            pending.append((job, fut))
            if pool is None:
                drain_one()
        while pending:
            drain_one()
    finally:
        if pool is not None:
            pool.shutdown(wait=True, cancel_futures=True)


@with_qpdf_lock
def compress_pdf(data: bytes, level: str = "medium", *, _workers: int | None = None) -> bytes:
    """Reduz o tamanho do PDF: reamostra por DPI efetivo, recodifica imagens e limpa.

    ``level`` ∈ {low, medium, high}. Nunca devolve algo maior que a entrada: nesse caso
    devolve a entrada intacta. Imagens que não puderem ser processadas são mantidas.
    ``_workers`` (interno/testes): threads de codificação; 1 = sequencial. Mesma saída.
    """
    if level not in _LEVELS:
        raise InvalidInputError("Nível inválido; use low, medium ou high.")
    params = _LEVELS[level]
    workers = _default_workers() if _workers is None else max(1, _workers)
    pdf = open_pdf(data)
    try:
        with contextlib.suppress(Exception):
            dedupe_streams(pdf)  # imagens idênticas viram uma só (processada uma vez)
        _recompress_all(pdf, params, workers)
        with contextlib.suppress(Exception):
            dedupe_streams(pdf)
        with contextlib.suppress(Exception):
            strip_junk(pdf)
        _set_flate_level(_FLATE_LEVEL)
        try:
            out = save_pdf(
                pdf,
                compress_streams=True,
                object_stream_mode=pikepdf.ObjectStreamMode.generate,
                recompress_flate=True,
            )
        finally:
            _set_flate_level(-1)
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
