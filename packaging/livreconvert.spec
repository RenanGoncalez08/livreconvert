# -*- mode: python ; coding: utf-8 -*-
# Uso: pyinstaller packaging/livreconvert.spec  (ou python scripts/build_app.py)
# O executável é a interface nativa Qt (PySide6-Essentials); não roda servidor HTTP.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"

datas = [
    # Fontes IBM Plex Sans (TTF) usadas pela interface.
    (str(SRC / "livreconvert" / "gui" / "fonts"), "livreconvert/gui/fonts"),
    # Ícone da janela (mesmo arquivo da API web).
    (str(SRC / "livreconvert" / "api" / "static" / "icon.png"), "livreconvert/api/static"),
]
binaries = []
hiddenimports = [
    # Ícones SVG (logo e ícones Lucide são renderizados via QSvgRenderer).
    "PySide6.QtSvg",
    # Form parsing usado pela API, se ela for importada pelo pacote de serviço.
    "multipart",
    "python_multipart",
]
# Submódulos do pacote, sem o servidor HTTP e a CLI (o executável não os usa).
hiddenimports += [
    m
    for m in collect_submodules("livreconvert")
    if not m.startswith(("livreconvert.api.app", "livreconvert.cli", "livreconvert.desktop"))
]
for pkg in ("pikepdf", "pypdfium2", "pypdfium2_raw", "reportlab"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

# Módulos Qt e pacotes que o app não usa (usa QtCore, QtGui, QtWidgets e QtSvg).
qt_excludes = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel",
    "PySide6.QtWebSockets",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuick3D",
    "PySide6.QtQml",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "webview",
]

icon = ROOT / "packaging" / ("icon.ico" if sys.platform == "win32" else "icon.png")
if sys.platform == "darwin":
    icon = ROOT / "packaging" / "icon.icns"

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "pytest", *qt_excludes],
    noarchive=False,
)


def _keep(entry):
    """Tira do pacote o que o app Qt não usa: OpenGL por software e traduções de outras línguas."""
    dest = entry[0].replace("\\", "/").lower()
    if dest.endswith("opengl32sw.dll"):
        return False
    if "/translations/" in dest and not dest.rsplit("/", 1)[-1].startswith("qtbase_pt"):
        return False
    return True


a.binaries = [e for e in a.binaries if _keep(e)]
a.datas = [e for e in a.datas if _keep(e)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LivreConvert",
    console=False,
    icon=str(icon) if icon.exists() else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="LivreConvert")
if sys.platform == "darwin":
    app = BUNDLE(coll, name="LivreConvert.app", icon=str(icon) if icon.exists() else None,
                 bundle_identifier="org.livreconvert.app")
