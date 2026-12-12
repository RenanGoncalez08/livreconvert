"""Tema da interface nativa: tokens, QSS e paleta (offscreen)."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from livreconvert.gui import theme

_APP = QApplication.instance() or QApplication([])  # uma só por processo; criada na importação

LIGHT = {
    "base": "#f3f3f3",
    "layer": "#f9f9f9",
    "card": "#ffffff",
    "line": "#e5e5e5",
    "stroke_strong": "#c8c8c8",
    "hover_fill": "#0a000000",
    "press_fill": "#06000000",
    "ink": "#1c2128",
    "ink2": "#596270",
    "accent": "#155e75",
    "accent_hover": "#0e4b5e",
    "accent_subtle": "#e2eef2",
    "success": "#1d7344",
    "danger": "#b42318",
    "warning": "#9a5b00",
}
DARK = {
    "base": "#202020",
    "layer": "#272727",
    "card": "#2d2d2d",
    "line": "#3a3a3a",
    "stroke_strong": "#4a4a4a",
    "hover_fill": "#0fffffff",
    "press_fill": "#0affffff",
    "ink": "#e5e7ea",
    "ink2": "#9aa3ae",
    "accent": "#4fa8c2",
    "accent_hover": "#6bbbd2",
    "accent_ink": "#0b1f26",
    "accent_subtle": "#17323b",
    "success": "#4cb97e",
    "danger": "#f0766b",
    "warning": "#d9a441",
}


def test_tokens_match_design_doc():
    for key, value in LIGHT.items():
        assert theme.tokens("light")[key] == value
    for key, value in DARK.items():
        assert theme.tokens("dark")[key] == value
    assert theme.tokens("light")["accent_ink"] == "#ffffff"
    assert theme.tokens("anything")["base"] == LIGHT["base"]


def test_legacy_names_alias_the_new_layers():
    for mode in ("light", "dark"):
        t = theme.tokens(mode)
        assert t["canvas"] == t["base"] and t["surface"] == t["card"]


def _luminance(color: str) -> float:
    c = QColor(color)

    def lin(v: float) -> float:
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(c.redF()) + 0.7152 * lin(c.greenF()) + 0.0722 * lin(c.blueF())


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_text_keeps_aa_contrast_on_every_layer(mode):
    t = theme.tokens(mode)
    for layer in ("base", "layer", "card"):
        assert _contrast(t["ink"], t[layer]) >= 4.5
        assert _contrast(t["ink2"], t[layer]) >= 4.5
    assert _contrast(t["accent_ink"], t["accent"]) >= 4.5
    for state in ("success", "danger", "warning", "accent"):
        assert _contrast(t[state], t["card"]) >= 4.5


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_layers_are_ordered_and_hover_fills_are_translucent(mode):
    t = theme.tokens(mode)
    lum = {k: _luminance(t[k]) for k in ("base", "layer", "card")}
    ordered = sorted(lum, key=lum.get)
    # claro: base < layer < card; escuro: base < layer < card também (cada camada sobe um tom)
    assert ordered == ["base", "layer", "card"]
    for key in ("hover_fill", "press_fill", "select_fill"):
        assert 0 < QColor(t[key]).alpha() < 40
    assert QColor(t["select_fill"]).alpha() > QColor(t["hover_fill"]).alpha()


def test_over_and_css_handle_translucent_tokens():
    assert theme.over("#80000000", "#ffffff") == "#7f7f7f"
    assert theme.over("#ff112233", "#ffffff") == "#112233"
    assert theme.css("#0a000000") == "rgba(0, 0, 0, 10)"
    assert theme.css("#123456") == "#123456"


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_stylesheet_uses_tokens_and_has_no_unresolved_placeholders(mode):
    qss = theme.stylesheet(mode)
    t = theme.tokens(mode)
    for key in ("base", "card", "line", "stroke_strong", "accent", "danger", "warning"):
        assert t[key] in qss
    assert qss.count("{") == qss.count("}")
    assert "{t[" not in qss and "}}" not in qss


def test_stylesheets_differ_between_modes():
    assert theme.stylesheet("light") != theme.stylesheet("dark")


def test_stylesheet_is_accepted_by_qt(qapp_theme):
    qapp_theme.setStyleSheet(theme.stylesheet("dark"))
    assert "#202020" in qapp_theme.styleSheet()
    qapp_theme.setStyleSheet("")


@pytest.fixture
def qapp_theme():
    return _APP


def test_palette_roles(qapp_theme):
    pal = theme.palette("dark")
    assert pal.color(QPalette.ColorRole.Window) == QColor("#202020")
    assert pal.color(QPalette.ColorRole.Base) == QColor("#2d2d2d")
    assert pal.color(QPalette.ColorRole.AlternateBase) == QColor("#272727")
    assert pal.color(QPalette.ColorRole.WindowText) == QColor("#e5e7ea")
    assert pal.color(QPalette.ColorRole.Highlight) == QColor("#4fa8c2")
    assert pal.color(QPalette.ColorRole.HighlightedText) == QColor("#0b1f26")
    light = theme.palette("light")
    assert light.color(QPalette.ColorRole.Window) == QColor("#f3f3f3")


def test_mix_equals_css_opacity():
    assert theme.mix("#000000", "#ffffff", 0.5) == "#808080"
    assert theme.mix("#155e75", "#ffffff", 1.0) == "#155e75"
    assert theme.mix("#155e75", "#ffffff", 0.0) == "#ffffff"
    assert theme.mix("#155e75", "#ffffff", 5) == "#155e75"  # fora do limite é travado


def test_resolve_mode_follows_preference_then_system():
    assert theme.resolve_mode("light", True) == "light"
    assert theme.resolve_mode("dark", False) == "dark"
    assert theme.resolve_mode("system", True) == "dark"
    assert theme.resolve_mode("system", False) == "light"
    assert theme.resolve_mode("lixo", True) == "dark"


def test_theme_prefs_cycle_order():
    assert theme.THEME_PREFS == ("system", "light", "dark")


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_stylesheet_has_fluent_textbox_and_no_topbar_border(mode):
    qss = theme.stylesheet(mode)
    t = theme.tokens(mode)
    # borda inferior forte e, com foco, 2 px na cor de destaque
    assert f"border-bottom: 1px solid {t['stroke_strong']}" in qss
    assert f"border-bottom: 2px solid {t['accent']}" in qss
    topbar = next(line for line in qss.splitlines() if line.startswith("QWidget#Topbar"))
    assert "border-bottom" not in topbar and "border: none" in topbar
    assert "background: transparent" in next(
        line for line in qss.splitlines() if line.startswith("QWidget#Content")
    )
