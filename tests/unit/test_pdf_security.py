"""Testes de tools/pdf_security.py."""

from __future__ import annotations

import io

import pikepdf
import pypdf
import pytest

from livreconvert.core.errors import InvalidInputError, PasswordError
from livreconvert.tools.pdf_security import protect_pdf, unlock_pdf


def is_encrypted(data: bytes) -> bool:
    try:
        with pikepdf.open(io.BytesIO(data)) as pdf:
            return pdf.is_encrypted
    except pikepdf.PasswordError:
        return True


def test_protect_requires_password_to_open(pdf3):
    out = protect_pdf(pdf3, "segredo")
    assert is_encrypted(out)
    with pytest.raises(pikepdf.PasswordError):
        pikepdf.open(io.BytesIO(out))
    with pikepdf.open(io.BytesIO(out), password="segredo") as pdf:
        assert len(pdf.pages) == 3
        assert pdf.encryption.R == 6


def test_protect_permissions(pdf3):
    out = protect_pdf(pdf3, "s", allow_print=False, allow_copy=False)
    with pikepdf.open(io.BytesIO(out), password="s") as pdf:
        assert not pdf.allow.print_highres
        assert not pdf.allow.extract
    out = protect_pdf(pdf3, "s", allow_print=True, allow_copy=True)
    with pikepdf.open(io.BytesIO(out), password="s") as pdf:
        assert pdf.allow.print_highres
        assert pdf.allow.extract


def test_protect_owner_password_opens(pdf3):
    out = protect_pdf(pdf3, "user", owner_password="dono")
    with pikepdf.open(io.BytesIO(out), password="dono") as pdf:
        assert len(pdf.pages) == 3


@pytest.mark.parametrize("pw", ["", None])
def test_protect_empty_password(pdf3, pw):
    with pytest.raises(InvalidInputError):
        protect_pdf(pdf3, pw)


@pytest.mark.parametrize("bad", [b"", b"lixo"])
def test_protect_invalid_input(bad):
    with pytest.raises(InvalidInputError):
        protect_pdf(bad, "x")


def test_protect_already_encrypted(pdf3):
    out = protect_pdf(pdf3, "x")
    with pytest.raises(PasswordError):
        protect_pdf(out, "y")


def test_unlock_roundtrip(pdf3):
    out = unlock_pdf(protect_pdf(pdf3, "segredo"), "segredo")
    assert not is_encrypted(out)
    reader = pypdf.PdfReader(io.BytesIO(out))
    assert [p.extract_text().strip() for p in reader.pages] == ["Página 1", "Página 2", "Página 3"]


def test_unlock_with_owner_password(pdf3):
    out = unlock_pdf(protect_pdf(pdf3, "u", owner_password="o"), "o")
    assert not is_encrypted(out)


def test_unlock_wrong_password(pdf3):
    with pytest.raises(PasswordError, match="incorreta"):
        unlock_pdf(protect_pdf(pdf3, "certa"), "errada")


def test_unlock_missing_password(pdf3):
    with pytest.raises(PasswordError):
        unlock_pdf(protect_pdf(pdf3, "certa"), "")


def test_unlock_unencrypted_returns_valid_pdf(pdf3):
    out = unlock_pdf(pdf3, "")
    assert not is_encrypted(out)
    assert len(pypdf.PdfReader(io.BytesIO(out)).pages) == 3


@pytest.mark.parametrize("bad", [b"", b"lixo"])
def test_unlock_invalid_input(bad):
    with pytest.raises(InvalidInputError):
        unlock_pdf(bad, "x")
