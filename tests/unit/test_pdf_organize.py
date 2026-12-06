"""Testes de tools/pdf_organize.py."""

from __future__ import annotations

import io

import pikepdf
import pypdf
import pytest
from reportlab.lib.pagesizes import A4, letter

from livreconvert.core.errors import InvalidInputError, PasswordError
from livreconvert.tools.pdf_organize import (
    delete_pages,
    extract_pages,
    get_info,
    merge_pdfs,
    reorder_pages,
    rotate_pdf,
    split_pdf,
)


def texts(data: bytes) -> list[str]:
    reader = pypdf.PdfReader(io.BytesIO(data))
    return [p.extract_text().strip() for p in reader.pages]


def nums(data: bytes) -> list[int]:
    return [int(t.split()[-1]) for t in texts(data)]


def rotations(data: bytes) -> list[int]:
    with pikepdf.open(io.BytesIO(data)) as pdf:
        return [int(p.obj.get("/Rotate", 0)) for p in pdf.pages]


@pytest.fixture
def encrypted(pdf3) -> bytes:
    buf = io.BytesIO()
    with pikepdf.open(io.BytesIO(pdf3)) as pdf:
        pdf.save(buf, encryption=pikepdf.Encryption(user="abc", owner="own", R=6))
    return buf.getvalue()


BAD_INPUTS = [b"", b"isto nao e um pdf"]


# --- get_info -------------------------------------------------------------------------------


def test_get_info_basic(pdf3):
    info = get_info(pdf3)
    assert info["pages"] == 3
    assert info["encrypted"] is False
    assert len(info["page_sizes"]) == 3
    w, h = info["page_sizes"][0]
    assert (round(w), round(h)) == (round(A4[0]), round(A4[1]))
    assert isinstance(info["metadata"], dict)


def test_get_info_rotated_swaps_sizes(pdf3):
    info = get_info(rotate_pdf(pdf3, 90, "1"))
    w, h = info["page_sizes"][0]
    assert w > h
    w2, h2 = info["page_sizes"][1]
    assert w2 < h2


def test_get_info_encrypted_without_password(encrypted):
    info = get_info(encrypted)
    assert info["encrypted"] is True
    assert info["pages"] is None
    assert info["page_sizes"] == []


def test_get_info_encrypted_with_password(encrypted):
    info = get_info(encrypted, "abc")
    assert info["encrypted"] is True
    assert info["pages"] == 3


def test_get_info_encrypted_wrong_password(encrypted):
    assert get_info(encrypted, "errada")["pages"] is None


@pytest.mark.parametrize("bad", BAD_INPUTS)
def test_get_info_invalid(bad):
    with pytest.raises(InvalidInputError):
        get_info(bad)


# --- merge ----------------------------------------------------------------------------------


def test_merge_order(pdf_factory):
    a, b = pdf_factory(2, "A"), pdf_factory(3, "B")
    out = merge_pdfs([a, b])
    assert texts(out) == ["A 1", "A 2", "B 1", "B 2", "B 3"]


def test_merge_different_page_sizes(pdf_factory):
    out = merge_pdfs([pdf_factory(1, "A", A4), pdf_factory(1, "B", letter)])
    sizes = get_info(out)["page_sizes"]
    assert round(sizes[0][0]) == round(A4[0])
    assert round(sizes[1][0]) == round(letter[0])


def test_merge_same_file_repeated(pdf3):
    out = merge_pdfs([pdf3, pdf3, pdf3])
    assert nums(out) == [1, 2, 3] * 3


def test_merge_requires_two(pdf3):
    with pytest.raises(InvalidInputError):
        merge_pdfs([pdf3])
    with pytest.raises(InvalidInputError):
        merge_pdfs([])


@pytest.mark.parametrize("bad", BAD_INPUTS)
def test_merge_invalid_member(pdf3, bad):
    with pytest.raises(InvalidInputError, match="Arquivo 2"):
        merge_pdfs([pdf3, bad])


def test_merge_encrypted_member(pdf3, encrypted):
    with pytest.raises(PasswordError):
        merge_pdfs([pdf3, encrypted])


# --- split ----------------------------------------------------------------------------------


def test_split_each(pdf3):
    parts = split_pdf(pdf3)
    assert [n for n, _ in parts] == ["page_001.pdf", "page_002.pdf", "page_003.pdf"]
    assert [nums(d) for _, d in parts] == [[1], [2], [3]]


def test_split_each_single_page(pdf_factory):
    parts = split_pdf(pdf_factory(1))
    assert len(parts) == 1


def test_split_ranges(pdf_factory):
    parts = split_pdf(pdf_factory(5), "ranges", "1-3,4-5")
    assert [n for n, _ in parts] == ["part_01_p1-3.pdf", "part_02_p4-5.pdf"]
    assert nums(parts[0][1]) == [1, 2, 3]
    assert nums(parts[1][1]) == [4, 5]


def test_split_ranges_single_pages_and_last(pdf_factory):
    parts = split_pdf(pdf_factory(4), "ranges", "4, 1,2-last")
    assert [nums(d) for _, d in parts] == [[4], [1], [2, 3, 4]]


@pytest.mark.parametrize("ranges", [None, "", "  ", "1,,2", "1-9", "x", "3-1"])
def test_split_ranges_invalid(pdf3, ranges):
    with pytest.raises(InvalidInputError):
        split_pdf(pdf3, "ranges", ranges)


def test_split_invalid_mode(pdf3):
    with pytest.raises(InvalidInputError):
        split_pdf(pdf3, "xyz")


@pytest.mark.parametrize("bad", BAD_INPUTS)
def test_split_invalid_input(bad):
    with pytest.raises(InvalidInputError):
        split_pdf(bad)


def test_split_encrypted(encrypted):
    with pytest.raises(PasswordError):
        split_pdf(encrypted)


# --- extract / delete -------------------------------------------------------------------------


def test_extract_in_spec_order(pdf_factory):
    out = extract_pages(pdf_factory(5), "5,1-2")
    assert nums(out) == [5, 1, 2]


def test_extract_single_page_pdf(pdf_factory):
    assert nums(extract_pages(pdf_factory(1), "1")) == [1]


@pytest.mark.parametrize("spec", ["4", "0", "abc", "", "  ", None, "3-1"])
def test_extract_invalid_spec(pdf3, spec):
    with pytest.raises(InvalidInputError):
        extract_pages(pdf3, spec)


@pytest.mark.parametrize("bad", BAD_INPUTS)
def test_extract_invalid_input(bad):
    with pytest.raises(InvalidInputError):
        extract_pages(bad, "1")


def test_delete_pages(pdf_factory):
    assert nums(delete_pages(pdf_factory(5), "2,4-5")) == [1, 3]


def test_delete_all_pages_fails(pdf3):
    with pytest.raises(InvalidInputError, match="todas"):
        delete_pages(pdf3, "1-3")


def test_delete_only_page_fails(pdf_factory):
    with pytest.raises(InvalidInputError):
        delete_pages(pdf_factory(1), "1")


@pytest.mark.parametrize("spec", ["9", "", None, "x"])
def test_delete_invalid_spec(pdf3, spec):
    with pytest.raises(InvalidInputError):
        delete_pages(pdf3, spec)


def test_delete_encrypted(encrypted):
    with pytest.raises(PasswordError):
        delete_pages(encrypted, "1")


# --- rotate ---------------------------------------------------------------------------------


def test_rotate_all(pdf3):
    assert rotations(rotate_pdf(pdf3, 90)) == [90, 90, 90]


def test_rotate_selected(pdf3):
    assert rotations(rotate_pdf(pdf3, 180, "2")) == [0, 180, 0]


def test_rotate_adds_to_existing_and_normalises(pdf3):
    once = rotate_pdf(pdf3, 270)
    twice = rotate_pdf(once, 180)
    assert rotations(twice) == [90, 90, 90]
    assert rotations(rotate_pdf(rotate_pdf(pdf3, 90), -90)) == [0, 0, 0]
    assert rotations(rotate_pdf(pdf3, -90)) == [270, 270, 270]


def test_rotate_keeps_content(pdf3):
    assert nums(rotate_pdf(pdf3, 90)) == [1, 2, 3]


@pytest.mark.parametrize("angle", [0, 45, 360, -180, "90", 90.0, None, True])
def test_rotate_invalid_angle(pdf3, angle):
    with pytest.raises(InvalidInputError, match="Ângulo"):
        rotate_pdf(pdf3, angle)


def test_rotate_out_of_range_spec(pdf3):
    with pytest.raises(InvalidInputError):
        rotate_pdf(pdf3, 90, "7")


@pytest.mark.parametrize("bad", BAD_INPUTS)
def test_rotate_invalid_input(bad):
    with pytest.raises(InvalidInputError):
        rotate_pdf(bad, 90)


def test_rotate_single_page(pdf_factory):
    assert rotations(rotate_pdf(pdf_factory(1), 90)) == [90]


# --- reorder --------------------------------------------------------------------------------


def test_reorder(pdf3):
    assert nums(reorder_pages(pdf3, "3,1,2")) == [3, 1, 2]


def test_reorder_with_ranges(pdf_factory):
    assert nums(reorder_pages(pdf_factory(4), "4,1-3")) == [4, 1, 2, 3]


def test_reorder_single_page(pdf_factory):
    assert nums(reorder_pages(pdf_factory(1), "1")) == [1]


@pytest.mark.parametrize("order", ["1,2", "3", "1,2,3,3", "1,1,2,3", "1-3,2", "1,2,4", "", None])
def test_reorder_invalid(pdf3, order):
    with pytest.raises(InvalidInputError):
        reorder_pages(pdf3, order)


@pytest.mark.parametrize("bad", BAD_INPUTS)
def test_reorder_invalid_input(bad):
    with pytest.raises(InvalidInputError):
        reorder_pages(bad, "1")
