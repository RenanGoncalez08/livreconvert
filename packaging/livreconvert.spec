# -*- mode: python ; coding: utf-8 -*-
# Uso: pyinstaller packaging/livreconvert.spec  (ou python scripts/build_app.py)
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"

datas = [(str(SRC / "livreconvert" / "api" / "static"), "livreconvert/api/static")]
binaries = []
hiddenimports = [
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "multipart",
    "python_multipart",
]
hiddenimports += collect_submodules("livreconvert")
for pkg in ("pikepdf", "pypdfium2", "pypdfium2_raw", "reportlab"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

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
    excludes=["tkinter", "pytest"],
    noarchive=False,
)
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
