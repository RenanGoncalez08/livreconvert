"""Proteção e remoção de senha de PDFs (AES-256)."""

from __future__ import annotations

import secrets

import pikepdf

from livreconvert.core.errors import InvalidInputError
from livreconvert.core.locks import with_qpdf_lock
from livreconvert.core.pdfio import open_pdf, save_pdf


@with_qpdf_lock
def protect_pdf(
    data: bytes,
    user_password: str,
    owner_password: str | None = None,
    allow_print: bool = True,
    allow_copy: bool = False,
) -> bytes:
    """Criptografa o PDF com AES-256 (R=6).

    ``user_password`` é exigida para abrir. Se ``owner_password`` for omitida, gera-se uma
    senha de dono aleatória (descartada): usar a mesma senha nas duas funções faria os
    leitores ignorarem as restrições de impressão/cópia.
    """
    if not isinstance(user_password, str) or not user_password:
        raise InvalidInputError("Informe uma senha para proteger o PDF.")
    if owner_password is not None and not owner_password:
        owner_password = None
    if "\0" in user_password or (owner_password and "\0" in owner_password):
        raise InvalidInputError("A senha não pode conter o caractere nulo.")
    owner = owner_password or secrets.token_urlsafe(24)
    permissions = pikepdf.Permissions(
        accessibility=True,
        extract=bool(allow_copy),
        modify_annotation=False,
        modify_assembly=False,
        modify_form=False,
        modify_other=False,
        print_lowres=bool(allow_print),
        print_highres=bool(allow_print),
    )
    with open_pdf(data) as pdf:
        return save_pdf(
            pdf,
            encryption=pikepdf.Encryption(
                user=user_password, owner=owner, R=6, allow=permissions
            ),
        )


@with_qpdf_lock
def unlock_pdf(data: bytes, password: str) -> bytes:
    """Remove a criptografia. Senha errada -> PasswordError; PDF sem senha só é regravado."""
    with open_pdf(data, password) as pdf:
        return save_pdf(pdf, encryption=False)
