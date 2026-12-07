"""Testes de tools/_pdf_cleanup.py (dedupe_streams, strip_junk)."""

from __future__ import annotations

import io
import random

import pikepdf
from pikepdf import Name

from livreconvert.tools._pdf_cleanup import dedupe_streams, strip_junk


def _reopen(pdf: pikepdf.Pdf) -> pikepdf.Pdf:
    buf = io.BytesIO()
    pdf.save(buf)
    return pikepdf.open(io.BytesIO(buf.getvalue()))


def _save_size(pdf: pikepdf.Pdf) -> int:
    buf = io.BytesIO()
    pdf.save(buf)
    return len(buf.getvalue())


def _image_data(seed: int = 1, size: int = 30_000) -> bytes:
    # bytes aleatórios: não comprimem, então o tamanho do arquivo reflete o conteúdo
    return random.Random(seed).randbytes(size)


def _make_image(pdf: pikepdf.Pdf, data: bytes, width: int = 100) -> pikepdf.Stream:
    img = pdf.make_stream(data)
    img[Name.Type] = Name.XObject
    img[Name.Subtype] = Name.Image
    img[Name.Width] = width
    img[Name.Height] = 100
    img[Name.ColorSpace] = Name.DeviceGray
    img[Name.BitsPerComponent] = 8
    return img


def _add_page(pdf: pikepdf.Pdf, index: int) -> pikepdf.Object:
    """Página com conteúdo único, criada direto (sem stream órfão de add_blank_page)."""
    content = pdf.make_stream(f"% pagina {index}\n".encode())
    page = pdf.make_indirect(
        pikepdf.Dictionary(
            Type=Name.Page,
            MediaBox=pikepdf.Array([0, 0, 200, 200]),
            Contents=content,
        )
    )
    pdf.pages.append(pikepdf.Page(page))
    return page


def _image_objects(pdf: pikepdf.Pdf) -> list[pikepdf.Object]:
    return [
        o for o in pdf.objects if isinstance(o, pikepdf.Stream) and o.get("/Subtype") == Name.Image
    ]


def test_dedupe_merges_identical_images_on_two_pages():
    pdf = pikepdf.new()
    data = _image_data()
    for i in range(2):
        page = _add_page(pdf, i)
        img = _make_image(pdf, data)  # dois objetos separados, mesmo conteúdo
        page.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im0=img))
    assert len(_image_objects(pdf)) == 2
    size_before = _save_size(pdf)

    removed = dedupe_streams(pdf)
    assert removed == 1

    out = _reopen(pdf)
    images = _image_objects(out)
    assert len(images) == 1
    refs = [p.obj.Resources.XObject.Im0.objgen for p in out.pages]
    assert refs[0] == refs[1]
    assert refs[0] == images[0].objgen
    assert _save_size(out) < size_before - 20_000


def test_dedupe_does_not_merge_same_bytes_with_different_dict():
    pdf = pikepdf.new()
    data = _image_data()
    page0 = _add_page(pdf, 0)
    page1 = _add_page(pdf, 1)
    page0.Resources = pikepdf.Dictionary(
        XObject=pikepdf.Dictionary(Im0=_make_image(pdf, data, width=100))
    )
    page1.Resources = pikepdf.Dictionary(
        XObject=pikepdf.Dictionary(Im0=_make_image(pdf, data, width=200))
    )

    assert dedupe_streams(pdf) == 0
    assert len(_image_objects(pdf)) == 2


def test_dedupe_does_not_merge_different_bytes():
    pdf = pikepdf.new()
    _add_page(pdf, 0).Resources = pikepdf.Dictionary(
        XObject=pikepdf.Dictionary(Im0=_make_image(pdf, _image_data(1)))
    )
    _add_page(pdf, 1).Resources = pikepdf.Dictionary(
        XObject=pikepdf.Dictionary(Im0=_make_image(pdf, _image_data(2)))
    )
    assert dedupe_streams(pdf) == 0
    assert len(_image_objects(pdf)) == 2


def test_dedupe_rewrites_refs_inside_direct_nested_arrays_and_dicts():
    pdf = pikepdf.new()
    content = b"0 0 m 10 10 l S"
    pdf.add_blank_page()
    # dois streams de conteúdo idênticos, referenciados por um array DIRETO em /Contents
    c1 = pdf.make_stream(content)
    c2 = pdf.make_stream(content)
    pdf.pages[0].obj.Contents = pikepdf.Array([c1, c2])
    # e um dicionário direto de recursos apontando para o segundo
    img = _make_image(pdf, _image_data(3))
    img_dup = _make_image(pdf, _image_data(3))
    pdf.pages[0].obj.Resources = pikepdf.Dictionary(
        XObject=pikepdf.Dictionary(Im0=img_dup, Im1=img)
    )

    removed = dedupe_streams(pdf)
    assert removed == 2

    out = _reopen(pdf)
    page = out.pages[0].obj
    contents = list(page.Contents)
    assert contents[0].objgen == contents[1].objgen
    xobjects = page.Resources.XObject
    assert xobjects.Im0.objgen == xobjects.Im1.objgen


def test_dedupe_no_streams_returns_zero_and_saves():
    pdf = pikepdf.new()
    assert dedupe_streams(pdf) == 0
    out = _reopen(pdf)
    assert len(out.pages) == 0


def test_dedupe_pdf_with_pages_but_no_duplicates():
    pdf = pikepdf.new()
    _add_page(pdf, 0).Resources = pikepdf.Dictionary(
        XObject=pikepdf.Dictionary(Im0=_make_image(pdf, _image_data(4)))
    )
    assert dedupe_streams(pdf) == 0
    assert len(_reopen(pdf).pages) == 1


def test_dedupe_empty_pdf_is_noop():
    pdf = pikepdf.new()
    dedupe_streams(pdf)
    strip_junk(pdf)
    out = _reopen(pdf)
    assert len(out.pages) == 0


def test_strip_junk_removes_thumb_and_piece_info_but_keeps_metadata():
    pdf = pikepdf.new()
    pdf.add_blank_page()
    page = pdf.pages[0].obj
    page.Thumb = pdf.make_stream(b"thumbnail-bytes")
    page.PieceInfo = pikepdf.Dictionary(Foo=pikepdf.Dictionary(Private=1))
    pdf.Root.PieceInfo = pikepdf.Dictionary(Bar=pikepdf.Dictionary(Private=2))
    pdf.Root.Metadata = pdf.make_stream(b"<x:xmpmeta/>")
    pdf.Root.Metadata[Name.Type] = Name.Metadata
    pdf.Root.Metadata[Name.Subtype] = Name.XML

    form = pdf.make_stream(b"0 0 m S")
    form[Name.Type] = Name.XObject
    form[Name.Subtype] = Name.Form
    form.BBox = pikepdf.Array([0, 0, 10, 10])
    form.PieceInfo = pikepdf.Dictionary(Baz=pikepdf.Dictionary(Private=3))
    page.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Fm0=form))

    strip_junk(pdf)

    out = _reopen(pdf)
    out_page = out.pages[0].obj
    assert "/Thumb" not in out_page
    assert "/PieceInfo" not in out_page
    assert "/PieceInfo" not in out.Root
    assert "/Metadata" in out.Root
    assert out.Root.Metadata.Subtype == Name.XML
    out_form = out_page.Resources.XObject.Fm0
    assert "/PieceInfo" not in out_form
    assert out_form.read_bytes() == b"0 0 m S"


def test_strip_junk_keeps_annots_acroform_and_names():
    pdf = pikepdf.new()
    pdf.add_blank_page()
    pdf.Root.Names = pikepdf.Dictionary(Dests=pikepdf.Dictionary())
    pdf.Root.AcroForm = pikepdf.Dictionary(Fields=pikepdf.Array())
    pdf.pages[0].obj.Annots = pikepdf.Array()

    strip_junk(pdf)

    out = _reopen(pdf)
    assert "/Names" in out.Root
    assert "/AcroForm" in out.Root
    assert "/Annots" in out.pages[0].obj


def test_strip_junk_on_pdf_without_streams_works():
    pdf = pikepdf.new()
    pdf.add_blank_page()
    strip_junk(pdf)
    assert len(_reopen(pdf).pages) == 1


def test_dedupe_then_strip_junk_roundtrip_reopens():
    pdf = pikepdf.new()
    data = _image_data(5)
    for i in range(3):
        page = _add_page(pdf, i)
        page.Thumb = pdf.make_stream(b"t")
        page.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im0=_make_image(pdf, data)))
    dedupe_streams(pdf)
    strip_junk(pdf)
    out = _reopen(pdf)
    assert len(out.pages) == 3
    assert len(_image_objects(out)) == 1
    assert all("/Thumb" not in p.obj for p in out.pages)
