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
        # camadas (Windows 11): base = janela/topbar/navegação; layer = área de conteúdo; card = cartões
        "base": "#f3f3f3",
        "layer": "#f9f9f9",
        "card": "#ffffff",
        "line": "#e5e5e5",
        "stroke_strong": "#c8c8c8",  # borda inferior dos controles
        # preenchimentos translúcidos (#AARRGGBB) de hover, pressionado e selecionado
        "hover_fill": "#0a000000",
        "press_fill": "#06000000",
        "select_fill": "#0f000000",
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
        "base": "#202020",
        "layer": "#272727",
        "card": "#2d2d2d",
        "line": "#3a3a3a",
        "stroke_strong": "#4a4a4a",
        "hover_fill": "#0fffffff",
        "press_fill": "#0affffff",
        "select_fill": "#17ffffff",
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
# Nomes antigos (usados por widgets e testes): canvas = base e surface = card.
for _mode_tokens in TOKENS.values():
    _mode_tokens["canvas"] = _mode_tokens["base"]
    _mode_tokens["surface"] = _mode_tokens["card"]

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


def over(fill: str, bg: str) -> str:
    """Cor opaca de ``fill`` (#RRGGBB ou #AARRGGBB, translúcida) pintada sobre ``bg``."""
    c = QColor(fill)
    return mix(QColor(c.red(), c.green(), c.blue()).name(), bg, c.alphaF())


def css(color: str) -> str:
    """Cor para QSS: ``#AARRGGBB`` vira ``rgba(r, g, b, a)`` (o QSS não lê o formato do Qt)."""
    c = QColor(color)
    if c.alpha() == 255:
        return c.name()
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {c.alpha()})"


def palette(mode: str) -> QPalette:
    t = tokens(mode)
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: t["base"],
        QPalette.ColorRole.WindowText: t["ink"],
        QPalette.ColorRole.Base: t["card"],
        QPalette.ColorRole.AlternateBase: t["layer"],
        QPalette.ColorRole.Text: t["ink"],
        QPalette.ColorRole.Button: t["card"],
        QPalette.ColorRole.ButtonText: t["ink"],
        QPalette.ColorRole.ToolTipBase: t["card"],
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
    dis_ink = mix(t["ink"], t["card"], 0.55)
    dis_edge = mix(t["line"], t["card"], 0.55)
    field_hover = over(t["hover_fill"], t["card"])
    handle = mix(t["ink2"], t["card"], 0.5)
    return f"""
QMainWindow, QWidget#Root {{ background: {t["base"]}; }}
QLabel {{ background: transparent; }}
QToolTip {{
    background: {t["card"]}; color: {t["ink"]}; border: 1px solid {t["line"]};
    border-radius: 4px; padding: 4px 8px;
}}

/* ---------- camadas: base (topbar e navegação) e layer (conteúdo, pintada por LayerPanel) ---------- */
QWidget#Topbar {{ background: {t["base"]}; border: none; }}
QFrame#Sidebar {{ background: {t["base"]}; border: none; }}
QFrame#Sidebar[drawer="true"] {{ border-right: 1px solid {t["line"]}; }}
QFrame#SidebarAbout {{ background: transparent; border: none; border-top: 1px solid {t["line"]}; }}
QWidget#Content {{ background: transparent; }}
QWidget#BarArea {{ background: transparent; border: none; border-top: 1px solid {t["line"]}; }}
QFrame#Divider {{ background: {t["line"]}; border: none; max-height: 1px; min-height: 1px; }}
QFrame#DividerV {{ background: {t["line"]}; border: none; max-width: 1px; min-width: 1px; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

/* ---------- barras de rolagem de listas do Qt (a rolagem do app é OverlayScroll) ---------- */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; border: none; }}
QScrollBar::handle:vertical {{
    background: {handle}; min-height: 32px; border-radius: 3px; margin: 2px 2px 2px 4px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; background: none; border: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ---------- campos (TextBox do Win11: borda inferior forte; com foco, 2 px na cor de destaque) ---------- */
QLineEdit {{
    background: {t["card"]}; color: {t["ink"]};
    border: 1px solid {t["line"]}; border-bottom: 1px solid {t["stroke_strong"]};
    border-radius: 4px; padding: 0 8px 1px 8px; min-height: 28px; max-height: 32px;
    selection-background-color: {t["accent"]}; selection-color: {t["accent_ink"]};
}}
QLineEdit:hover {{ background: {field_hover}; }}
QLineEdit:focus {{
    background: {t["card"]}; border-bottom: 2px solid {t["accent"]}; padding-bottom: 0;
}}
QLineEdit:disabled {{
    background: {t["card"]}; color: {dis_ink}; border: 1px solid {dis_edge};
}}
QLineEdit#Search {{ padding: 0 56px 1px 32px; }}
QLineEdit#Search:focus {{ padding: 0 56px 0 32px; }}
QComboBox {{
    background: {t["card"]}; color: {t["ink"]};
    border: 1px solid {t["line"]}; border-bottom: 1px solid {t["stroke_strong"]};
    border-radius: 4px; padding: 0 28px 1px 12px; min-height: 28px; max-height: 32px;
}}
QComboBox:hover {{ background: {field_hover}; }}
QComboBox:focus {{ border-bottom: 2px solid {t["accent"]}; padding-bottom: 0; }}
QComboBox:disabled {{ color: {dis_ink}; border: 1px solid {dis_edge}; }}
QComboBox::drop-down {{ border: none; width: 0; }}
QComboBox::down-arrow {{ image: none; width: 0; height: 0; }}
QComboBox QAbstractItemView {{
    background: {t["card"]}; color: {t["ink"]}; border: 1px solid {t["line"]};
    selection-background-color: {css(t["select_fill"])}; selection-color: {t["ink"]};
    outline: none; padding: 4px;
}}
QComboBox QAbstractItemView::item {{ min-height: 28px; padding-left: 8px; border-radius: 4px; }}
QComboBox QAbstractItemView::item:selected {{ background: {over(t["select_fill"], t["card"])}; color: {t["ink"]}; }}

/* ---------- avisos ---------- */
QFrame#Strip {{
    background: {t["card"]}; border: 1px solid {t["line"]}; border-left: 3px solid {t["line"]};
    border-radius: 4px;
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
