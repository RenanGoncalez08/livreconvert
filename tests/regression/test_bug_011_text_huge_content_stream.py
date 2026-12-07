"""Bug 011: PDF válido com página de conteúdo vetorial enorme (> 2 milhões de operadores) falhava
em pdf_to_text com "Não foi possível extrair o texto do PDF" (HTTP 400): o pypdf aborta com
LimitReachedError ("Reached maximum number of tokens per stream"). Achado no E2E com PDFs reais
(desenhos/mapas pesados). Correção sugerida: fallback para pypdfium2 (get_textpage) quando o
pypdf falhar, ou tratar página a página sem derrubar o documento inteiro."""

from __future__ import annotations

import io

import pikepdf
import pytest

from livreconvert.tools.pdf_convert import pdf_to_text

pytestmark = pytest.mark.regression

_OPS_PER_PAGE = 600_000  # ~14 bytes por operador -> > 2M tokens (limite padrão do pypdf)


def _heavy_vector_pdf() -> bytes:
    from tests.conftest import make_pdf

    pdf = pikepdf.open(io.BytesIO(make_pdf(1, text="Texto visivel")))
    page = pdf.pages[0]
    ops = b"0 0 m 1 1 l S\n" * _OPS_PER_PAGE
    page.Contents = pdf.make_stream(page.Contents.read_bytes() + b"\n" + ops)
    buf = io.BytesIO()
    pdf.save(buf)
    return buf.getvalue()


def test_text_from_page_with_huge_content_stream():
    text = pdf_to_text(_heavy_vector_pdf())
    assert "Texto visivel 1" in text
