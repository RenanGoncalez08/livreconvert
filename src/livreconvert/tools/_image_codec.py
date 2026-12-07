"""Codecs de imagem usados pela compressão de PDF (SSIM, JPEG adaptativo, G4, Flate).

Puro: só bytes/objetos PIL em memória, sem rede nem disco.
"""

from __future__ import annotations

import contextlib
import io
import struct
import zlib

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from PIL import Image

from livreconvert.core.errors import InvalidInputError

_MAX_SIDE = 512  # SSIM medido em no máx. 512 px no lado maior (era 768; bug 020)
_TINY_SIDE = 64  # abaixo disso (ou < _TINY_PIXELS) não vale buscar: qualidade fixa
_TINY_PIXELS = 4096
_OPTIMIZE_SAVING_FLOOR = 0.85
_WIN = 11
_SIGMA = 1.5


def _gauss_kernel(size: int, sigma: float) -> np.ndarray:
    x = np.arange(size, dtype=np.float64) - (size - 1) / 2.0
    k = np.exp(-(x**2) / (2 * sigma**2))
    return k / k.sum()


def _filter_valid(arr: np.ndarray, k: np.ndarray) -> np.ndarray:
    """Convolução separável gaussiana, região 'valid' (janelas deslizantes + produto matricial)."""
    n = len(k)
    horizontal = sliding_window_view(arr, n, axis=1) @ k
    return sliding_window_view(horizontal, n, axis=0) @ k


def _to_luma(img: Image.Image) -> Image.Image:
    if img.mode == "L":
        return img
    if img.mode in ("RGB", "RGBA", "CMYK", "1", "P", "LA", "I;16", "I", "F"):
        try:
            return img.convert("RGB").convert("L") if img.mode != "1" else img.convert("L")
        except Exception as exc:  # pragma: no cover - defensivo
            raise InvalidInputError("Imagem em modo não suportado.") from exc
    raise InvalidInputError(f"Modo de imagem não suportado: {img.mode}")


class _SsimRef:
    """Referência pré-processada: estatísticas de `a` calculadas uma vez para vários `b`."""

    def __init__(self, a: Image.Image) -> None:
        ga = _to_luma(a)
        self._size = ga.size
        longest = max(ga.size)
        self._small: tuple[int, int] | None = None
        if longest > _MAX_SIDE:
            s = _MAX_SIDE / longest
            self._small = (max(1, round(ga.width * s)), max(1, round(ga.height * s)))
            ga = ga.resize(self._small, Image.BOX)
        self._tiny = min(ga.height, ga.width) < _WIN
        # float32 (metade da banda de memória): erro ~1e-2 em variâncias de até 65025, contra
        # C2 = 58; irrelevante para o SSIM. Imagem minúscula: float64 (custo desprezível).
        self._dtype = np.float64 if self._tiny else np.float32
        self._x = np.asarray(ga, dtype=self._dtype)
        self._k = _gauss_kernel(_WIN, _SIGMA).astype(self._dtype)
        if not self._tiny:
            self._mx = _filter_valid(self._x, self._k)
            self._sxx = _filter_valid(self._x * self._x, self._k) - self._mx * self._mx

    def score_jpeg(self, data: bytes) -> float:
        """SSIM de um JPEG candidato, decodificado em escala reduzida (modo draft) se der."""
        with Image.open(io.BytesIO(data)) as dec:
            if self._small is not None:
                # DCT scaling (1/2, 1/4, 1/8) decodifica muito mais rápido; o tamanho resultante
                # ainda é >= _small e é reduzido com o mesmo filtro BOX da referência.
                # RGB -> L já na decodificação (luminância; é só o que o SSIM usa).
                mode = "L" if dec.mode in ("RGB", "L") else dec.mode
                with contextlib.suppress(Exception):
                    dec.draft(mode, self._small)
            dec.load()
            return self.score(_as_rgb_for_ssim(dec))

    def score(self, b: Image.Image) -> float:
        gb = _to_luma(b)
        target = self._small or self._size
        if gb.size != target:
            gb = gb.resize(target, Image.BOX if self._small else Image.BILINEAR)
        x = self._x
        y = np.asarray(gb, dtype=self._dtype)
        c1 = (0.01 * 255) ** 2
        c2 = (0.03 * 255) ** 2
        if self._tiny:
            # imagem minúscula: SSIM global
            mx, my = x.mean(), y.mean()
            vx, vy = x.var(), y.var()
            cov = ((x - mx) * (y - my)).mean()
            val = ((2 * mx * my + c1) * (2 * cov + c2)) / ((mx**2 + my**2 + c1) * (vx + vy + c2))
            return float(min(1.0, max(-1.0, val)))
        k = self._k
        mx, sxx = self._mx, self._sxx
        my = _filter_valid(y, k)
        syy = _filter_valid(y * y, k) - my * my
        sxy = _filter_valid(x * y, k) - mx * my
        num = (2 * mx * my + c1) * (2 * sxy + c2)
        den = (mx * mx + my * my + c1) * (sxx + syy + c2)
        return float(min(1.0, (num / den).mean(dtype=np.float64)))


def ssim(a: Image.Image, b: Image.Image) -> float:
    """SSIM médio na luminância (janela gaussiana 11/1.5)."""
    return _SsimRef(a).score(b)


def _as_rgb_for_ssim(img: Image.Image) -> Image.Image:
    return img.convert("RGB") if img.mode == "CMYK" else img


def _jpeg(img: Image.Image, q: int, *, fast: bool = False) -> bytes:
    """JPEG com a qualidade ``q``. ``fast``: baseline sem optimize/progressive (2-3x mais rápido,
    mesmos coeficientes quantizados, logo mesmo SSIM; só o tamanho final é ~5-10 % maior)."""
    subsampling = 0 if q >= 90 else 2
    if not fast:
        try:
            buf = io.BytesIO()
            img.save(
                buf,
                format="JPEG",
                quality=q,
                optimize=True,
                progressive=True,
                subsampling=subsampling,
            )
            return buf.getvalue()
        except OSError:
            pass  # buffer do Pillow (w*h bytes) estoura em imagens muito ruidosas (bug 017)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=q, subsampling=subsampling)
    return buf.getvalue()


def encode_jpeg_adaptive(
    img: Image.Image,
    min_ssim: float,
    q_min: int,
    q_max: int,
    must_beat: float | None = None,
) -> tuple[bytes, int]:
    """Menor qualidade JPEG em [q_min, q_max] com SSIM >= min_ssim (busca binária).

    Atalhos que evitam SSIM inútil (bug 020):
    * imagem minúscula (< 64 px de lado ou < 4096 px): qualidade fixa no meio da faixa;
    * ``must_beat``: se até a codificação em ``q_min`` (a menor possível) não for menor que
      esse número de bytes, o chamador vai descartar o resultado de qualquer forma; devolve
      a de ``q_min`` sem medir SSIM.
    """
    if img.mode not in ("L", "RGB", "CMYK"):
        raise InvalidInputError(f"Modo de imagem não suportado para JPEG: {img.mode}")
    q_min = max(1, min(q_min, q_max))
    q_max = min(100, q_max)
    cache: dict[tuple[int, bool], bytes] = {}

    def enc(q: int, fast: bool = False) -> bytes:
        key = (q, fast)
        if key not in cache:
            try:
                cache[key] = _jpeg(img, q, fast=fast)
            except Exception as exc:
                raise InvalidInputError("Falha ao codificar imagem em JPEG.") from exc
        return cache[key]

    if img.width < _TINY_SIDE or img.height < _TINY_SIDE or img.width * img.height < _TINY_PIXELS:
        mid = (q_min + q_max) // 2
        return enc(mid), mid
    # optimize+progressive economiza < 15 % sobre o baseline: margem para não descartar à toa
    if must_beat is not None and len(enc(q_min, True)) * _OPTIMIZE_SAVING_FLOOR >= must_beat:
        return enc(q_min), q_min

    scorer = _SsimRef(_as_rgb_for_ssim(img))

    def ok(q: int) -> bool:
        # a busca usa o JPEG baseline (rápido); só o vencedor é codificado com optimize
        return scorer.score_jpeg(enc(q, True)) >= min_ssim

    # q_max é o teto: assumido OK até a primeira falha; só então é medido (se nem ele passar,
    # devolve q_max). Imagem que passa (caso comum) economiza 1 de 5 medições de SSIM; a que
    # falha em q_max custa 2 medições em vez de 1 (bug 020).
    lo, hi = q_min, q_max
    best = q_max
    top_checked = False
    for _ in range(4):
        if lo >= hi:
            break
        mid = (lo + hi) // 2
        if ok(mid):
            best = hi = mid
        else:
            if not top_checked:
                top_checked = True
                if not ok(q_max):
                    return enc(q_max), q_max
            lo = mid + 1
    return enc(best), best


def is_bitonal(img: Image.Image) -> bool:
    """True se for preto-e-branco (>=200x200, sem cor, >=99,5% dos pixels extremos)."""
    if img.width < 200 or img.height < 200:
        return False
    if img.mode == "1":
        return True
    if img.mode not in ("L", "RGB", "CMYK", "P", "RGBA", "LA"):
        return False
    try:
        rgb = img.convert("RGB")
    except Exception:  # noqa: BLE001 - qualquer falha vira "não é bitonal"/None
        return False
    arr = np.asarray(rgb)
    spread = arr.max(axis=2).astype(np.int16) - arr.min(axis=2).astype(np.int16)
    if float((spread < 24).mean()) < 0.99:
        return False
    if float((spread >= 48).mean()) > 0.0002:  # carimbo/logo colorido pequeno: não perder a cor
        return False
    lum = np.asarray(rgb.convert("L"))
    extreme = (lum < 48) | (lum > 207)
    return float(extreme.mean()) >= 0.995


def _tiff_strip(data: bytes) -> bytes:
    """Extrai os bytes crus da única faixa de um TIFF (little ou big endian)."""
    bo = "<" if data[:2] == b"II" else ">"
    ifd = struct.unpack(bo + "I", data[4:8])[0]
    n = struct.unpack(bo + "H", data[ifd : ifd + 2])[0]
    sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8}
    fmts = {1: "B", 3: "H", 4: "I"}
    tags: dict[int, list[int]] = {}
    for i in range(n):
        e = ifd + 2 + 12 * i
        tag, typ, cnt = struct.unpack(bo + "HHI", data[e : e + 8])
        if typ not in fmts:
            continue
        total = sizes[typ] * cnt
        if total <= 4:
            raw = data[e + 8 : e + 8 + total]
        else:
            off = struct.unpack(bo + "I", data[e + 8 : e + 12])[0]
            raw = data[off : off + total]
        tags[tag] = list(struct.unpack(bo + fmts[typ] * cnt, raw))
    offs, counts = tags[273], tags[279]
    if len(offs) != 1 or len(counts) != 1:
        raise ValueError("TIFF com mais de uma faixa")
    return data[offs[0] : offs[0] + counts[0]]


def encode_g4(img: Image.Image) -> bytes | None:
    """Fluxo CCITT G4 cru para /CCITTFaxDecode (K=-1, BlackIs1=false). Falha -> None."""
    try:
        # Pillow grava TIFF 1 bit com Photometric=BlackIsZero (1), e o libtiff codifica
        # os bits 1 (brancos) como "runs pretos" do G4. Para o PDF (BlackIs1=false:
        # runs pretos = pixel preto) invertemos antes de gravar. Coberto por teste
        # que renderiza o PDF com pdfium.
        bw = img.convert("L").point(lambda v: 0 if v >= 128 else 255).convert("1")
        buf = io.BytesIO()
        bw.save(
            buf,
            format="TIFF",
            compression="group4",
            tiffinfo={278: bw.height},
        )
        raw = _tiff_strip(buf.getvalue())
        return raw or None
    except Exception:  # noqa: BLE001 - qualquer falha vira "não é bitonal"/None
        return None


def encode_flate_lossless(img: Image.Image) -> bytes:
    """zlib nível 9 dos pixels crus (modos L/RGB/CMYK)."""
    if img.mode not in ("L", "RGB", "CMYK"):
        raise InvalidInputError(f"Modo de imagem não suportado: {img.mode}")
    return zlib.compress(img.tobytes(), 9)
