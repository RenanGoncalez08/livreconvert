import io

import pikepdf
import pytest

from livreconvert.core.errors import InvalidInputError
from livreconvert.tools.pdf_convert import pdf_to_images

pytestmark = pytest.mark.regression


def test_huge_page_at_high_dpi_is_rejected():
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(14400, 14400))
    buf = io.BytesIO()
    pdf.save(buf)
    with pytest.raises(InvalidInputError):
        pdf_to_images(buf.getvalue(), dpi=600)
