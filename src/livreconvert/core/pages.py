"""Interpretação de intervalos de páginas digitados pelo usuário (1-based)."""

from __future__ import annotations

from .errors import InvalidInputError


def parse_page_spec(spec: str | None, total: int) -> list[int]:
    """Converte "1-3,5,8-" em índices 0-based, em ordem, sem duplicatas.

    - ``None`` ou string vazia => todas as páginas.
    - "N-" vai até a última página; "-N" começa na primeira.
    - "last" / "end" podem ser usados como número da última página.
    Levanta InvalidInputError para sintaxe inválida ou página fora de 1..total.
    """
    if total < 1:
        raise InvalidInputError("Documento sem páginas.")
    if spec is not None and not isinstance(spec, str):
        raise InvalidInputError("Intervalo de páginas deve ser um texto (ex.: 1-3,5).")
    if spec is None or not spec.strip():
        return list(range(total))

    def num(tok: str) -> int:
        tok = tok.strip().lower()
        if tok in ("last", "end"):
            return total
        if not tok.isdigit():
            raise InvalidInputError(f"Intervalo de páginas inválido: {spec!r}")
        n = int(tok)
        if not 1 <= n <= total:
            raise InvalidInputError(f"Página {n} fora do intervalo 1-{total}.")
        return n

    out: list[int] = []
    seen: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            start = num(a) if a.strip() else 1
            end = num(b) if b.strip() else total
            if start > end:
                raise InvalidInputError(f"Intervalo invertido: {part!r}")
            rng = range(start, end + 1)
        else:
            rng = range(num(part), num(part) + 1)
        for p in rng:
            if p - 1 not in seen:
                seen.add(p - 1)
                out.append(p - 1)
    if not out:
        raise InvalidInputError(f"Nenhuma página selecionada: {spec!r}")
    return out
