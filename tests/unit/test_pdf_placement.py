"""Testes de core/pdf_placement: tamanho exibido das imagens e DPI efetivo."""

from __future__ import annotations

import math

import pikepdf
import pytest

from livreconvert.core.pdf_placement import effective_dpi, image_display_sizes


def _new_pdf():
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(612, 792))
    return pdf


def _image(pdf):
    return pdf.make_stream(
        b"\x00" * 12,
        Type=pikepdf.Name.XObject,
        Subtype=pikepdf.Name.Image,
        Width=2,
        Height=2,
        ColorSpace=pikepdf.Name.DeviceRGB,
        BitsPerComponent=8,
    )


def _form(pdf, content: bytes, xobjects: dict | None = None, **extra):
    d = {"/Type": pikepdf.Name.XObject, "/Subtype": pikepdf.Name.Form, "/BBox": [0, 0, 100, 100]}
    d.update(extra)
    if xobjects is not None:
        d["/Resources"] = pikepdf.Dictionary(XObject=pikepdf.Dictionary(xobjects))
    return pdf.make_stream(content, **{k.lstrip("/"): v for k, v in d.items()})


def _set_page(pdf, content: bytes, xobjects: dict, page_index: int = 0):
    page = pdf.pages[page_index]
    page.obj["/Resources"] = pikepdf.Dictionary(XObject=pikepdf.Dictionary(xobjects))
    page.obj["/Contents"] = pdf.make_stream(content)


def _key(obj):
    return tuple(obj.objgen)


def test_known_size():
    pdf = _new_pdf()
    im = _image(pdf)
    _set_page(pdf, b"q 200 0 0 100 50 60 cm /Im0 Do Q", {"/Im0": im})
    sizes = image_display_sizes(pdf)
    assert sizes[_key(im)] == pytest.approx((200, 100))


def test_same_image_twice_keeps_max_per_axis():
    pdf = _new_pdf()
    im = _image(pdf)
    content = b"q 100 0 0 300 0 0 cm /Im0 Do Q q 400 0 0 50 0 0 cm /Im0 Do Q"
    _set_page(pdf, content, {"/Im0": im})
    assert image_display_sizes(pdf)[_key(im)] == pytest.approx((400, 300))


def test_max_across_pages():
    pdf = _new_pdf()
    pdf.add_blank_page(page_size=(612, 792))
    im = _image(pdf)
    _set_page(pdf, b"q 10 0 0 10 0 0 cm /Im0 Do Q", {"/Im0": im}, 0)
    _set_page(pdf, b"q 80 0 0 70 0 0 cm /Im0 Do Q", {"/Im0": im}, 1)
    assert image_display_sizes(pdf)[_key(im)] == pytest.approx((80, 70))


def test_form_xobject_with_matrix_scaling():
    pdf = _new_pdf()
    im = _image(pdf)
    form = _form(pdf, b"q 50 0 0 20 0 0 cm /Im0 Do Q", {"/Im0": im}, Matrix=[2, 0, 0, 3, 0, 0])
    _set_page(pdf, b"q 1 0 0 1 10 10 cm /Fm0 Do Q", {"/Fm0": form})
    assert image_display_sizes(pdf)[_key(im)] == pytest.approx((100, 60))


def test_form_cm_applies_before_form_matrix():
    # CTM da página (x2) combinada com a /Matrix do Form (x3) => x6.
    pdf = _new_pdf()
    im = _image(pdf)
    form = _form(pdf, b"/Im0 Do", {"/Im0": im}, Matrix=[3, 0, 0, 3, 0, 0])
    _set_page(pdf, b"2 0 0 2 0 0 cm /Fm0 Do", {"/Fm0": form})
    assert image_display_sizes(pdf)[_key(im)] == pytest.approx((6, 6))


def test_form_without_resources_uses_parent():
    pdf = _new_pdf()
    im = _image(pdf)
    form = _form(pdf, b"q 30 0 0 40 0 0 cm /Im0 Do Q")
    _set_page(pdf, b"/Fm0 Do", {"/Fm0": form, "/Im0": im})
    assert image_display_sizes(pdf)[_key(im)] == pytest.approx((30, 40))


def test_rotated_90_degrees():
    pdf = _new_pdf()
    im = _image(pdf)
    # rotação de 90°: a=0 b=100 c=-50 d=0 => largura 100, altura 50
    _set_page(pdf, b"q 0 100 -50 0 200 0 cm /Im0 Do Q", {"/Im0": im})
    assert image_display_sizes(pdf)[_key(im)] == pytest.approx((100, 50))


def test_rotated_45_uses_hypot():
    pdf = _new_pdf()
    im = _image(pdf)
    s = 100 * math.cos(math.pi / 4)
    content = f"q {s:.6f} {s:.6f} {-s:.6f} {s:.6f} 0 0 cm /Im0 Do Q".encode()
    _set_page(pdf, content, {"/Im0": im})
    assert image_display_sizes(pdf)[_key(im)] == pytest.approx((100, 100), rel=1e-4)


def test_nested_q_Q_restores_ctm():
    pdf = _new_pdf()
    im = _image(pdf)
    content = b"q 2 0 0 2 0 0 cm q 5 0 0 5 0 0 cm Q /Im0 Do Q /Im0 Do"
    _set_page(pdf, content, {"/Im0": im})
    # Primeiro Do: CTM = 2x (5x foi descartado). Segundo Do: identidade (1x) -> max = 2x.
    assert image_display_sizes(pdf)[_key(im)] == pytest.approx((2, 2))


def test_unbalanced_Q_does_not_crash():
    pdf = _new_pdf()
    im = _image(pdf)
    _set_page(pdf, b"Q Q 7 0 0 9 0 0 cm /Im0 Do", {"/Im0": im})
    assert image_display_sizes(pdf)[_key(im)] == pytest.approx((7, 9))


def test_cyclic_form_references_terminate():
    pdf = _new_pdf()
    im = _image(pdf)
    a = _form(pdf, b"/Im0 Do /FmB Do", {"/Im0": im})
    b = _form(pdf, b"/FmA Do", {})
    a.Resources.XObject["/FmB"] = b
    b.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary({"/FmA": a}))
    _set_page(pdf, b"10 0 0 10 0 0 cm /FmA Do", {"/FmA": a})
    assert image_display_sizes(pdf)[_key(im)] == pytest.approx((10, 10))


def test_self_referencing_form():
    pdf = _new_pdf()
    f = _form(pdf, b"/Fm Do", {})
    f.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary({"/Fm": f}))
    _set_page(pdf, b"/Fm Do", {"/Fm": f})
    assert image_display_sizes(pdf) == {}


def test_deeply_nested_forms_beyond_limit_do_not_crash():
    pdf = _new_pdf()
    im = _image(pdf)
    inner = _form(pdf, b"/Im0 Do", {"/Im0": im})
    cur = inner
    for _ in range(30):
        cur = _form(pdf, b"/F Do", {"/F": cur})
    _set_page(pdf, b"/F Do", {"/F": cur})
    # Além de 20 níveis a imagem é ignorada, sem exceção.
    assert image_display_sizes(pdf) == {}


def test_garbage_content_stream_page_skipped():
    pdf = _new_pdf()
    pdf.add_blank_page(page_size=(612, 792))
    im = _image(pdf)
    _set_page(pdf, b"q 10 0 0 10 0 0 cm /Im0 Do Q", {"/Im0": im}, 1)
    pdf.pages[0].obj["/Contents"] = pdf.make_stream(b"\x00\xff<<< ((( ID EI BI \x80\x81 [[[")
    sizes = image_display_sizes(pdf)
    assert sizes[_key(im)] == pytest.approx((10, 10))


def test_undecodable_filter_page_skipped():
    pdf = _new_pdf()
    st = pdf.make_stream(b"not flate data", Filter=pikepdf.Name.FlateDecode)
    pdf.pages[0].obj["/Contents"] = st
    assert image_display_sizes(pdf) == {}


def test_image_never_drawn_absent():
    pdf = _new_pdf()
    im = _image(pdf)
    used = _image(pdf)
    _set_page(pdf, b"q 10 0 0 10 0 0 cm /Im1 Do Q", {"/Im0": im, "/Im1": used})
    sizes = image_display_sizes(pdf)
    assert _key(im) not in sizes
    assert _key(used) in sizes


def test_missing_resource_name_ignored():
    pdf = _new_pdf()
    _set_page(pdf, b"/Nope Do", {})
    assert image_display_sizes(pdf) == {}


def test_inline_image_ignored():
    pdf = _new_pdf()
    content = b"q 10 0 0 10 0 0 cm BI /W 1 /H 1 /CS /G /BPC 8 ID \x00 EI Q"
    _set_page(pdf, content, {})
    assert image_display_sizes(pdf) == {}


def test_inherited_resources():
    pdf = _new_pdf()
    im = _image(pdf)
    page = pdf.pages[0]
    pdf.Root.Pages["/Resources"] = pikepdf.Dictionary(XObject=pikepdf.Dictionary({"/Im0": im}))
    if "/Resources" in page.obj:
        del page.obj["/Resources"]
    page.obj["/Contents"] = pdf.make_stream(b"q 33 0 0 44 0 0 cm /Im0 Do Q")
    assert image_display_sizes(pdf)[_key(im)] == pytest.approx((33, 44))


def test_annotation_appearance_stream_scaled_to_rect():
    pdf = _new_pdf()
    im = _image(pdf)
    # Form de 100x100 com imagem preenchendo o bbox; Rect de 50x20 => imagem 50x20.
    form = _form(pdf, b"q 100 0 0 100 0 0 cm /Im0 Do Q", {"/Im0": im})
    annot = pdf.make_indirect(
        pikepdf.Dictionary(
            Type=pikepdf.Name.Annot,
            Subtype=pikepdf.Name.Stamp,
            Rect=[10, 10, 60, 30],
            AP=pikepdf.Dictionary(N=form),
        )
    )
    pdf.pages[0].obj["/Annots"] = pikepdf.Array([annot])
    assert image_display_sizes(pdf)[_key(im)] == pytest.approx((50, 20))


def test_annotation_ap_state_dict():
    pdf = _new_pdf()
    im = _image(pdf)
    form = _form(pdf, b"q 100 0 0 100 0 0 cm /Im0 Do Q", {"/Im0": im})
    annot = pdf.make_indirect(
        pikepdf.Dictionary(
            Type=pikepdf.Name.Annot,
            Subtype=pikepdf.Name.Widget,
            Rect=[0, 0, 200, 100],
            AP=pikepdf.Dictionary(N=pikepdf.Dictionary({"/On": form})),
        )
    )
    pdf.pages[0].obj["/Annots"] = pikepdf.Array([annot])
    assert image_display_sizes(pdf)[_key(im)] == pytest.approx((200, 100))


def test_empty_pdf_without_content():
    assert image_display_sizes(_new_pdf()) == {}


def test_real_reportlab_pdf():
    import io

    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    from tests.conftest import make_image

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(612, 792))
    c.drawImage(ImageReader(io.BytesIO(make_image())), 50, 50, width=144, height=90)
    c.save()
    with pikepdf.open(io.BytesIO(buf.getvalue())) as pdf:
        sizes = image_display_sizes(pdf)
    assert len(sizes) == 1
    ((w, h),) = sizes.values()
    assert (w, h) == pytest.approx((144, 90))


# ---------------------------------------------------------------- effective_dpi


def test_effective_dpi_basic():
    assert effective_dpi(300, 600, (72, 144)) == pytest.approx(300)


def test_effective_dpi_takes_min_axis():
    # 600 px em 1" = 600 dpi; 100 px em 1" = 100 dpi -> min
    assert effective_dpi(600, 100, (72, 72)) == pytest.approx(100)


@pytest.mark.parametrize("size", [(0, 10), (10, 0), (-5, 10), (10, -5), (0, 0)])
def test_effective_dpi_degenerate_sizes_inf(size):
    assert effective_dpi(100, 100, size) == float("inf")


def test_effective_dpi_nan_inf_size():
    assert effective_dpi(100, 100, (float("nan"), 10)) == float("inf")
    assert effective_dpi(100, 100, (float("inf"), 10)) == float("inf")
