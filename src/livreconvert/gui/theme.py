"""Tema da interface nativa: tokens de cor de docs/DESIGN.md (e api/static/app.css) -> QSS e QPalette.

Os controles principais (botões, itens da barra lateral, zona de soltar, régua) são desenhados
em ``widgets.py`` com os mesmos tokens; o QSS gerado aqui cobre o resto (janela, campos, avisos,
barras de rolagem, dicas).
"""

from __future__ import annotations

from typing import Literal

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette

Mode = Literal["light", "dark"]

TOKENS: dict[str, dict[str, str]] = {
    "light": {
        "canvas": "#f2f3f5",
        "surface": "#ffffff",
        "line": "#d9dce1",
        "ink": "#1c2128",
        "ink2": "#596270",
        "accent": "#155e75",
        "accent_hover": "#0e4b5e",
        "accent_ink": "#ffffff",
        "accent_subtle": "#e2eef2",
        "success": "#1d7344",
        "danger": "#b42318",
        "warning": "#9a5b00",
    },
    "dark": {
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
    },
}

# Pilha de fontes de app.css (a primeira instalada vence; a IBM Plex Sans vem empacotada).
FONT_FALLBACKS = ("Segoe UI Variable Text", "Segoe UI", "Helvetica Neue", "Arial", "sans-serif")

THEME_PREFS = ("system", "light", "dark")


def tokens(mode: str) -> dict[str, str]:
    """Tokens do modo ("light" ou "dark"); qualquer outro valor cai no claro."""
    return TOKENS["dark" if mode == "dark" else "light"]


def mix(fg: str, bg: str, alpha: float) -> str:
    """Cor de ``fg`` com opacidade ``alpha`` sobre ``bg`` (equivale a ``opacity`` do CSS)."""
    a = max(0.0, min(1.0, alpha))
    c1, c2 = QColor(fg), QColor(bg)
    r = round(c1.red() * a + c2.red() * (1 - a))
    g = round(c1.green() * a + c2.green() * (1 - a))
    b = round(c1.blue() * a + c2.blue() * (1 - a))
    return QColor(r, g, b).name()


def palette(mode: str) -> QPalette:
    t = tokens(mode)
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: t["canvas"],
        QPalette.ColorRole.WindowText: t["ink"],
        QPalette.ColorRole.Base: t["surface"],
        QPalette.ColorRole.AlternateBase: t["canvas"],
        QPalette.ColorRole.Text: t["ink"],
        QPalette.ColorRole.Button: t["surface"],
        QPalette.ColorRole.ButtonText: t["ink"],
        QPalette.ColorRole.ToolTipBase: t["surface"],
        QPalette.ColorRole.ToolTipText: t["ink"],
        QPalette.ColorRole.Highlight: t["accent"],
        QPalette.ColorRole.HighlightedText: t["accent_ink"],
        QPalette.ColorRole.Link: t["accent"],
        QPalette.ColorRole.PlaceholderText: t["ink2"],
    }
    for role, value in roles.items():
        pal.setColor(role, QColor(value))
    disabled = QPalette.ColorGroup.Disabled
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        pal.setColor(disabled, role, QColor(mix(t["ink"], t["surface"], 0.55)))
    return pal


def resolve_mode(pref: str, system_dark: bool) -> Mode:
    """Preferência ("system", "light" ou "dark") -> modo efetivo."""
    if pref == "dark":
        return "dark"
    if pref == "light":
        return "light"
    return "dark" if system_dark else "light"


def system_is_dark() -> bool:
    """Esquema de cores do sistema (Qt 6.5+); sem informação, claro."""
    from PySide6.QtGui import QGuiApplication

    try:
        hints = QGuiApplication.styleHints()
        return hints.colorScheme() == Qt.ColorScheme.Dark
    except Exception:  # noqa: BLE001
        return False


def stylesheet(mode: str) -> str:
    """QSS do modo. Controles desenhados à mão (Button, SideItem, ...) não dependem dele."""
    t = tokens(mode)
    handle = mix(t["ink2"], t["surface"], 0.45)
    handle_hover = mix(t["ink2"], t["surface"], 0.75)
    dis_ink = mix(t["ink"], t["surface"], 0.55)
    dis_line = mix(t["line"], t["surface"], 0.55)
    return f"""
QMainWindow, QWidget#Root {{ background: {t["canvas"]}; }}
QLabel {{ background: transparent; }}
QToolTip {{
    background: {t["surface"]}; color: {t["ink"]}; border: 1px solid {t["line"]};
    border-radius: 4px; padding: 4px 8px;
}}

/* ---------- topo e estrutura ---------- */
QWidget#Topbar {{ background: {t["canvas"]}; border: none; border-bottom: 1px solid {t["line"]}; }}
QFrame#Sidebar {{ background: {t["canvas"]}; border: none; border-right: 1px solid {t["line"]}; }}
QFrame#SidebarAbout {{ background: transparent; border: none; border-top: 1px solid {t["line"]}; }}
QWidget#Main {{ background: {t["surface"]}; }}
QWidget#Content {{ background: {t["surface"]}; }}
QWidget#BarArea {{ background: {t["surface"]}; border: none; border-top: 1px solid {t["line"]}; }}
QWidget#Backdrop {{ background: rgba(0, 0, 0, 102); }}
QFrame#Divider {{ background: {t["line"]}; border: none; max-height: 1px; min-height: 1px; }}
QFrame#DividerV {{ background: {t["line"]}; border: none; max-width: 1px; min-width: 1px; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

/* ---------- barras de rolagem ---------- */
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; border: none; }}
QScrollBar::handle:vertical {{
    background: {handle}; min-height: 32px; border-radius: 3px; margin: 2px 2px 2px 4px;
}}
QScrollBar::handle:vertical:hover {{ background: {handle_hover}; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0; border: none; }}
QScrollBar::handle:horizontal {{
    background: {handle}; min-width: 32px; border-radius: 4px; margin: 2px 2px 2px 2px;
}}
QScrollBar::handle:horizontal:hover {{ background: {handle_hover}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; background: none; border: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ---------- campos ---------- */
QLineEdit {{
    background: {t["surface"]}; color: {t["ink"]}; border: 1px solid {t["line"]};
    border-radius: 4px; padding: 0 6px; min-height: 30px; max-height: 30px;
    selection-background-color: {t["accent"]}; selection-color: {t["accent_ink"]};
}}
QLineEdit:hover {{ border-color: {t["ink2"]}; }}
QLineEdit:disabled {{ color: {dis_ink}; border-color: {dis_line}; }}
QLineEdit#Search {{ padding: 0 56px 0 30px; border-color: {t["line"]}; }}
QLineEdit#Search:hover {{ border-color: {t["line"]}; }}
QComboBox {{
    background: {t["surface"]}; color: {t["ink"]}; border: 1px solid {t["line"]};
    border-radius: 4px; padding: 0 28px 0 12px; min-height: 30px; max-height: 30px;
}}
QComboBox:hover {{ border-color: {t["ink2"]}; }}
QComboBox:disabled {{ color: {dis_ink}; border-color: {dis_line}; }}
QComboBox::drop-down {{ border: none; width: 0; }}
QComboBox::down-arrow {{ image: none; width: 0; height: 0; }}
QComboBox QAbstractItemView {{
    background: {t["surface"]}; color: {t["ink"]}; border: 1px solid {t["line"]};
    selection-background-color: {t["accent_subtle"]}; selection-color: {t["ink"]};
    outline: none; padding: 4px;
}}
QComboBox QAbstractItemView::item {{ min-height: 28px; padding-left: 8px; border-radius: 4px; }}
QComboBox QAbstractItemView::item:selected {{ background: {t["accent_subtle"]}; color: {t["ink"]}; }}

/* ---------- avisos ---------- */
QFrame#Strip {{
    background: {t["surface"]}; border: 1px solid {t["line"]}; border-left: 3px solid {t["line"]};
    border-radius: 6px;
}}
QFrame#Strip[kind="error"] {{ border-left: 3px solid {t["danger"]}; }}
QFrame#Strip[kind="warn"] {{ border-left: 3px solid {t["warning"]}; }}
QLabel#Badge {{
    color: {t["warning"]}; border: 1px solid {t["warning"]}; border-radius: 4px; padding: 0 6px;
    background: transparent;
}}
QLabel#Kbd {{
    color: {t["ink2"]}; border: 1px solid {t["line"]}; border-radius: 4px; padding: 0 6px;
    background: transparent;
}}

/* ---------- régua e progresso ---------- */
QFrame#RulerTrack {{ background: {t["line"]}; border: none; border-radius: 4px; }}
QFrame#RulerFill {{ background: {t["success"]}; border: none; border-radius: 4px; }}
QFrame#ProgressTrack {{ background: {t["line"]}; border: none; border-radius: 2px; }}
QFrame#ProgressFill {{ background: {t["accent"]}; border: none; border-radius: 2px; }}
"""
