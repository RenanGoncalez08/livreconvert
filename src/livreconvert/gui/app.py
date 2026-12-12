"""Ponto de entrada do app nativo: ``livreconvert-app`` / ``python -m livreconvert.gui``."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QThreadPool, QTranslator
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from . import fonts, theme

APP_NAME = "LivreConvert"
APP_ID = "LivreConvert.LivreConvert.App"


def _icon_path() -> Path | None:
    candidates = [Path(__file__).resolve().parent.parent / "api" / "static" / "icon.png"]
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        candidates.append(Path(frozen) / "livreconvert" / "api" / "static" / "icon.png")
    for p in candidates:
        if p.is_file():
            return p
    return None


def _set_windows_app_id() -> None:
    """AppUserModelID próprio, para o ícone certo na barra de tarefas do Windows."""
    if sys.platform != "win32":
        return
    import contextlib
    import ctypes

    with contextlib.suppress(Exception):
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)  # type: ignore[attr-defined]


_TRANSLATORS: list[QTranslator] = []


def install_translator(app: QCoreApplication, directory: str | None = None) -> bool:
    """Instala o qtbase em pt-BR (diálogos padrão do Qt). Sem arquivo, não faz nada."""
    if _TRANSLATORS:
        return True
    folder = directory or QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    for name in ("qtbase_pt_BR", "qtbase_pt"):
        tr = QTranslator(app)
        if tr.load(name, folder) and app.installTranslator(tr):
            _TRANSLATORS.append(tr)
            return True
    return False


def shutdown_pool(timeout_ms: int = 3000) -> bool:
    """Espera tarefas em andamento; devolve True se alguma ainda roda (o processo deve sair já)."""
    pool = QThreadPool.globalInstance()
    return not pool.waitForDone(timeout_ms)


def configure_app(app: QApplication) -> str:
    """Nome, ícone, estilo Fusion, fonte da família empacotada e tamanho base de 14 px.

    O visual de app do Windows 11 (camadas, controles Fluent) é desenhado em ``widgets``/``window``
    e em ``theme.stylesheet``; o Fusion só serve de base para o que não é desenhado à mão.
    """
    QCoreApplication.setOrganizationName(APP_NAME)
    QCoreApplication.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    install_translator(app)
    icon = _icon_path()
    if icon is not None:
        app.setWindowIcon(QIcon(str(icon)))
    family = fonts.load_fonts()
    font = QFont(family)
    font.setFamilies([family, *theme.FONT_FALLBACKS])
    font.setPixelSize(14)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)  # texto suave, como no Win11
    app.setFont(font)
    return family


def create_app(argv: list[str] | None = None) -> QApplication:
    app = QApplication.instance()
    if app is None:
        _set_windows_app_id()
        app = QApplication(argv if argv is not None else sys.argv)
    configure_app(app)
    return app  # type: ignore[return-value]


def main(argv: list[str] | None = None) -> int:
    app = create_app(argv)
    from .window import MainWindow

    window = MainWindow()
    if window.place_window():
        window.showMaximized()
    else:
        window.show()
    code = app.exec()
    if shutdown_pool():  # tarefa longa (ex.: compressão) ainda rodando: não segurar o encerramento
        import os

        os._exit(code)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
