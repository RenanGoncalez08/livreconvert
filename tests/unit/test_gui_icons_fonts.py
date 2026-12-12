"""Testes de ícones e fontes da interface nativa (Qt offscreen)."""

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtGui import QFontDatabase, QGuiApplication, QImage

from livreconvert.api.catalog import build_catalog
from livreconvert.gui import fonts, icons

ROOT = Path(__file__).resolve().parents[2]
FAVICON = ROOT / "src" / "livreconvert" / "api" / "static" / "favicon.svg"
FONTS_DIR = ROOT / "src" / "livreconvert" / "gui" / "fonts"


@pytest.fixture(scope="module")
def qapp():
    return QGuiApplication.instance() or QGuiApplication([])


def _pixels(pixmap):
    image: QImage = pixmap.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    return [image.pixelColor(x, y) for y in range(image.height()) for x in range(image.width())]


def _has_color(pixels, rgb, min_alpha=200):
    return any(
        p.alpha() >= min_alpha
        and abs(p.red() - rgb[0]) <= 8
        and abs(p.green() - rgb[1]) <= 8
        and abs(p.blue() - rgb[2]) <= 8
        for p in pixels
    )


def test_catalog_icons_exist_in_map():
    names = {tool["icon"] for tool in build_catalog()}
    missing = sorted(n for n in names if n not in icons.ICONS)
    assert missing == []


def test_brand_is_favicon_verbatim():
    assert icons.ICONS["brand"] == FAVICON.read_text(encoding="utf-8").strip()


@pytest.mark.parametrize("name", sorted({t["icon"] for t in build_catalog()}))
def test_catalog_icon_renders_in_requested_color(qapp, name):
    pixmap = icons.icon_pixmap(name, "#ff0000", 24)
    pixels = _pixels(pixmap)
    assert pixmap.width() == 24 and pixmap.height() == 24
    assert any(p.alpha() > 0 for p in pixels)
    assert _has_color(pixels, (255, 0, 0))
    # fundo transparente: canto superior esquerdo fica sem pixel
    assert pixmap.toImage().pixelColor(0, 0).alpha() == 0


def test_icon_returns_qicon_and_respects_size(qapp):
    qicon = icons.icon("check", "#00ff00", 16)
    pixmap = qicon.pixmap(16, 16)
    assert not pixmap.isNull()
    assert _has_color(_pixels(pixmap), (0, 255, 0))


def test_icon_pixmap_applies_device_pixel_ratio(qapp):
    pixmap = icons.icon_pixmap("download", "#000000", 16, dpr=2.0)
    assert pixmap.devicePixelRatio() == pytest.approx(2.0)
    assert pixmap.width() == 32 and pixmap.height() == 32


def test_currentcolor_is_replaced_not_left_behind(qapp):
    pixmap = icons.icon_pixmap("search", "#123456", 24)
    assert _has_color(_pixels(pixmap), (0x12, 0x34, 0x56))


def test_brand_is_not_recolored(qapp):
    pixmap = icons.icon_pixmap("brand", "#ff0000", 64)
    pixels = _pixels(pixmap)
    # o logo tem azul-petróleo #054757 de fundo, não vermelho
    assert _has_color(pixels, (0x05, 0x47, 0x57), min_alpha=250)
    assert not _has_color(pixels, (255, 0, 0))


def test_unknown_icon_raises_key_error(qapp):
    with pytest.raises(KeyError):
        icons.icon_pixmap("nao-existe", "#000000", 16)
    with pytest.raises(KeyError):
        icons.icon("nao-existe", "#000000", 16)


def test_font_files_are_truetype_and_present():
    for name in fonts.FONT_FILES:
        data = (FONTS_DIR / name).read_bytes()
        assert data[:4] == b"\x00\x01\x00\x00", name
    assert (FONTS_DIR / "OFL.txt").is_file()


def test_fonts_load_and_family_is_available(qapp):
    family = fonts.load_fonts()
    assert family == "IBM Plex Sans"
    assert QFontDatabase.hasFamily(family)
    styles = QFontDatabase.styles(family)
    assert {"Regular", "Medium", "SemiBold"} <= set(styles)


def test_load_fonts_is_idempotent(qapp, monkeypatch):
    first = fonts.load_fonts()
    # uma segunda chamada não deve tentar registrar de novo (diretório sumiu, mesmo assim)
    monkeypatch.setattr(fonts, "FONTS_DIR", Path("/nao/existe"))
    assert fonts.load_fonts() == first == "IBM Plex Sans"


def test_load_fonts_falls_back_without_raising(qapp, monkeypatch):
    monkeypatch.setattr(fonts, "_loaded", None)
    monkeypatch.setattr(fonts, "FONTS_DIR", Path("/nao/existe"))
    family = fonts.load_fonts()
    assert isinstance(family, str) and family
    assert family != "IBM Plex Sans"


def test_fallback_without_application_does_not_cache(monkeypatch):
    monkeypatch.setattr(fonts, "_loaded", None)
    monkeypatch.setattr(QGuiApplication, "instance", staticmethod(lambda: None))
    family = fonts.load_fonts()
    assert isinstance(family, str) and family
    assert fonts._loaded is None



def test_install_translator_when_file_exists(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QCoreApplication, QLibraryInfo

    from livreconvert.gui import app as gui_app

    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if not any(f.startswith("qtbase_pt") for f in os.listdir(folder) if os.path.isdir(folder)):
        pytest.skip("traducao pt do Qt ausente")
    qapp = QCoreApplication.instance()
    if qapp is None:
        pytest.skip("sem QCoreApplication")
    assert gui_app.install_translator(qapp) is True
    assert gui_app._TRANSLATORS


def test_install_translator_missing_dir_is_silent(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QCoreApplication

    from livreconvert.gui import app as gui_app

    qapp = QCoreApplication.instance()
    if qapp is None or gui_app._TRANSLATORS:
        pytest.skip("ja instalado ou sem app")
    assert gui_app.install_translator(qapp, str(tmp_path)) is False


def test_chevron_right_lives_in_icons_map(qapp):
    assert "chevron-right" in icons.ICONS
    assert _has_color(_pixels(icons.icon_pixmap("chevron-right", "#ff0000", 24)), (255, 0, 0))
