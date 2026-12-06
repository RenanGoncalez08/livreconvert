import pytest

from livreconvert.core.errors import InvalidInputError
from livreconvert.tools.pdf_edit import add_watermark
from livreconvert.tools.pdf_organize import delete_pages, extract_pages, reorder_pages, split_pdf

pytestmark = pytest.mark.regression


@pytest.mark.parametrize("bad", [5, 3.0, ["1"], True])
def test_non_string_spec_is_invalid_input(pdf3, bad):
    for call in (
        lambda: extract_pages(pdf3, bad),
        lambda: delete_pages(pdf3, bad),
        lambda: reorder_pages(pdf3, bad),
        lambda: split_pdf(pdf3, "ranges", bad),
        lambda: add_watermark(pdf3, "x", spec=bad),
    ):
        with pytest.raises(InvalidInputError):
            call()
