import pytest

from livreconvert.core.errors import LivreConvertError
from livreconvert.tools.pdf_security import protect_pdf, unlock_pdf

pytestmark = pytest.mark.regression


def test_protect_with_nul_in_password_is_wrapped(pdf3):
    with pytest.raises(LivreConvertError):
        protect_pdf(pdf3, "a\x00b")
    with pytest.raises(LivreConvertError):
        protect_pdf(pdf3, "ok", owner_password="a\x00b")


def test_unlock_with_nul_in_password_is_wrapped(pdf3):
    enc = protect_pdf(pdf3, "pw")
    with pytest.raises(LivreConvertError):
        unlock_pdf(enc, "a\x00b")
