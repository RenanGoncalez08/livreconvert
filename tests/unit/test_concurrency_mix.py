"""Estresse: ferramentas PDF misturadas em threads simultâneas (bugs 012/013)."""

from __future__ import annotations

import concurrent.futures as cf
import io

import pikepdf

from livreconvert.core.locks import PDFIUM_LOCK, QPDF_LOCK, qpdf_session, with_qpdf_lock
from livreconvert.tools.pdf_convert import pdf_to_images, pdf_to_text
from livreconvert.tools.pdf_optimize import compress_pdf
from livreconvert.tools.pdf_organize import merge_pdfs
from livreconvert.tools.pdf_security import protect_pdf, unlock_pdf


def test_mixed_tools_concurrently(pdf_factory):
    plain = pdf_factory(3)
    protected = protect_pdf(plain, "senha123")

    def check_pdf(out: bytes, pages: int):
        with qpdf_session(), pikepdf.open(io.BytesIO(out)) as pdf:  # leitor do teste também
            assert len(pdf.pages) == pages

    def job(i: int):
        kind = i % 6
        if kind == 0:
            out = protect_pdf(plain, "senha123")
            with qpdf_session(), pikepdf.open(io.BytesIO(out), password="senha123") as pdf:
                assert len(pdf.pages) == 3
        elif kind == 1:
            check_pdf(unlock_pdf(protected, "senha123"), 3)
        elif kind == 2:
            check_pdf(compress_pdf(plain), 3)
        elif kind == 3:
            files = pdf_to_images(plain, "png", 72, "1-2")
            assert len(files) == 2 and files[0][1].startswith(b"\x89PNG")
        elif kind == 4:
            assert "\f" in pdf_to_text(plain) and "Página 1" in pdf_to_text(protected, "senha123")
        else:
            check_pdf(merge_pdfs([plain, plain]), 6)

    with cf.ThreadPoolExecutor(8) as ex:
        for future in [ex.submit(job, i) for i in range(80)]:
            future.result()


def test_locks_are_reentrant():
    with QPDF_LOCK, PDFIUM_LOCK, QPDF_LOCK, PDFIUM_LOCK, qpdf_session():
        pass

    @with_qpdf_lock
    def inner():
        return 1

    @with_qpdf_lock
    def outer():
        return inner() + 1

    assert outer() == 2
