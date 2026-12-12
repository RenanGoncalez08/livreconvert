"""Testes do cromo nativo da janela (winchrome). Não dependem de Windows real nem de Qt."""

import sys

import pytest

from livreconvert.gui import winchrome


class FakeDwm:
    """Registra as chamadas de DwmSetWindowAttribute e devolve um HRESULT configurável."""

    def __init__(self, hresult=0, fail_attributes=()):
        self.calls = []
        self.hresult = hresult
        self.fail_attributes = set(fail_attributes)

    def DwmSetWindowAttribute(self, hwnd, attribute, pvattribute, cbattribute):
        value = pvattribute.contents.value
        self.calls.append((hwnd, attribute, value, cbattribute))
        if attribute in self.fail_attributes:
            return 0x80070057  # E_INVALIDARG
        return self.hresult

    def values(self):
        return {attribute: value for _, attribute, value, _ in self.calls}


def fake_dwm_attrs(dwm):
    return [attribute for _, attribute, _, _ in dwm.calls]


class FakeUser32:
    def __init__(self, flag=1, ok=1):
        self.flag = flag
        self.ok = ok
        self.calls = []

    def SystemParametersInfoW(self, action, ui_param, pv_param, win_ini):
        self.calls.append((action, ui_param, win_ini))
        pv_param.contents.value = self.flag
        return self.ok


@pytest.fixture
def windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")


@pytest.fixture
def fake_dwm(monkeypatch, windows):
    dwm = FakeDwm()
    monkeypatch.setattr(winchrome, "_get_dwmapi", lambda: dwm)
    return dwm


# colorref ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("hex_color", "expected"),
    [
        ("#000000", 0x000000),
        ("#FFFFFF", 0xFFFFFF),
        ("#FF0000", 0x0000FF),  # vermelho: byte baixo do COLORREF
        ("#00FF00", 0x00FF00),
        ("#0000FF", 0xFF0000),  # azul: byte alto do COLORREF
        ("#155E75", 0x755E15),
        ("#4fa8c2", 0xC2A84F),  # minúsculas também valem
        ("#F3F3F3", 0xF3F3F3),
    ],
)
def test_colorref_converts_rrggbb_to_bbggrr(hex_color, expected):
    assert winchrome.colorref(hex_color) == expected


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "#",
        "#FFF",
        "#FFFFFFF",
        "#GGGGGG",
        "FFFFFF",
        "#12345",
        " #FFFFFF",
        "#FFFFFF ",
        None,
        0xFFFFFF,
    ],
)
def test_colorref_rejects_invalid_values(bad):
    with pytest.raises(ValueError):
        winchrome.colorref(bad)


# apply_window_chrome ----------------------------------------------------


def test_returns_false_outside_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")

    def boom():
        raise AssertionError("não deve tentar carregar dwmapi fora do Windows")

    monkeypatch.setattr(winchrome, "_get_dwmapi", boom)
    assert (
        winchrome.apply_window_chrome(1234, dark=True, caption="#202020", border="#3A3A3A") is False
    )


def test_hwnd_zero_does_nothing(fake_dwm):
    assert winchrome.apply_window_chrome(0, dark=True, caption="#202020", border="#3A3A3A") is False
    assert fake_dwm.calls == []


def test_applies_all_attributes_with_expected_values(fake_dwm):
    result = winchrome.apply_window_chrome(4242, dark=True, caption="#202020", border="#3A3A3A")
    assert result is True
    assert [call[0] for call in fake_dwm.calls] == [4242] * 4
    values = fake_dwm.values()
    assert values[20] == 1  # DWMWA_USE_IMMERSIVE_DARK_MODE
    assert values[33] == 2  # DWMWA_WINDOW_CORNER_PREFERENCE = DWMWCP_ROUND
    assert values[34] == winchrome.colorref("#3A3A3A")  # DWMWA_BORDER_COLOR
    assert values[35] == winchrome.colorref("#202020")  # DWMWA_CAPTION_COLOR
    # BOOL e DWORD: 4 bytes cada um
    assert all(call[3] == 4 for call in fake_dwm.calls)


def test_light_theme_sends_dark_mode_off(fake_dwm):
    assert winchrome.apply_window_chrome(7, dark=False, caption="#F3F3F3", border="#E5E5E5") is True
    assert fake_dwm.values()[20] == 0


def test_returns_false_when_dark_mode_hresult_fails(monkeypatch, windows):
    dwm = FakeDwm(fail_attributes={20})
    monkeypatch.setattr(winchrome, "_get_dwmapi", lambda: dwm)
    result = winchrome.apply_window_chrome(7, dark=True, caption="#202020", border="#3A3A3A")
    assert result is False
    # os demais atributos continuam sendo tentados
    assert set(fake_dwm_attrs(dwm)) == {20, 33, 34, 35}


def test_invalid_color_skips_only_that_attribute(fake_dwm):
    result = winchrome.apply_window_chrome(9, dark=True, caption="nope", border="#3A3A3A")
    assert result is True
    assert set(fake_dwm_attrs(fake_dwm)) == {20, 33, 34}


def test_does_not_raise_when_dwmapi_cannot_load(monkeypatch, windows):
    def fail():
        raise OSError("dwmapi indisponível")

    monkeypatch.setattr(winchrome, "_get_dwmapi", fail)
    assert winchrome.apply_window_chrome(5, dark=True, caption="#202020", border="#3A3A3A") is False


def test_does_not_raise_when_call_throws(monkeypatch, windows):
    class Broken:
        def DwmSetWindowAttribute(self, *args):
            raise OSError("falha na chamada")

    monkeypatch.setattr(winchrome, "_get_dwmapi", lambda: Broken())
    assert (
        winchrome.apply_window_chrome(5, dark=False, caption="#F3F3F3", border="#E5E5E5") is False
    )


def test_does_not_raise_when_nonstring_color_passed(fake_dwm):
    assert winchrome.apply_window_chrome(3, dark=True, caption=None, border=None) is True


# animations_enabled -----------------------------------------------------


def test_animations_enabled_true_outside_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert winchrome.animations_enabled() is True


def test_animations_enabled_reads_spi_flag(monkeypatch, windows):
    user32 = FakeUser32(flag=1)
    monkeypatch.setattr(winchrome, "_get_user32", lambda: user32)
    assert winchrome.animations_enabled() is True
    assert user32.calls == [(winchrome.SPI_GETCLIENTAREAANIMATION, 0, 0)]
    assert winchrome.SPI_GETCLIENTAREAANIMATION == 0x1042


def test_animations_disabled_when_flag_is_zero(monkeypatch, windows):
    monkeypatch.setattr(winchrome, "_get_user32", lambda: FakeUser32(flag=0))
    assert winchrome.animations_enabled() is False


def test_animations_default_true_when_call_fails(monkeypatch, windows):
    monkeypatch.setattr(winchrome, "_get_user32", lambda: FakeUser32(flag=0, ok=0))
    assert winchrome.animations_enabled() is True


def test_animations_default_true_when_load_fails(monkeypatch, windows):
    def fail():
        raise OSError("user32 indisponível")

    monkeypatch.setattr(winchrome, "_get_user32", fail)
    assert winchrome.animations_enabled() is True


# ícone da classe ----------------------------------------------------------


class FakeIconUser32:
    def __init__(self, big=0x111, small=0x222, boom=False):
        self.class_calls = []
        self.msgs = []
        self.big = big
        self.small = small
        self.boom = boom

    def SetClassLongPtrW(self, hwnd, index, value):
        if self.boom:
            raise OSError("falhou")
        self.class_calls.append((hwnd, index, value))
        return 0

    def SendMessageW(self, hwnd, msg, wparam, lparam):
        self.msgs.append((hwnd, msg, wparam))
        return self.big if wparam == winchrome.ICON_BIG else self.small


@pytest.fixture
def fake_icons(monkeypatch, windows):
    u = FakeIconUser32()
    monkeypatch.setattr(winchrome, "_get_user32_icons", lambda: u)
    return u


def test_class_icon_indexes_are_gclp_values():
    assert winchrome.GCLP_HICON == -14
    assert winchrome.GCLP_HICONSM == -34


def test_set_class_icon_sets_big_and_small(fake_icons):
    assert winchrome.set_class_icon(7, 0xAA, 0xBB) is True
    assert fake_icons.class_calls == [(7, -14, 0xAA), (7, -34, 0xBB)]


def test_set_class_icon_rejects_null_handles(fake_icons):
    assert winchrome.set_class_icon(0, 1, 2) is False
    assert winchrome.set_class_icon(7, 0, 2) is False
    assert winchrome.set_class_icon(7, 1, 0) is False
    assert fake_icons.class_calls == []


def test_set_class_icon_never_raises(monkeypatch, windows):
    monkeypatch.setattr(winchrome, "_get_user32_icons", lambda: FakeIconUser32(boom=True))
    assert winchrome.set_class_icon(7, 1, 2) is False


def test_set_class_icon_outside_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert winchrome.set_class_icon(7, 1, 2) is False
    assert winchrome.get_window_icons(7) == (0, 0)
    assert winchrome.apply_class_icon_from_window(7) is False


def test_get_window_icons_uses_wm_geticon(fake_icons):
    assert winchrome.get_window_icons(9) == (0x111, 0x222)
    assert (9, 0x7F, 1) in fake_icons.msgs and (9, 0x7F, 0) in fake_icons.msgs


def test_apply_class_icon_from_window_copies_qt_icons(fake_icons):
    assert winchrome.apply_class_icon_from_window(9) is True
    assert fake_icons.class_calls == [(9, -14, 0x111), (9, -34, 0x222)]


def test_apply_class_icon_falls_back_when_one_size_missing(monkeypatch, windows):
    u = FakeIconUser32(big=0, small=0x222)
    monkeypatch.setattr(winchrome, "_get_user32_icons", lambda: u)
    assert winchrome.apply_class_icon_from_window(9) is True
    assert u.class_calls == [(9, -14, 0x222), (9, -34, 0x222)]


def test_apply_class_icon_without_any_icon_is_false(monkeypatch, windows):
    monkeypatch.setattr(winchrome, "_get_user32_icons", lambda: FakeIconUser32(big=0, small=0))
    assert winchrome.apply_class_icon_from_window(9) is False
