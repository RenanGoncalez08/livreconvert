"""Conversões de documentos de escritório via LibreOffice (modo headless).

Requer o LibreOffice instalado. O caminho do executável é descoberto por `find_soffice`
(variável `LIVRECONVERT_SOFFICE`, PATH, ou locais de instalação padrão).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePath

from ..core.errors import DependencyMissingError, InvalidInputError

OFFICE_EXTENSIONS = frozenset(
    {"doc", "docx", "odt", "rtf", "txt", "xls", "xlsx", "ods", "csv", "ppt", "pptx", "odp"}
)

_ENV_VAR = "LIVRECONVERT_SOFFICE"
_WINDOWS_CANDIDATES = (
    "C:/Program Files/LibreOffice/program/soffice.exe",
    "C:/Program Files (x86)/LibreOffice/program/soffice.exe",
)
_MAC_CANDIDATES = ("/Applications/LibreOffice.app/Contents/MacOS/soffice",)
_DEFAULT_TIMEOUT = 120
_MISSING_MSG = (
    "LibreOffice não encontrado. Instale o LibreOffice (https://www.libreoffice.org) "
    f"para usar esta conversão, ou informe o caminho em {_ENV_VAR}."
)


def find_soffice() -> str | None:
    """Localiza o executável `soffice`; devolve None se não encontrado."""
    env_path = os.environ.get(_ENV_VAR)
    if env_path and os.path.exists(env_path):
        return env_path
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    if sys.platform.startswith("win"):
        candidates = _WINDOWS_CANDIDATES
    elif sys.platform == "darwin":
        candidates = _MAC_CANDIDATES
    else:
        candidates = ()
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return None


def libreoffice_available() -> bool:
    return find_soffice() is not None


def _convert(
    data: bytes,
    filename: str,
    target: str,
    infilter: str | None = None,
    timeout: int = _DEFAULT_TIMEOUT,
    allowed_exts: frozenset[str] = OFFICE_EXTENSIONS,
) -> bytes:
    """Converte `data` com LibreOffice para o formato `target` (ex.: "pdf")."""
    soffice = find_soffice()
    if soffice is None:
        raise DependencyMissingError(_MISSING_MSG)
    if not data:
        raise InvalidInputError("Arquivo vazio")

    ext = PurePath(filename).suffix.lower().lstrip(".")
    if ext not in allowed_exts:
        raise InvalidInputError(f"Formato não suportado para conversão: .{ext or '?'}")

    # O nome de entrada é sempre seguro (nunca o nome enviado pelo usuário).
    out_fmt = target.split(":", 1)[0]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        outdir = tmp_path / "out"
        outdir.mkdir()
        input_path = tmp_path / f"input.{ext}"
        input_path.write_bytes(data)
        profile_uri = (tmp_path / "profile").as_uri()

        cmd = [
            soffice,
            "--headless",
            "--norestore",
            "--nolockcheck",
            f"-env:UserInstallation={profile_uri}",
            "--convert-to",
            target,
            "--outdir",
            str(outdir),
        ]
        if infilter:
            cmd.append(f"--infilter={infilter}")
        cmd.append(str(input_path))

        try:
            subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            raise InvalidInputError("Conversão excedeu o tempo limite") from exc
        except OSError as exc:
            raise DependencyMissingError(_MISSING_MSG) from exc

        result = outdir / f"input.{out_fmt}"
        if not result.is_file():
            matches = sorted(outdir.glob(f"*.{out_fmt}"))
            result = matches[0] if matches else result
        if not result.is_file() or result.stat().st_size == 0:
            raise InvalidInputError("LibreOffice não conseguiu converter o arquivo")
        return result.read_bytes()


def office_to_pdf(data: bytes, filename: str) -> bytes:
    """Converte documento de escritório (pelo nome/extensão) para PDF."""
    return _convert(data, filename, "pdf")


def pdf_to_docx(data: bytes) -> bytes:
    """Converte PDF para DOCX via LibreOffice (importação do Writer; qualidade básica)."""
    if not data.startswith(b"%PDF"):
        raise InvalidInputError("Arquivo não é um PDF válido")
    return _convert(
        data,
        "input.pdf",
        "docx:MS Word 2007 XML",
        infilter="writer_pdf_import",
        allowed_exts=frozenset({"pdf"}),
    )
