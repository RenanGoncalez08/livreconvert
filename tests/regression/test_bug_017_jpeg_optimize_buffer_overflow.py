"""Bug 017: ``encode_jpeg_adaptive`` falhava ("broken data stream when writing image file") em
imagens muito detalhadas/ruidosas.

Com ``optimize=True``/``progressive=True`` o Pillow reserva um buffer de ``largura*altura`` bytes
(qualidade < 95); um JPEG 4:4:4 de uma foto com muito grão passa disso (> 8 bits/pixel), o
encoder estourava e a imagem inteira era ignorada. Agora ``_jpeg`` tenta de novo sem
optimize/progressive.
"""

from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image

from livreconvert.tools._image_codec import encode_jpeg_adaptive

pytestmark = pytest.mark.regression


@pytest.mark.parametrize("mode", ["RGB", "L"])
def test_very_noisy_image_still_encodes(mode):
    rng = np.random.default_rng(0)
    shape = (300, 400, 3) if mode == "RGB" else (300, 400)
    img = Image.fromarray(rng.integers(0, 256, shape, dtype=np.uint8))
    data, q = encode_jpeg_adaptive(img, 0.9, 30, 92)
    assert data[:2] == b"\xff\xd8"
    assert 30 <= q <= 92
    with Image.open(io.BytesIO(data)) as dec:
        assert dec.size == img.size
