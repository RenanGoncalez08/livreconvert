import pikepdf
import pytest

from livreconvert.core.errors import InvalidInputError, PasswordError
from livreconvert.core.pdfio import open_pdf, save_pdf


def test_roundtrip(pdf3):
    pdf = open_pdf(pdf3)
    assert len(pdf.pages) == 3
    assert save_pdf(pdf).startswith(b"%PDF")


@pytest.mark.parametrize("data", [b"", b"hello", b"%PDF-1.7 lixo"])
def test_invalid(data):
    with pytest.raises(InvalidInputError):
        open_pdf(data)


def test_password(pdf3):
    pdf = open_pdf(pdf3)
    enc = save_pdf(pdf, encryption=pikepdf.Encryption(user="abc", owner="abc"))
    with pytest.raises(PasswordError):
        open_pdf(enc)
    with pytest.raises(PasswordError):
        open_pdf(enc, "errada")
    assert len(open_pdf(enc, "abc").pages) == 3
