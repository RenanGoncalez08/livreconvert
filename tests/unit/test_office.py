import subprocess
from pathlib import Path

import pytest

from livreconvert.core.errors import DependencyMissingError, InvalidInputError
from livreconvert.tools import office
from livreconvert.tools.office import (
    OFFICE_EXTENSIONS,
    find_soffice,
    libreoffice_available,
    office_to_pdf,
    pdf_to_docx,
)

FAKE_SOFFICE = "/fake/soffice"


@pytest.fixture
def no_soffice(monkeypatch):
    monkeypatch.setattr(office, "find_soffice", lambda: None)


@pytest.fixture
def fake_soffice(monkeypatch):
    monkeypatch.setattr(office, "find_soffice", lambda: FAKE_SOFFICE)


def _arg_value(cmd, flag):
    return cmd[cmd.index(flag) + 1]


class _FakeRun:
    """Substitui subprocess.run: grava o comando e cria o arquivo de saída."""

    def __init__(self, payload=b"%PDF-out", write=True):
        self.payload = payload
        self.write = write
        self.cmd = None
        self.input_bytes = None

    def __call__(self, cmd, **kwargs):
        self.cmd = list(cmd)
        self.kwargs = kwargs
        input_path = Path(cmd[-1])
        self.input_bytes = input_path.read_bytes()
        if self.write:
            fmt = _arg_value(cmd, "--convert-to").split(":", 1)[0]
            outdir = Path(_arg_value(cmd, "--outdir"))
            (outdir / f"input.{fmt}").write_bytes(self.payload)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")


# --- descoberta do executável -------------------------------------------------


def test_find_soffice_uses_env_var(monkeypatch, tmp_path):
    exe = tmp_path / "soffice.exe"
    exe.write_bytes(b"")
    monkeypatch.setenv("LIVRECONVERT_SOFFICE", str(exe))
    assert find_soffice() == str(exe)
    assert libreoffice_available() is True


def test_find_soffice_ignores_missing_env_path(monkeypatch, tmp_path):
    monkeypatch.setenv("LIVRECONVERT_SOFFICE", str(tmp_path / "nope"))
    monkeypatch.setattr(office.shutil, "which", lambda name: None)
    monkeypatch.setattr(office, "_WINDOWS_CANDIDATES", ())
    monkeypatch.setattr(office, "_MAC_CANDIDATES", ())
    assert find_soffice() is None
    assert libreoffice_available() is False


def test_find_soffice_uses_path_lookup(monkeypatch):
    monkeypatch.delenv("LIVRECONVERT_SOFFICE", raising=False)
    calls = []

    def fake_which(name):
        calls.append(name)
        return "/usr/bin/libreoffice" if name == "libreoffice" else None

    monkeypatch.setattr(office.shutil, "which", fake_which)
    assert find_soffice() == "/usr/bin/libreoffice"
    assert calls == ["soffice", "libreoffice"]


def test_find_soffice_checks_windows_candidates(monkeypatch, tmp_path):
    monkeypatch.delenv("LIVRECONVERT_SOFFICE", raising=False)
    monkeypatch.setattr(office.shutil, "which", lambda name: None)
    monkeypatch.setattr(office.sys, "platform", "win32")
    exe = tmp_path / "soffice.exe"
    exe.write_bytes(b"")
    monkeypatch.setattr(office, "_WINDOWS_CANDIDATES", (str(tmp_path / "x.exe"), str(exe)))
    assert find_soffice() == str(exe)


# --- DependencyMissingError -----------------------------------------------------


def test_office_to_pdf_without_libreoffice(no_soffice):
    with pytest.raises(DependencyMissingError):
        office_to_pdf(b"abc", "a.txt")


def test_pdf_to_docx_without_libreoffice(no_soffice, pdf3):
    with pytest.raises(DependencyMissingError):
        pdf_to_docx(pdf3)


# --- validação de entrada ---------------------------------------------------------


def test_empty_data_is_invalid(fake_soffice):
    with pytest.raises(InvalidInputError):
        office_to_pdf(b"", "a.docx")


def test_invalid_extension_is_rejected(fake_soffice):
    with pytest.raises(InvalidInputError):
        office_to_pdf(b"data", "malware.exe")


def test_missing_extension_is_rejected(fake_soffice):
    with pytest.raises(InvalidInputError):
        office_to_pdf(b"data", "semextensao")


def test_pdf_is_not_accepted_by_office_to_pdf(fake_soffice):
    with pytest.raises(InvalidInputError):
        office_to_pdf(b"%PDF-1.4", "a.pdf")


def test_pdf_to_docx_rejects_non_pdf(fake_soffice):
    with pytest.raises(InvalidInputError):
        pdf_to_docx(b"not a pdf")
    with pytest.raises(InvalidInputError):
        pdf_to_docx(b"")


def test_office_extensions_contents():
    assert {"doc", "docx", "odt", "rtf", "txt", "xls", "xlsx", "ods"} <= OFFICE_EXTENSIONS
    assert {"csv", "ppt", "pptx", "odp"} <= OFFICE_EXTENSIONS
    assert "pdf" not in OFFICE_EXTENSIONS


# --- linha de comando (subprocess falso) -----------------------------------------


def test_office_to_pdf_command_line(fake_soffice, monkeypatch):
    fake = _FakeRun(payload=b"%PDF-fake")
    monkeypatch.setattr(office.subprocess, "run", fake)

    result = office_to_pdf(b"hello", "../../Relatório Final.DOCX")

    assert result == b"%PDF-fake"
    cmd = fake.cmd
    assert cmd[0] == FAKE_SOFFICE
    assert "--headless" in cmd
    assert "--norestore" in cmd
    assert _arg_value(cmd, "--convert-to") == "pdf"
    assert "--outdir" in cmd
    assert fake.input_bytes == b"hello"
    input_name = Path(cmd[-1]).name
    assert input_name == "input.docx"  # nome seguro, sem o nome enviado pelo usuário
    assert "Relat" not in cmd[-1] and ".." not in cmd[-1]
    profile_args = [a for a in cmd if a.startswith("-env:UserInstallation=")]
    assert len(profile_args) == 1
    assert profile_args[0].startswith("-env:UserInstallation=file:///")
    assert not any(a.startswith("--infilter") for a in cmd)
    assert fake.kwargs["timeout"] == 120
    assert fake.kwargs["capture_output"] is True


def test_pdf_to_docx_command_line(fake_soffice, monkeypatch, pdf3):
    fake = _FakeRun(payload=b"PK\x03\x04docx")
    monkeypatch.setattr(office.subprocess, "run", fake)

    result = pdf_to_docx(pdf3)

    assert result == b"PK\x03\x04docx"
    cmd = fake.cmd
    assert _arg_value(cmd, "--convert-to") == "docx:MS Word 2007 XML"
    assert "--infilter=writer_pdf_import" in cmd
    assert Path(cmd[-1]).name == "input.pdf"
    assert fake.input_bytes == pdf3


def test_missing_output_is_invalid(fake_soffice, monkeypatch):
    monkeypatch.setattr(office.subprocess, "run", _FakeRun(write=False))
    with pytest.raises(InvalidInputError):
        office_to_pdf(b"hello", "a.txt")


def test_empty_output_is_invalid(fake_soffice, monkeypatch):
    monkeypatch.setattr(office.subprocess, "run", _FakeRun(payload=b""))
    with pytest.raises(InvalidInputError):
        office_to_pdf(b"hello", "a.txt")


def test_timeout_is_invalid(fake_soffice, monkeypatch):
    def fake_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout"))

    monkeypatch.setattr(office.subprocess, "run", fake_run)
    with pytest.raises(InvalidInputError, match="tempo limite"):
        office_to_pdf(b"hello", "a.txt")


# --- conversões reais (pulados sem LibreOffice) ------------------------------------

needs_lo = pytest.mark.skipif(not libreoffice_available(), reason="LibreOffice não instalado")


@pytest.mark.needs_libreoffice
@needs_lo
def test_real_txt_to_pdf():
    result = office_to_pdf("Olá, mundo! Acentuação: ção.".encode(), "nota.txt")
    assert result.startswith(b"%PDF")


@pytest.mark.needs_libreoffice
@needs_lo
def test_real_pdf_to_docx(pdf3):
    result = pdf_to_docx(pdf3)
    assert result.startswith(b"PK")  # docx é um zip
