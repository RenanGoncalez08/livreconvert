"""Fontes empacotadas do LivreConvert: IBM Plex Sans (SIL OFL 1.1, ver gui/fonts/OFL.txt)."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QFontDatabase, QGuiApplication

FAMILY = "IBM Plex Sans"
FONT_FILES = (
    "IBMPlexSans-Regular.ttf",
    "IBMPlexSans-Medium.ttf",
    "IBMPlexSans-SemiBold.ttf",
)
FONTS_DIR = Path(__file__).parent / "fonts"

_loaded: str | None = None


def _fallback_family() -> str:
    """Fonte do sistema, usada quando a IBM Plex Sans não pode ser registrada."""
    if QGuiApplication.instance() is not None:
        family = QGuiApplication.font().family()
        if family:
            return family
    return "Segoe UI" if sys.platform == "win32" else "Sans Serif"


def load_fonts() -> str:
    """Registra as fontes empacotadas e devolve o nome da família a usar.

    Idempotente: a primeira chamada com QGuiApplication criada define o resultado.
    Nunca levanta exceção; sem a família, devolve a fonte do sistema.
    Sem QGuiApplication, devolve o fallback sem registrar nada.
    """
    global _loaded
    if _loaded is not None:
        return _loaded
    if QGuiApplication.instance() is None:
        return _fallback_family()

    registered = False
    try:
        for file_name in FONT_FILES:
            font_id = QFontDatabase.addApplicationFont(str(FONTS_DIR / file_name))
            if font_id != -1 and FAMILY in QFontDatabase.applicationFontFamilies(font_id):
                registered = True
    except Exception:  # noqa: BLE001 - a UI não pode cair por causa de fonte
        registered = False

    _loaded = FAMILY if registered else _fallback_family()
    return _loaded
