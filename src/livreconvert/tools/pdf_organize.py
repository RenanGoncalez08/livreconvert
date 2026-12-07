"""Organização de PDFs: informações, juntar, dividir, extrair, apagar, girar, reordenar."""

from __future__ import annotations

import re

import pikepdf

from livreconvert.core.errors import InvalidInputError, PasswordError
from livreconvert.core.locks import with_qpdf_lock
from livreconvert.core.pages import parse_page_spec
from livreconvert.core.pdfio import open_pdf, save_pdf

_VALID_ANGLES = (90, 180, 270, -90)


def _subset(src: pikepdf.Pdf, indices: list[int]) -> pikepdf.Pdf:
    """Cria um novo PDF com as páginas ``indices`` (0-based) de ``src``, na ordem dada."""
    out = pikepdf.Pdf.new()
    for i in indices:
        out.pages.append(src.pages[i])
    return out


def _page_size(page: pikepdf.Page) -> tuple[float, float]:
    """Tamanho efetivo (largura, altura) em pontos, considerando /Rotate."""
    box = [float(v) for v in page.mediabox]
    width, height = abs(box[2] - box[0]), abs(box[3] - box[1])
    rotation = int(page.obj.get("/Rotate", 0)) % 360
    if rotation in (90, 270):
        width, height = height, width
    return (round(width, 2), round(height, 2))


@with_qpdf_lock
def get_info(data: bytes, password: str = "") -> dict:
    """Devolve ``{"pages", "encrypted", "page_sizes", "metadata"}``.

    Decisão para PDF criptografado: se ``password`` for informada e correta, o PDF é aberto
    e todos os campos são preenchidos. Sem senha (ou com senha errada) a função NÃO levanta
    erro: devolve ``encrypted=True``, ``pages=None``, ``page_sizes=[]`` e ``metadata={}``.
    """
    try:
        pdf = open_pdf(data, password)
    except PasswordError:
        return {"pages": None, "encrypted": True, "page_sizes": [], "metadata": {}}
    with pdf:
        metadata = {str(k).lstrip("/"): str(v) for k, v in pdf.docinfo.items()}
        return {
            "pages": len(pdf.pages),
            "encrypted": bool(pdf.is_encrypted),
            "page_sizes": [_page_size(p) for p in pdf.pages],
            "metadata": metadata,
        }


@with_qpdf_lock
def merge_pdfs(files: list[bytes]) -> bytes:
    """Junta vários PDFs (mínimo 2) na ordem recebida. Tamanhos de página podem diferir."""
    if not isinstance(files, (list, tuple)) or len(files) < 2:
        raise InvalidInputError("Envie pelo menos 2 arquivos PDF para juntar.")
    out = pikepdf.Pdf.new()
    sources = []
    for n, data in enumerate(files, start=1):
        try:
            src = open_pdf(data)
        except (InvalidInputError, PasswordError) as exc:
            raise type(exc)(f"Arquivo {n}: {exc}") from exc
        sources.append(src)  # mantém aberto até salvar (páginas referenciam a origem)
        out.pages.extend(src.pages)
    try:
        return save_pdf(out)
    finally:
        for src in sources:
            src.close()


@with_qpdf_lock
def split_pdf(
    data: bytes, mode: str = "each", ranges: str | None = None
) -> list[tuple[str, bytes]]:
    """Divide um PDF.

    ``mode="each"``: um arquivo por página (``page_001.pdf``...).
    ``mode="ranges"``: ``ranges="1-3,4-5"`` gera um arquivo por grupo (``part_01_p1-3.pdf``).
    """
    if mode not in ("each", "ranges"):
        raise InvalidInputError("Modo de divisão inválido: use 'each' ou 'ranges'.")
    with open_pdf(data) as src:
        total = len(src.pages)
        results: list[tuple[str, bytes]] = []
        if mode == "each":
            for i in range(total):
                with _subset(src, [i]) as part:
                    results.append((f"page_{i + 1:03d}.pdf", save_pdf(part)))
            return results
        if not isinstance(ranges, str) or not ranges.strip():
            raise InvalidInputError("Informe os intervalos para dividir (ex.: 1-3,4-5).")
        groups = [g.strip() for g in ranges.split(",")]
        if any(not g for g in groups):
            raise InvalidInputError(f"Intervalo de páginas inválido: {ranges!r}")
        for n, group in enumerate(groups, start=1):
            indices = parse_page_spec(group, total)
            label = re.sub(r"[^0-9a-z-]", "", group.lower()) or str(n)
            with _subset(src, indices) as part:
                results.append((f"part_{n:02d}_p{label}.pdf", save_pdf(part)))
        return results


@with_qpdf_lock
def extract_pages(data: bytes, spec: str) -> bytes:
    """Novo PDF só com as páginas de ``spec``, na ordem em que aparecem no spec."""
    if not isinstance(spec, str) or not spec.strip():
        raise InvalidInputError("Informe as páginas a extrair (ex.: 1-3,5).")
    with open_pdf(data) as src:
        indices = parse_page_spec(spec, len(src.pages))
        with _subset(src, indices) as out:
            return save_pdf(out)


@with_qpdf_lock
def delete_pages(data: bytes, spec: str) -> bytes:
    """Remove as páginas de ``spec``. Erro se isso apagaria o documento inteiro."""
    if not isinstance(spec, str) or not spec.strip():
        raise InvalidInputError("Informe as páginas a apagar (ex.: 2,4-6).")
    with open_pdf(data) as src:
        total = len(src.pages)
        doomed = set(parse_page_spec(spec, total))
        keep = [i for i in range(total) if i not in doomed]
        if not keep:
            raise InvalidInputError("Não é possível apagar todas as páginas do documento.")
        with _subset(src, keep) as out:
            return save_pdf(out)


@with_qpdf_lock
def rotate_pdf(data: bytes, angle: int, spec: str | None = None) -> bytes:
    """Gira páginas (todas se ``spec`` for None). ``angle`` ∈ {90, 180, 270, -90}.

    O ângulo é somado à rotação já existente (/Rotate) e normalizado módulo 360.
    """
    if isinstance(angle, bool) or not isinstance(angle, int) or angle not in _VALID_ANGLES:
        raise InvalidInputError("Ângulo inválido: use 90, 180, 270 ou -90.")
    with open_pdf(data) as pdf:
        for i in parse_page_spec(spec, len(pdf.pages)):
            page = pdf.pages[i]
            current = int(page.obj.get("/Rotate", 0))
            page.obj["/Rotate"] = (current + angle) % 360
        return save_pdf(pdf)


@with_qpdf_lock
def reorder_pages(data: bytes, order: str) -> bytes:
    """Reordena páginas. ``order`` (ex.: ``"3,1,2"``) deve citar cada página exatamente uma vez."""
    if not isinstance(order, str) or not order.strip():
        raise InvalidInputError("Informe a nova ordem das páginas (ex.: 3,1,2).")
    with open_pdf(data) as src:
        total = len(src.pages)
        indices: list[int] = []
        for part in order.split(","):
            if part.strip():
                indices.extend(parse_page_spec(part, total))
        if len(indices) != len(set(indices)):
            raise InvalidInputError("A nova ordem repete páginas; cite cada página uma vez.")
        missing = sorted(set(range(total)) - set(indices))
        if missing:
            faltam = ", ".join(str(i + 1) for i in missing)
            raise InvalidInputError(f"A nova ordem deve citar todas as páginas; faltam: {faltam}.")
        with _subset(src, indices) as out:
            return save_pdf(out)
