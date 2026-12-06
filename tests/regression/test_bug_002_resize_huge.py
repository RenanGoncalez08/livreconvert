import pytest

from livreconvert.core.errors import InvalidInputError
from livreconvert.tools.image_tools import resize_image

pytestmark = pytest.mark.regression


@pytest.mark.parametrize("kw", [
    {"width": 10**9}, {"height": 10**9}, {"width": 1e308}, {"height": 1e308},
    {"width": 100000, "height": 100000}, {"percent": 1000},
])
def test_resize_to_gigantic_size_is_rejected(image_factory, kw):
    data = image_factory("PNG", size=(9000, 9000), mode="1", color=0) if "percent" in kw else image_factory()
    with pytest.raises(InvalidInputError):
        resize_image(data, **kw)
