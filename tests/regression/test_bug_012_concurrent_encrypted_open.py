"""Bug 012: abrir PDFs protegidos por senha em threads simultâneas dá condição de corrida no
pikepdf/qpdf: ``pikepdf.open(..., password=correta)`` levanta PasswordError ("invalid password")
em ~50% das chamadas concorrentes. Como a API (FastAPI, endpoints síncronos) roda cada requisição
numa thread, "Desbloquear" / qualquer operação com senha devolve 401 "Senha incorreta" (ou 500)
de forma intermitente. Correção sugerida: Lock global em ``core.pdfio.open_pdf`` ao redor do
``pikepdf.open`` quando houver senha (verificado: com lock, 300/300 ok)."""

from __future__ import annotations

import concurrent.futures as cf

import pytest

from livreconvert.tools.pdf_security import protect_pdf, unlock_pdf

pytestmark = pytest.mark.regression


def test_unlock_correct_password_is_reliable_under_concurrency(pdf_factory):
    protected = protect_pdf(pdf_factory(3), "teste123")

    def job(_):
        try:
            unlock_pdf(protected, "teste123")
            return None
        except Exception as exc:  # noqa: BLE001
            return f"{type(exc).__name__}: {exc}"

    with cf.ThreadPoolExecutor(8) as ex:
        errors = [e for e in ex.map(job, range(200)) if e]
    assert not errors, f"{len(errors)}/200 falhas, ex.: {errors[0]}"


def test_protect_output_is_valid_while_unlocking_concurrently(pdf_factory):
    """Pior que o 401 espúrio: com ``protect`` e ``unlock`` simultâneos, o PDF devolvido por
    ``protect`` sai CORROMPIDO (não abre nem com a senha certa). Um Lock global em volta de
    ``protect_pdf``/``unlock_pdf`` resolve (verificado: 300/300 ok)."""
    import io

    import pikepdf

    data = pdf_factory(5)
    protected = protect_pdf(data, "teste123")

    def job(i):
        try:
            if i % 2:
                unlock_pdf(protected, "teste123")
                return None
            return protect_pdf(data, "teste123")
        except Exception:  # noqa: BLE001 - o 401 espúrio é coberto no teste anterior
            return None

    with cf.ThreadPoolExecutor(8) as ex:
        outputs = [o for o in ex.map(job, range(300)) if o]
    unreadable = 0
    for out in outputs:  # verificação sequencial: o problema está na saída, não no leitor
        try:
            pikepdf.open(io.BytesIO(out), password="teste123").close()
        except Exception:  # noqa: BLE001
            unreadable += 1
    assert unreadable == 0, f"{unreadable}/{len(outputs)} PDFs protegidos saíram ilegíveis"
