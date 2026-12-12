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
    "canvas": "#f2f3f5",
    "surface": "#ffffff",
    "line": "#d9dce1",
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
    "canvas": "#15181c",
    "surface": "#1d2126",
    "line": "#2f353d",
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
    assert theme.tokens("anything")["canvas"] == LIGHT["canvas"]


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_stylesheet_uses_tokens_and_has_no_unresolved_placeholders(mode):
    qss = theme.stylesheet(mode)
    t = theme.tokens(mode)
    for key in ("canvas", "surface", "line", "accent", "danger", "warning"):
        assert t[key] in qss
    assert qss.count("{") == qss.count("}")
    assert "{t[" not in qss and "}}" not in qss


def test_stylesheets_differ_between_modes():
    assert theme.stylesheet("light") != theme.stylesheet("dark")


def test_stylesheet_is_accepted_by_qt(qapp_theme):
    qapp_theme.setStyleSheet(theme.stylesheet("dark"))
    assert "#15181c" in qapp_theme.styleSheet()
    qapp_theme.setStyleSheet("")


@pytest.fixture
def qapp_theme():
    return _APP


def test_palette_roles(qapp_theme):
    pal = theme.palette("dark")
    assert pal.color(QPalette.ColorRole.Window) == QColor("#15181c")
    assert pal.color(QPalette.ColorRole.Base) == QColor("#1d2126")
    assert pal.color(QPalette.ColorRole.WindowText) == QColor("#e5e7ea")
    assert pal.color(QPalette.ColorRole.Highlight) == QColor("#4fa8c2")
    assert pal.color(QPalette.ColorRole.HighlightedText) == QColor("#0b1f26")
    light = theme.palette("light")
    assert light.color(QPalette.ColorRole.Window) == QColor("#f2f3f5")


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
