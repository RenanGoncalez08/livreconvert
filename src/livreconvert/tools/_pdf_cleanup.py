"""Limpeza estrutural de PDFs: remove streams duplicados e lixo de pré-visualização.

Funções puras sobre objetos pikepdf já abertos (sem rede, sem disco). Nunca lançam por
estruturas estranhas: trabalho por objeto é defensivo e falhas individuais são ignoradas.
"""

from __future__ import annotations

import contextlib
import hashlib

import pikepdf
from pikepdf import Name

_MAX_DEPTH = 64


def _canon(obj: object, depth: int = 0) -> str:
    """Serialização canônica de um valor de dicionário (referências indiretas por objgen)."""
    if depth > _MAX_DEPTH:
        return "<deep>"
    if isinstance(obj, pikepdf.Object) and obj.is_indirect:
        num, gen = obj.objgen
        return f"R{num} {gen}"
    if isinstance(obj, pikepdf.Dictionary):
        items = [f"{key} {_canon(obj[key], depth + 1)}" for key in sorted(obj.keys())]
        return "<<" + " ".join(items) + ">>"
    if isinstance(obj, pikepdf.Array):
        return "[" + " ".join(_canon(item, depth + 1) for item in obj) + "]"
    if isinstance(obj, pikepdf.Name):
        return f"N{obj}"
    if isinstance(obj, pikepdf.String):
        return f"S{bytes(obj)!r}"
    return f"{type(obj).__name__}:{obj}"


def _stream_signature(stream: pikepdf.Stream) -> str:
    """sha256 do dicionário do stream (sem /Length) + bytes crus. Igual = mesmo conteúdo."""
    sdict = stream.stream_dict
    parts = [f"{key} {_canon(sdict[key])}" for key in sorted(sdict.keys()) if key != "/Length"]
    digest = hashlib.sha256()
    digest.update("\n".join(parts).encode("utf-8", errors="backslashreplace"))
    digest.update(b"\x00")
    digest.update(stream.read_raw_bytes())
    return digest.hexdigest()


def _redirect_children(container: pikepdf.Object, redirect: dict, depth: int = 0) -> int:
    """Reaponta referências indiretas duplicadas nos filhos de `container`.

    Desce só em objetos diretos (não-indiretos) para não entrar em ciclos; objetos indiretos
    são tratados individualmente pelo chamador.
    """
    if depth > _MAX_DEPTH:
        return 0
    count = 0
    if isinstance(container, pikepdf.Stream):
        target = container.stream_dict
    elif isinstance(container, (pikepdf.Dictionary, pikepdf.Array)):
        target = container
    else:
        return 0

    if isinstance(target, pikepdf.Array):
        keys: list = list(range(len(target)))
    else:
        keys = list(target.keys())

    for key in keys:
        value = target[key]
        if isinstance(value, pikepdf.Object) and value.is_indirect:
            if value.objgen in redirect:
                target[key] = redirect[value.objgen]
                count += 1
        elif isinstance(value, (pikepdf.Dictionary, pikepdf.Array)):
            count += _redirect_children(value, redirect, depth + 1)
    return count


def dedupe_streams(pdf: pikepdf.Pdf) -> int:
    """Funde streams idênticos (mesmo dicionário sem /Length e mesmos bytes crus).

    Para cada grupo de duplicatas, o canônico é o de menor objgen; toda referência a um
    duplicado (em objetos indiretos, dicionários/arrays aninhados e no trailer) passa a
    apontar para o canônico. Os duplicados ficam órfãos e o qpdf os descarta ao salvar.

    Devolve quantos objetos duplicados foram redirecionados.
    """
    groups: dict[str, list[tuple[int, int]]] = {}
    streams: dict[tuple[int, int], pikepdf.Stream] = {}
    for obj in list(pdf.objects):
        if not isinstance(obj, pikepdf.Stream) or not obj.is_indirect:
            continue
        # objeto estranho (ex.: bytes crus ilegíveis): simplesmente não deduplica
        with contextlib.suppress(Exception):
            if obj.get("/Type") == Name.XRef:
                continue
            signature = _stream_signature(obj)
            streams[obj.objgen] = obj
            groups.setdefault(signature, []).append(obj.objgen)

    redirect: dict[tuple[int, int], pikepdf.Object] = {}
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort()
        canonical = streams[members[0]]
        for objgen in members[1:]:
            redirect[objgen] = canonical
    if not redirect:
        return 0

    for obj in list(pdf.objects):
        if not isinstance(obj, (pikepdf.Dictionary, pikepdf.Array, pikepdf.Stream)):
            continue
        if obj.is_indirect and obj.objgen in redirect:
            continue  # duplicado: vai ser descartado, não precisa reescrever
        with contextlib.suppress(Exception):
            _redirect_children(obj, redirect)
    with contextlib.suppress(Exception):
        _redirect_children(pdf.trailer, redirect)

    return len(redirect)


def _drop(obj: pikepdf.Object, key: str) -> None:
    """Remove `key` do dicionário (ou do dicionário de um stream), se existir."""
    target = obj.stream_dict if isinstance(obj, pikepdf.Stream) else obj
    if key in target:
        del target[key]


def strip_junk(pdf: pikepdf.Pdf) -> None:
    """Remove lixo de pré-visualização e de aplicativos: /Thumb e /PieceInfo.

    Atua em /Thumb e /PieceInfo das páginas, /PieceInfo do catálogo e /PieceInfo dos
    Form XObjects. Não mexe em XMP (/Metadata), estrutura, formulários, links ou anexos.
    """
    with contextlib.suppress(Exception):
        pages = list(pdf.pages)
        for page in pages:
            with contextlib.suppress(Exception):
                _drop(page.obj, "/Thumb")
                _drop(page.obj, "/PieceInfo")

    with contextlib.suppress(Exception):
        _drop(pdf.Root, "/PieceInfo")

    for obj in list(pdf.objects):
        with contextlib.suppress(Exception):
            if isinstance(obj, pikepdf.Stream) and obj.get("/Subtype") == Name.Form:
                _drop(obj, "/PieceInfo")
