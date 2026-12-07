"""Bug 020: `compress_pdf` levava minutos em PDFs com centenas de imagens.

Um PDF real (24 MB, 786 imagens, nível low) levava 154 s numa thread só: ~2/3 do tempo era SSIM
(5 medições por imagem em até 768 px, com o candidato decodificado em tamanho cheio), o resto
codificação JPEG com optimize/progressive em *todos* os candidatos. Correções: SSIM em <= 512 px
(float32) com o candidato decodificado em escala reduzida (JPEG draft), busca com JPEG baseline
(só o vencedor é otimizado), atalhos (imagem minúscula, ganho impossível), q_max presumido OK
até a primeira falha, e codificação em ThreadPoolExecutor (leitura/gravação seguem seriais sob o
lock do qpdf). Asserções por contagem de chamadas (determinísticas), não por tempo.
"""

from __future__ import annotations

import io
import threading

import numpy as np
import pikepdf
import pytest
from pikepdf import Name
from PIL import Image

from livreconvert.tools import _image_codec as codec
from livreconvert.tools import pdf_optimize as po

pytestmark = pytest.mark.regression

N = 200
W, H = 160, 120


def _photo(seed: int) -> bytes:
    rng = np.random.default_rng(seed)
    small = rng.integers(0, 256, (H // 30 + 2, W // 30 + 2, 3), dtype=np.uint8)
    base = Image.fromarray(small).resize((W, H), Image.BICUBIC)
    arr = np.asarray(base).astype(np.int16) + rng.integers(-4, 5, (H, W, 3))
    return np.clip(arr, 0, 255).astype(np.uint8).tobytes()


@pytest.fixture(scope="module")
def many_images_pdf() -> bytes:
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(595, 842))
    xobjs = pikepdf.Dictionary()
    content = b""
    for i in range(N):
        xobjs[f"/Im{i}"] = pdf.make_stream(
            _photo(i),
            Type=Name.XObject,
            Subtype=Name.Image,
            Width=W,
            Height=H,
            ColorSpace=Name.DeviceRGB,
            BitsPerComponent=8,
        )
        content += f"q 80 0 0 60 {5 + (i % 7) * 82} {5 + (i // 7) * 29} cm /Im{i} Do Q\n".encode()
    pdf.pages[0].Resources = pikepdf.Dictionary(XObject=xobjs)
    pdf.pages[0].Contents = pdf.make_stream(content)
    buf = io.BytesIO()
    pdf.save(buf, compress_streams=True)
    return buf.getvalue()


def _streams(data: bytes) -> list[bytes]:
    with pikepdf.open(io.BytesIO(data)) as pdf:
        return [
            o.read_raw_bytes()
            for o in pdf.objects
            if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == Name.Image
        ]


def test_ssim_score_calls_per_image_bounded(many_images_pdf, monkeypatch):
    calls = {"n": 0}
    real = codec._SsimRef.score
    lock = threading.Lock()

    def counting(self, b):
        with lock:
            calls["n"] += 1
        return real(self, b)

    monkeypatch.setattr(codec._SsimRef, "score", counting)
    out = po.compress_pdf(many_images_pdf, "low")
    assert len(out) < len(many_images_pdf)
    assert calls["n"] <= 4 * N  # antes: 5 por imagem


def test_encoding_runs_on_several_threads(many_images_pdf, monkeypatch):
    if (po._default_workers()) < 2:
        pytest.skip("máquina de 1 CPU")
    threads: set[int] = set()
    real = po._encode_image

    def spy(job, level):
        threads.add(threading.get_ident())
        return real(job, level)

    monkeypatch.setattr(po, "_encode_image", spy)
    po.compress_pdf(many_images_pdf, "low")
    assert len(threads) >= 2
    assert threading.get_ident() not in threads  # a thread principal só lê/grava (pikepdf)


def test_parallel_result_identical_to_sequential(many_images_pdf):
    seq = po.compress_pdf(many_images_pdf, "low", _workers=1)
    par = po.compress_pdf(many_images_pdf, "low", _workers=4)
    assert _streams(seq) == _streams(par)
    assert len(seq) < len(many_images_pdf)


def test_pikepdf_is_never_touched_from_worker_threads(many_images_pdf, monkeypatch):
    main = threading.get_ident()
    bad: list[str] = []
    real_pdf_image = po.PdfImage
    real_encode = po._encode_image

    def guarded_pdf_image(obj):
        if threading.get_ident() != main:
            bad.append("PdfImage")
        return real_pdf_image(obj)

    def guarded_encode(job, level):
        # o job entregue ao worker não carrega objetos pikepdf vivos de uso obrigatório aqui
        assert threading.get_ident() != main
        return real_encode(job, level)

    monkeypatch.setattr(po, "PdfImage", guarded_pdf_image)
    monkeypatch.setattr(po, "_encode_image", guarded_encode)
    po.compress_pdf(many_images_pdf, "low", _workers=4)
    assert not bad


def test_large_image_candidates_decoded_with_draft(monkeypatch):
    from PIL import JpegImagePlugin

    sizes: list[tuple[int, int]] = []
    real = JpegImagePlugin.JpegImageFile.draft

    def spy(self, mode, size):
        out = real(self, mode, size)
        sizes.append(self.size)
        return out

    monkeypatch.setattr(JpegImagePlugin.JpegImageFile, "draft", spy)
    rng = np.random.default_rng(0)
    small = rng.integers(0, 256, (30, 40, 3), dtype=np.uint8)
    big = Image.fromarray(small).resize((1600, 1200), Image.BICUBIC)
    codec.encode_jpeg_adaptive(big, 0.9, 30, 90)
    assert sizes
    assert all(w < 1600 for w, _h in sizes)


def test_tiny_images_and_hopeless_gain_skip_ssim(monkeypatch):
    calls = {"n": 0}
    real = codec._SsimRef.score

    def counting(self, b):
        calls["n"] += 1
        return real(self, b)

    monkeypatch.setattr(codec._SsimRef, "score", counting)
    img = Image.fromarray(np.random.default_rng(1).integers(0, 256, (50, 50, 3), dtype=np.uint8))
    codec.encode_jpeg_adaptive(img, 0.99, 30, 90)
    noisy = Image.fromarray(np.random.default_rng(2).integers(0, 256, (200, 200, 3), dtype=np.uint8))
    codec.encode_jpeg_adaptive(noisy, 0.99, 30, 90, must_beat=10)
    assert calls["n"] == 0
