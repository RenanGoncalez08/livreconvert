"""Bug 010: mensagem de imagem inválida vazava texto interno do Pillow (ex.: '<_io.BytesIO ...>')."""

import pytest

from livreconvert.core.errors import InvalidInputError
from livreconvert.tools import image_tools

pytestmark = pytest.mark.regression


@pytest.mark.parametrize("data", [b"garbage" * 100, b"%PDF-1.7\n" + b"x" * 200])
def test_invalid_image_message_has_no_internals(data):
    with pytest.raises(InvalidInputError) as info:
        image_tools.convert_image(data, "png")
    msg = str(info.value)
    assert "BytesIO" not in msg
    assert "0x" not in msg
    assert "cannot identify" not in msg
