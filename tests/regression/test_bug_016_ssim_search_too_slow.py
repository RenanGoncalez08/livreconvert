"""Bug 016: a busca de qualidade JPEG gastava a maior parte do tempo no SSIM.

Cada candidato recalculava as estatísticas da imagem de referência (5 convoluções por SSIM,
cada uma com laço Python de 11 passos): ~6 s por foto de 8 Mpx, ou seja, um PDF de 50 páginas
levava vários minutos. Agora a referência é pré-processada uma vez (3 convoluções por candidato
+ 2 da referência) e a convolução usa janelas deslizantes + produto matricial (~10x mais rápida).
"""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from livreconvert.tools import _image_codec as codec

pytestmark = pytest.mark.regression


def _noise(w: int, h: int) -> Image.Image:
    rng = np.random.default_rng(0)
    return Image.fromarray(rng.integers(0, 256, (h, w, 3), dtype=np.uint8))


def test_reference_statistics_are_computed_once_per_search(monkeypatch):
    calls = {"n": 0}
    real = codec._filter_valid

    def counting(arr, k):
        calls["n"] += 1
        return real(arr, k)

    monkeypatch.setattr(codec, "_filter_valid", counting)
    codec.encode_jpeg_adaptive(_noise(400, 300), 0.9, 30, 90)
    # 2 convoluções da referência + 3 por candidato (no máximo 5 candidatos)
    assert calls["n"] <= 2 + 3 * 5


def test_filter_valid_matches_naive_convolution():
    rng = np.random.default_rng(1)
    arr = rng.random((40, 50)) * 255
    k = codec._gauss_kernel(11, 1.5)
    out = codec._filter_valid(arr, k)
    assert out.shape == (30, 40)
    naive = np.zeros_like(out)
    for i in range(30):
        for j in range(40):
            naive[i, j] = (arr[i : i + 11, j : j + 11] * np.outer(k, k)).sum()
    assert np.allclose(out, naive)
