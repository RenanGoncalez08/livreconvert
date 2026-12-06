"""Abertura/gravação de PDFs com tradução de erros. Use sempre isto em tools/."""

from __future__ import annotations

import io

import pikepdf

from .errors import InvalidInputError, PasswordError


def open_pdf(data: bytes, password: str = "") -> pikepdf.Pdf:
    """Abre bytes de PDF com pikepdf.

    InvalidInputError: vazio / não é PDF / corrompido sem conserto.
    PasswordError: criptografado e senha ausente ou errada.
    """
    if not data:
        raise InvalidInputError("Arquivo vazio.")
    try:
        return pikepdf.open(io.BytesIO(data), password=password or "")
    except pikepdf.PasswordError as exc:
        raise PasswordError(
            "PDF protegido por senha." if not password else "Senha incorreta."
        ) from exc
    except (pikepdf.PdfError, ValueError, OSError) as exc:
        raise InvalidInputError("Arquivo não é um PDF válido ou está corrompido.") from exc


def save_pdf(pdf: pikepdf.Pdf, **kwargs) -> bytes:
    """Serializa um pikepdf.Pdf para bytes (kwargs vão para Pdf.save)."""
    buf = io.BytesIO()
    pdf.save(buf, **kwargs)
    return buf.getvalue()
