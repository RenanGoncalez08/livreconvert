import io
import warnings

import pytest
from PIL import Image

from livreconvert.core.errors import InvalidInputError
from livreconvert.tools.image_tools import convert_image
from livreconvert.tools.pdf_convert import images_to_pdf

pytestmark = pytest.mark.regression


def _big():
    buf = io.BytesIO()
    Image.new("1", (10000, 10000)).save(buf, "PNG")  # 100 Mpx: acima do limite do projeto
    return buf.getvalue()


def test_large_image_rejected_not_processed():
    data = _big()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises(InvalidInputError):
            convert_image(data, "jpg")
        with pytest.raises(InvalidInputError):
            images_to_pdf([data])
