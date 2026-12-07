"""Onde e em que tamanho cada imagem de um PDF é desenhada (para escolher o DPI efetivo).

Funções puras sobre objetos pikepdf em memória. Nunca lançam por causa de content
streams ilegíveis: a página (ou Form) problemática é simplesmente ignorada.
"""

# ruff: noqa: BLE001, S110, S112  (PDFs malformados: nunca propagar exceção crua)

from __future__ import annotations

import math
from typing import Any

import pikepdf

Matrix = tuple[float, float, float, float, float, float]

_IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
_MAX_DEPTH = 20


def _mul(m: Matrix, n: Matrix) -> Matrix:
    """Produto m × n (convenção PDF, vetores-linha): aplica `m` primeiro, depois `n`."""
    return (
        m[0] * n[0] + m[1] * n[2],
        m[0] * n[1] + m[1] * n[3],
        m[2] * n[0] + m[3] * n[2],
        m[2] * n[1] + m[3] * n[3],
        m[4] * n[0] + m[5] * n[2] + n[4],
        m[4] * n[1] + m[5] * n[3] + n[5],
    )


def _to_matrix(obj: Any) -> Matrix | None:
    try:
        vals = tuple(float(x) for x in obj)
    except Exception:
        return None
    if len(vals) != 6 or not all(math.isfinite(v) for v in vals):
        return None
    return vals  # type: ignore[return-value]


def _numbers(obj: Any, n: int) -> list[float] | None:
    try:
        vals = [float(x) for x in obj]
    except Exception:
        return None
    if len(vals) != n or not all(math.isfinite(v) for v in vals):
        return None
    return vals


def _objgen(obj: Any) -> tuple[int, int] | None:
    try:
        og = obj.objgen
    except Exception:
        return None
    if not og or og[0] == 0:
        return None
    return (int(og[0]), int(og[1]))


def _record(sizes: dict, key: tuple[int, int], ctm: Matrix) -> None:
    w = math.hypot(ctm[0], ctm[1])
    h = math.hypot(ctm[2], ctm[3])
    old = sizes.get(key)
    if old is None:
        sizes[key] = (w, h)
    else:
        sizes[key] = (max(old[0], w), max(old[1], h))


def _walk(
    source: Any,
    resources: Any,
    ctm: Matrix,
    sizes: dict,
    stack: frozenset,
    depth: int,
    base: Matrix = _IDENTITY,
) -> None:
    """Percorre um content stream (página ou Form) a partir da CTM `ctm`.

    `base` é a matriz do espaço padrão da página (UserUnit); padrões de preenchimento são
    definidos nesse espaço, não no da CTM corrente.
    """
    xobjects = None
    try:
        if resources is not None:
            xobjects = resources.get("/XObject")
    except Exception:
        xobjects = None
    try:
        ops = pikepdf.parse_content_stream(source, "q Q cm Do")
    except Exception:
        # ilegível: não sabemos onde/como as imagens daqui são usadas -> uso "desconhecido"
        _mark_unknown(xobjects, sizes, stack, depth)
        return

    _walk_patterns(resources, base, sizes, stack, depth)
    gstack: list[Matrix] = []
    for operands, operator in ops:
        op = str(operator)
        if op == "q":
            gstack.append(ctm)
        elif op == "Q":
            if gstack:
                ctm = gstack.pop()
        elif op == "cm":
            m = _to_matrix(operands)
            if m is not None:
                ctm = _mul(m, ctm)
        elif op == "Do":
            if xobjects is None or not operands:
                continue
            try:
                xo = xobjects.get(str(operands[0]))
            except Exception:
                xo = None
            if xo is None:
                continue
            try:
                subtype = str(xo.get("/Subtype"))
            except Exception:
                continue
            if subtype == "/Image":
                key = _objgen(xo)
                if key is not None:
                    _record(sizes, key, ctm)
            elif subtype == "/Form":
                _enter_form(xo, resources, ctm, sizes, stack, depth, base)


_UNKNOWN = (math.inf, math.inf)


def _mark_unknown(xobjects: Any, sizes: dict, stack: frozenset, depth: int) -> None:
    """Marca as imagens de `xobjects` (e de Forms aninhados) com tamanho desconhecido (inf)."""
    if xobjects is None or depth >= _MAX_DEPTH:
        return
    try:
        items = list(xobjects.values())
    except Exception:
        return
    for xo in items:
        try:
            subtype = str(xo.get("/Subtype"))
            key = _objgen(xo)
            if subtype == "/Image" and key is not None:
                sizes[key] = _UNKNOWN
            elif subtype == "/Form" and (key is None or key not in stack):
                res = xo.get("/Resources")
                _mark_unknown(
                    res.get("/XObject") if res is not None else None,
                    sizes,
                    stack | {key} if key is not None else stack,
                    depth + 1,
                )
        except Exception:
            continue


def _walk_patterns(resources: Any, base: Matrix, sizes: dict, stack: frozenset, depth: int) -> None:
    """Imagens dentro de padrões de preenchimento (tiling): contam como "desenhadas"."""
    if resources is None or depth >= _MAX_DEPTH:
        return
    try:
        patterns = resources.get("/Pattern")
        items = list(patterns.values()) if patterns is not None else []
    except Exception:
        return
    for pat in items:
        try:
            if not isinstance(pat, pikepdf.Stream) or int(pat.get("/PatternType", 0)) != 1:
                continue
            key = _objgen(pat)
            if key is not None:
                if key in stack:
                    continue
                inner = stack | {key}
            else:
                inner = stack
            pm = _to_matrix(pat.get("/Matrix")) if "/Matrix" in pat else None
            ctm = _mul(pm, base) if pm else base
            res = pat.get("/Resources")
            if res is None:
                res = resources
            _walk(pat, res, ctm, sizes, inner, depth + 1, base)
        except Exception:
            continue


def _enter_form(
    form: Any,
    parent_resources: Any,
    ctm: Matrix,
    sizes: dict,
    stack: frozenset,
    depth: int,
    base: Matrix = _IDENTITY,
) -> None:
    if depth >= _MAX_DEPTH:
        return
    key = _objgen(form)
    if key is not None:
        if key in stack:
            return
        stack = stack | {key}
    try:
        fm = _to_matrix(form.get("/Matrix")) if "/Matrix" in form else None
    except Exception:
        fm = None
    new_ctm = _mul(fm, ctm) if fm else ctm
    try:
        res = form.get("/Resources")
    except Exception:
        res = None
    if res is None:
        res = parent_resources
    _walk(form, res, new_ctm, sizes, stack, depth + 1, base)


def _annotation_base_matrix(form: Any, rect: Any) -> Matrix:
    """Matriz A que leva o bbox transformado do Form para o /Rect da anotação."""
    r = _numbers(rect, 4)
    bbox = _numbers(form.get("/BBox"), 4) if "/BBox" in form else None
    if r is None or bbox is None:
        return _IDENTITY
    fm = _IDENTITY
    if "/Matrix" in form:
        fm = _to_matrix(form.get("/Matrix")) or _IDENTITY
    x0, y0, x1, y1 = bbox
    corners = [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]
    tx = [fm[0] * x + fm[2] * y + fm[4] for x, y in corners]
    ty = [fm[1] * x + fm[3] * y + fm[5] for x, y in corners]
    bw, bh = max(tx) - min(tx), max(ty) - min(ty)
    rx0, rx1 = min(r[0], r[2]), max(r[0], r[2])
    ry0, ry1 = min(r[1], r[3]), max(r[1], r[3])
    if bw <= 0 or bh <= 0:
        return _IDENTITY
    sx, sy = (rx1 - rx0) / bw, (ry1 - ry0) / bh
    return (sx, 0.0, 0.0, sy, rx0 - min(tx) * sx, ry0 - min(ty) * sy)


def _walk_annotations(page: Any, sizes: dict, base: Matrix = _IDENTITY) -> None:
    try:
        annots = page.obj.get("/Annots")
        if annots is None:
            return
        annots = list(annots)
    except Exception:
        return
    for annot in annots:
        try:
            ap = annot.get("/AP")
            normal = ap.get("/N") if ap is not None else None
            if normal is None:
                continue
            if isinstance(normal, pikepdf.Stream):
                streams = [normal]
            else:
                streams = [v for v in normal.values() if isinstance(v, pikepdf.Stream)]
            rect = annot.get("/Rect")
            for st in streams:
                amatrix = _annotation_base_matrix(st, rect)
                _enter_form(st, None, _mul(amatrix, base), sizes, frozenset(), 0, base)
        except Exception:
            continue


def _page_resources(page: Any) -> Any:
    """/Resources da página, herdado da árvore /Pages quando ausente (sem criar nada)."""
    node = page.obj
    for _ in range(64):
        try:
            res = node.get("/Resources")
            if res is not None:
                return res
            node = node.get("/Parent")
        except Exception:
            return None
        if node is None:
            return None
    return None


def _user_unit_matrix(page: Any) -> Matrix:
    """Escala do /UserUnit da página (1 unidade = UserUnit/72 polegada)."""
    try:
        unit = float(page.obj.get("/UserUnit", 1.0))
    except Exception:
        return _IDENTITY
    if not math.isfinite(unit) or unit <= 0:
        return _IDENTITY
    return (unit, 0.0, 0.0, unit, 0.0, 0.0)


def image_display_sizes(pdf: pikepdf.Pdf) -> dict[tuple[int, int], tuple[float, float]]:
    """Maior tamanho (largura, altura em pontos) em que cada imagem é desenhada.

    Chave: ``objgen`` do XObject de imagem. Imagens nunca desenhadas não aparecem.
    Inline images são ignoradas. Páginas ilegíveis são puladas.
    """
    sizes: dict[tuple[int, int], tuple[float, float]] = {}
    try:
        pages = list(pdf.pages)
    except Exception:
        return sizes
    for page in pages:
        resources = _page_resources(page)
        base = _user_unit_matrix(page)
        try:
            _walk(page, resources, base, sizes, frozenset(), 0, base)
        except Exception:
            pass
        _walk_annotations(page, sizes, base)
    return sizes


def effective_dpi(px_w: int, px_h: int, size_pt: tuple[float, float]) -> float:
    """DPI efetivo = min(px_w / (w/72), px_h / (h/72)); tamanho não positivo → inf."""
    try:
        w, h = float(size_pt[0]), float(size_pt[1])
    except Exception:
        return float("inf")
    if not (w > 0 and h > 0) or not (math.isfinite(w) and math.isfinite(h)):
        return float("inf")
    return min(px_w / (w / 72.0), px_h / (h / 72.0))
