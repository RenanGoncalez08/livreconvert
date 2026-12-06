import pytest

from livreconvert.core.errors import InvalidInputError
from livreconvert.core.pages import parse_page_spec


@pytest.mark.parametrize(
    "spec,total,expected",
    [
        (None, 3, [0, 1, 2]),
        ("", 3, [0, 1, 2]),
        ("1", 3, [0]),
        ("1-2", 3, [0, 1]),
        ("2-", 4, [1, 2, 3]),
        ("-2", 4, [0, 1]),
        ("3,1", 3, [2, 0]),
        ("1,1,1-2", 3, [0, 1]),
        ("last", 5, [4]),
        (" 1 - 2 , 4 ", 5, [0, 1, 3]),
    ],
)
def test_parse_ok(spec, total, expected):
    assert parse_page_spec(spec, total) == expected


@pytest.mark.parametrize("spec", ["0", "4", "a", "3-1", "1-x", ",", "1--2"])
def test_parse_invalid(spec):
    with pytest.raises(InvalidInputError):
        parse_page_spec(spec, 3)


def test_zero_pages():
    with pytest.raises(InvalidInputError):
        parse_page_spec(None, 0)
