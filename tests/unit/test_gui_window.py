"""Janela principal da interface nativa (Qt offscreen): fluxo, estados, tema e modo estreito."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication, QEvent, QSettings, Qt
from PySide6.QtWidgets import QApplication, QFileDialog

from livreconvert.api.catalog import build_catalog
from livreconvert.core.errors import InvalidInputError
from livreconvert.gui import theme, widgets, window, worker
from livreconvert.gui.window import HomeScreen, MainWindow, ToolScreen

# A QApplication precisa existir antes de qualquer fixture de outros módulos criar uma QGuiApplication
# (só pode haver uma instância por processo): por isso é criada já na importação.
_APP = QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def qapp():
    return _APP


@pytest.fixture(autouse=True)
def no_motion(monkeypatch):
    """Sem animação por padrão (estados finais imediatos); os testes de movimento a religam."""
    monkeypatch.setattr(widgets, "motion_enabled", lambda: False)


@pytest.fixture
def motion(monkeypatch):
    monkeypatch.setattr(widgets, "motion_enabled", lambda: True)


@pytest.fixture
def settings(tmp_path):
    s = QSettings(str(tmp_path / "prefs.ini"), QSettings.Format.IniFormat)
    s.clear()
    return s


@pytest.fixture
def win(qapp, settings):
    w = MainWindow(settings=settings, libreoffice=True)
    w.show()
    qapp.processEvents()
    yield w
    dispose(qapp, w)


def dispose(qapp, w):
    """Fecha e destrói a janela (o QSS global repinta todas as janelas vivas: deixaria os testes lentos)."""
    w.close()
    w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()


def wait_for(qapp, cond, timeout=20.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    qapp.processEvents()
    return bool(cond())


def write_pdf(tmp_path, pdf_factory, name="doc.pdf", pages=3) -> str:
    p = tmp_path / name
    p.write_bytes(pdf_factory(pages))
    return str(p)


# ---------------------------------------------------------------- estrutura


def test_window_opens_with_defaults(win):
    assert win.windowTitle() == "LivreConvert"
    assert win.minimumWidth() == 800 and win.minimumHeight() == 600
    assert isinstance(win.screen_widget, HomeScreen)
    assert not win.narrow
    assert win.sidebar.isVisible()


def test_catalog_becomes_sidebar_items_and_home_rows(win):
    catalog = build_catalog()
    order = ["pdf", "convert", "image", "security"]  # grupos na ordem do app.js
    ids = [t["id"] for g in order for t in catalog if t["group"] == g]
    assert win.sidebar.visible_ids() == ids
    assert list(win.screen_widget.rows) == ids
    assert len(ids) == len(catalog)
    assert win.sidebar.home_item.is_current()
    # grupos em pt-BR, na ordem do app.js
    assert win.sidebar.about_name.text().startswith("LivreConvert ")


def test_search_filters_sidebar_and_home_and_escape_clears(win, qapp):
    win.search.setText("girar")
    qapp.processEvents()
    assert win.sidebar.visible_ids() == ["pdf-rotate", "image-rotate"]
    assert list(win.screen_widget.rows) == ["pdf-rotate", "image-rotate"]
    assert win.screen_widget.empty.isHidden()
    win.search.setText("ACENTUAÇÃO inexistente")
    assert win.sidebar.visible_ids() == []
    assert not win.screen_widget.empty.isHidden()
    win.search.setText("PÁGINAS")  # acento e caixa não importam
    assert "pdf-extract" in win.sidebar.visible_ids()
    win.search.setText("paginas")
    assert "pdf-extract" in win.sidebar.visible_ids()
    win.search.setFocus()
    qapp.processEvents()
    from PySide6.QtTest import QTest

    QTest.keyClick(win.search, Qt.Key.Key_Escape)
    assert win.search.text() == ""
    assert len(win.sidebar.visible_ids()) == len(build_catalog())


def test_enter_in_search_opens_first_match(win):
    win.search.setText("juntar")
    win.search.returnPressed.emit()
    assert win.current == "pdf-merge"
    assert isinstance(win.screen_widget, ToolScreen)
    assert win.windowTitle() == "Juntar PDF - LivreConvert"
    assert win.sidebar.items["pdf-merge"].is_current()


def test_unknown_tool_goes_home_with_warning(win):
    win.open_tool("nao-existe")
    assert isinstance(win.screen_widget, HomeScreen)
    assert win.current is None


def test_ctrl_k_and_slash_focus_search(win, qapp):
    from PySide6.QtTest import QTest

    win.open_tool("pdf-merge")
    win.activateWindow()
    win.focus_search()
    assert win.search.hasFocus()
    win.screen_widget.setFocus()
    QTest.keyClick(win, Qt.Key.Key_Slash)
    assert win.search.hasFocus()


# ---------------------------------------------------------------- tela da ferramenta


def test_tool_screen_builds_option_fields(win):
    win.open_tool("pdf-watermark")
    ts = win.screen_widget
    assert set(ts.inputs) == {"text", "font_size", "opacity", "angle", "color", "pages"}
    assert isinstance(ts.inputs["color"], widgets.ColorField)
    assert ts.inputs["color"].value() == "#888888"
    assert ts.inputs["font_size"].text() == "48"
    assert ts.inputs["opacity"].text() == "0,3"
    assert ts.inputs["text"].placeholderText() == "CONFIDENCIAL"
    assert ts.status.text() == "Selecione um arquivo para começar."
    assert not ts.submit.isEnabled()
    assert ts.submit.text() == "Marca d'água"

    win.open_tool("pdf-protect")
    ts = win.screen_widget
    assert ts.inputs["password"].echoMode() == widgets.LineField.EchoMode.Password
    assert ts.inputs["allow_print"].isChecked()
    assert not ts.inputs["allow_copy"].isChecked()

    win.open_tool("pdf-compress")
    combo = win.screen_widget.inputs["level"]
    assert [combo.itemData(i) for i in range(combo.count())] == ["low", "medium", "high"]
    assert combo.currentData() == "medium"


def test_collect_params_matches_form_values(win):
    win.open_tool("image-resize")
    ts = win.screen_widget
    ts.inputs["width"].setText("320")
    ts.inputs["keep_aspect"].setChecked(False)
    assert ts.collect_params() == {"width": "320", "keep_aspect": "false"}
    win.open_tool("pdf-watermark")
    ts = win.screen_widget
    ts.inputs["text"].setText("RASCUNHO")
    params = ts.collect_params()
    assert params["text"] == "RASCUNHO" and params["opacity"] == "0.3"
    assert params["color"] == "#888888" and "pages" not in params


def test_run_pdf_rotate_reaches_success(win, qapp, tmp_path, pdf_factory):
    path = write_pdf(tmp_path, pdf_factory, "entrada.pdf")
    win.open_tool("pdf-rotate")
    ts = win.screen_widget
    ts.add_files([path])
    assert [f.name for f in ts.files] == ["entrada.pdf"]
    assert ts.submit.isEnabled()
    assert ts.status.text().startswith("1 arquivo, ")
    ts.start()
    assert ts.busy and ts.submit.is_loading()
    assert ts.submit.text() == "Processando…"
    assert ts.cancel_btn.isVisibleTo(ts.bar) and not ts.clear_btn.isVisibleTo(ts.bar)
    assert wait_for(qapp, lambda: ts.result_view is not None)
    assert not ts.busy
    assert ts.result.filename.endswith(".pdf") and ts.result.data.startswith(b"%PDF")
    assert ts.bar.isHidden() and ts.files_section.isHidden()
    assert ts.result_view.findChild(widgets.TLabel, "result-title").text() == "Pronto"
    assert ts.result_view.findChild(widgets.TLabel, "result-name").text() == ts.result.filename
    assert ts.result_view.findChild(widgets.Button, "save") is not None
    # "Começar de novo" volta à tela de arquivos vazia
    ts.result_view.findChild(widgets.Button, "restart").click()
    assert ts.result_view is None and ts.files == []
    assert not ts.files_section.isHidden() and not ts.bar.isHidden()


def test_compress_result_shows_ruler_with_before_and_after(win, qapp, tmp_path, image_factory):
    import io

    from PIL import Image
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    big = Image.effect_noise((1400, 1000), 70).convert("RGB")
    c.drawImage(ImageReader(big), 40, 300, 300, 200)
    c.showPage()
    c.save()
    src = tmp_path / "pesado.pdf"
    src.write_bytes(buf.getvalue())
    win.open_tool("pdf-compress")
    ts = win.screen_widget
    ts.add_files([str(src)])
    ts.start()
    assert wait_for(qapp, lambda: ts.result_view is not None)
    ruler = ts.result_view.findChild(widgets.Ruler, "ruler")
    notes = ts.result_view.findChildren(widgets.TLabel)
    assert ruler is not None or any("já estava otimizado" in n.text() for n in notes)
    if ruler is not None:
        assert 0 < ruler.fraction < 1
        wait_for(qapp, lambda: abs(ruler.shown_fraction() - ruler.fraction) < 1e-6)
        texts = [n.text() for n in notes]
        assert "Antes" in texts and "Depois" in texts and "Redução" in texts
        assert any(t.startswith("\u2212") and t.endswith("%") for t in texts)


def test_error_state_for_invalid_pdf(win, qapp, tmp_path):
    bad = tmp_path / "quebrado.pdf"
    bad.write_bytes(b"isto nao e um pdf")
    win.open_tool("pdf-rotate")
    ts = win.screen_widget
    ts.add_files([str(bad)])
    ts.start()
    assert wait_for(qapp, lambda: not ts.busy and not ts.error_wrap.isHidden())
    assert ts.result_view is None
    strip = ts.error_box.findChild(widgets.Strip)
    assert strip is not None and strip.title == "Não foi possível concluir"
    assert strip.message and strip.fix == "Confira os arquivos e as opções e tente de novo."
    assert ts.submit.isEnabled() and not ts.submit.is_loading()  # dá para tentar de novo


def test_info_result_renders_key_value_table(win, qapp, tmp_path, pdf_factory):
    path = write_pdf(tmp_path, pdf_factory, "info.pdf", pages=2)
    win.open_tool("pdf-info")
    ts = win.screen_widget
    ts.add_files([path])
    ts.start()
    assert wait_for(qapp, lambda: ts.result_view is not None)
    table = ts.result_view.findChild(widgets.KvTable)
    assert table is not None
    assert "Páginas" in table.keys and "Protegido por senha" in table.keys
    assert ts.result_view.findChild(widgets.Button, "save") is None
    assert ts.result_view.findChild(widgets.Button, "restart") is not None


def test_save_writes_file_and_offers_open_folder(win, qapp, tmp_path, pdf_factory, monkeypatch):
    path = write_pdf(tmp_path, pdf_factory, "salvar.pdf")
    win.open_tool("pdf-rotate")
    ts = win.screen_widget
    ts.add_files([path])
    ts.start()
    assert wait_for(qapp, lambda: ts.result_view is not None)
    out = tmp_path / "saida" / "girado.pdf"
    out.parent.mkdir()
    seen = {}

    def fake_dialog(parent, caption, directory, *a, **k):
        seen["suggested"] = Path(directory).name
        return str(out), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(fake_dialog))
    ts.save_btn.click()
    assert wait_for(qapp, lambda: ts.save_msg.text().startswith("Salvo em"))
    assert out.read_bytes() == ts.result.data
    assert seen["suggested"] == ts.result.filename
    assert ts.save_msg.text() == f"Salvo em {out}"
    assert not ts.folder_btn.isHidden()
    opened = []
    monkeypatch.setattr(
        "livreconvert.gui.window.QDesktopServices.openUrl", lambda url: opened.append(url) or True
    )
    ts.folder_btn.click()
    assert opened and Path(opened[0].toLocalFile()) == out.parent


def test_save_cancelled_and_failed(win, qapp, tmp_path, pdf_factory, monkeypatch):
    path = write_pdf(tmp_path, pdf_factory)
    win.open_tool("pdf-rotate")
    ts = win.screen_widget
    ts.add_files([path])
    ts.start()
    assert wait_for(qapp, lambda: ts.result_view is not None)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    ts.save_btn.click()
    assert ts.save_msg.text() == "Salvamento cancelado."
    bad = str(tmp_path / "nao_existe_dir" / "x.pdf")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (bad, "")))
    ts.save_btn.click()
    assert wait_for(qapp, lambda: ts.save_msg.text().startswith("Erro ao salvar:"))
    assert ts.folder_btn.isHidden()


def test_rejected_files_show_strip_and_are_not_added(win, tmp_path):
    txt = tmp_path / "nota.txt"
    txt.write_text("oi")
    win.open_tool("pdf-merge")
    ts = win.screen_widget
    ts.add_files([str(txt)])
    assert ts.files == []
    strip = ts.file_note_box.findChild(widgets.Strip)
    assert strip.title == "1 arquivo ignorado"
    assert strip.message == "Formato não aceito. Use: PDF."


def test_multiple_files_reorder_remove_and_min_files(win, tmp_path, pdf_factory):
    a = write_pdf(tmp_path, pdf_factory, "a.pdf")
    b = write_pdf(tmp_path, pdf_factory, "b.pdf")
    c = write_pdf(tmp_path, pdf_factory, "c.pdf")
    win.open_tool("pdf-merge")
    ts = win.screen_widget
    ts.add_files([a])
    assert not ts.submit.isEnabled()
    assert ts.status.text() == "Selecione pelo menos 2 arquivos."
    ts.add_files([b, c])
    assert ts.submit.isEnabled() and ts.status.text().startswith("3 arquivos, ")
    ts.move(0, 1)
    assert [f.name for f in ts.files] == ["b.pdf", "a.pdf", "c.pdf"]
    ts.move(2, 5)  # fora dos limites: ignora
    assert [f.name for f in ts.files] == ["b.pdf", "a.pdf", "c.pdf"]
    ts.remove(0)
    assert [f.name for f in ts.files] == ["a.pdf", "c.pdf"]
    assert [r.index for r in ts.file_list.rows] == [0, 1]
    assert ts.file_list.rows[0].up.isEnabled() is False
    ts.clear_all()
    assert ts.files == [] and not ts.clear_btn.isEnabled()


def test_single_file_tool_replaces_selection(win, tmp_path, pdf_factory):
    a = write_pdf(tmp_path, pdf_factory, "a.pdf")
    b = write_pdf(tmp_path, pdf_factory, "b.pdf")
    win.open_tool("pdf-rotate")
    ts = win.screen_widget
    ts.add_files([a])
    ts.add_files([b])
    assert [f.name for f in ts.files] == ["b.pdf"]


def test_required_field_blocks_run(win, tmp_path, pdf_factory):
    path = write_pdf(tmp_path, pdf_factory)
    win.open_tool("pdf-extract")
    ts = win.screen_widget
    ts.add_files([path])
    assert ts.validate() is False
    ts.start()
    assert not ts.busy and ts._job is None
    ts.inputs["pages"].setText("1-2")
    assert ts.validate() is True


def test_number_validation_messages(win):
    win.open_tool("pdf-watermark")
    f = win.screen_widget.inputs["font_size"]
    f.setText("5")
    assert f.problem() == "O valor deve ser maior ou igual a 6."
    f.setText("301")
    assert f.problem() == "O valor deve ser menor ou igual a 300."
    f.setText("12,5")
    assert "Insira um valor válido" in f.problem()
    f.setText("48")
    assert f.problem() is None
    f.setText("")
    assert f.problem() is None  # vazio = padrão
    op = win.screen_widget.inputs["opacity"]
    op.setText("0,35")
    assert op.problem() is None and op.value_text() == "0.35"
    op.setText("-")
    assert op.problem() == "Insira um número."


def test_libreoffice_tools_disabled_when_missing(qapp, settings, tmp_path, pdf_factory):
    w = MainWindow(settings=settings, libreoffice=False)
    w.show()
    qapp.processEvents()
    try:
        assert w.sidebar.items["pdf-to-docx"].is_off()
        assert not w.sidebar.items["pdf-merge"].is_off()
        assert w.screen_widget.rows["office-to-pdf"]._off
        assert w.screen_widget.rows["office-to-pdf"].badge_lbl.text() == "Requer LibreOffice"
        # Enter na busca ignora ferramentas indisponíveis
        w.search.setText("word")
        w.search.returnPressed.emit()
        assert w.current is None
        w.open_tool("pdf-to-docx")
        ts = w.screen_widget
        strips = ts.findChildren(widgets.Strip)
        assert strips and strips[0].title == "Requer LibreOffice" and strips[0].kind == "warn"
        ts.add_files([write_pdf(tmp_path, pdf_factory)])
        assert not ts.submit.isEnabled()
    finally:
        dispose(qapp, w)


# ---------------------------------------------------------------- tema e modo estreito


def test_theme_cycles_system_light_dark_and_persists(win, settings, qapp):
    assert win.pref == "system"
    assert win.topbar.theme_btn.icon_name() == "monitor"
    assert win.theme_label() == "Tema do sistema. Mudar para tema claro"
    win.cycle_theme()
    assert win.pref == "light" and win.mode == "light"
    assert settings.value("theme") == "light"
    assert win.topbar.theme_btn.icon_name() == "sun"
    assert "#f3f3f3" in qapp.styleSheet()
    win.cycle_theme()
    assert win.pref == "dark" and win.mode == "dark"
    assert settings.value("theme") == "dark"
    assert "#202020" in qapp.styleSheet()
    assert widgets.current_tokens()["base"] == "#202020"
    assert widgets.current_tokens()["canvas"] == "#202020"
    assert win.topbar.theme_btn.toolTip() == "Tema escuro. Mudar para tema do sistema"
    win.cycle_theme()
    assert win.pref == "system" and settings.value("theme") is None


def test_saved_theme_is_restored(qapp, settings):
    settings.setValue("theme", "dark")
    w = MainWindow(settings=settings, libreoffice=True)
    try:
        assert w.pref == "dark" and w.mode == "dark"
    finally:
        w.set_theme_pref("light")
        dispose(qapp, w)


def test_theme_change_repaints_existing_widgets(win):
    win.open_tool("pdf-compress")
    ts = win.screen_widget
    win.set_theme_pref("dark")
    assert ts.submit.t["base"] == "#202020"
    assert ts.status.t["accent"] == "#4fa8c2"
    win.set_theme_pref("light")
    assert ts.submit.t["accent"] == "#155e75"


def test_narrow_mode_uses_drawer(win, qapp):
    win.resize(820, 700)
    qapp.processEvents()
    assert win.narrow
    assert win.topbar.tools_btn.isVisibleTo(win.topbar)
    assert not win.topbar.search._kbd.isVisibleTo(win.topbar.search)
    assert win.sidebar.isHidden() and not win.drawer_open
    win.topbar.tools_btn.click()
    assert win.drawer_open and not win.sidebar.isHidden() and not win.backdrop.isHidden()
    assert win.sidebar.width() == 300
    # Esc fecha
    from PySide6.QtTest import QTest

    QTest.keyClick(win, Qt.Key.Key_Escape)
    assert not win.drawer_open and win.sidebar.isHidden()
    # abrir ferramenta pela gaveta fecha a gaveta
    win.set_drawer(True)
    win.sidebar.items["pdf-merge"].click()
    assert win.current == "pdf-merge" and not win.drawer_open
    # clique no fundo fecha
    win.set_drawer(True)
    win.backdrop.mousePressEvent(None)
    assert not win.drawer_open
    win.set_drawer(True)
    win.resize(1200, 820)
    qapp.processEvents()
    assert not win.narrow and not win.drawer_open
    assert win.sidebar.isVisible() and win.sidebar.width() == 248
    assert not win.topbar.tools_btn.isVisibleTo(win.topbar)


def test_options_are_rows_of_one_card_in_both_widths(win, qapp):
    win.open_tool("pdf-watermark")
    ts = win.screen_widget
    assert isinstance(ts.form, widgets.RowCard)
    assert len(ts.form.rows) == len(ts.options)
    ys = [r.y() for r in ts.form.rows]
    assert ys == sorted(ys) and len(set(ys)) == len(ys)  # uma coluna só
    win.resize(820, 700)
    qapp.processEvents()
    assert [r.x() for r in ts.form.rows] == [r.x() for r in ts.form.rows[:1]] * len(ts.form.rows)


def test_layout_matches_design_metrics(win):
    assert win.topbar.height() == 48
    assert win.sidebar.width() == 248
    win.open_tool("pdf-compress")
    ts = win.screen_widget
    assert ts.maximumWidth() == 880
    assert ts.submit.height() == 32 and ts.clear_btn.height() == 32  # botões Fluent: todos 32 px
    assert ts.pick.height() == 32
    assert win.search.height() == 32 and win.search.maximumWidth() >= 420


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_drop_zone_accepts_files_and_signals(win, tmp_path, pdf_factory):
    from PySide6.QtCore import QMimeData, QPointF, QUrl
    from PySide6.QtGui import QDragEnterEvent, QDropEvent

    path = write_pdf(tmp_path, pdf_factory)
    win.open_tool("pdf-rotate")
    ts = win.screen_widget
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(path)])
    pos = QPointF(10, 10)
    enter = QDragEnterEvent(
        pos.toPoint(),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    ts.drop.dragEnterEvent(enter)
    assert ts.drop.is_over()
    drop = QDropEvent(
        pos,
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    ts.drop.dropEvent(drop)
    assert not ts.drop.is_over()
    assert [f.name for f in ts.files] == ["doc.pdf"]


# ---------------------------------------------------------------- worker


def test_friendly_error_hides_foreign_exceptions():
    assert worker.friendly_error(InvalidInputError("PDF inválido.")) == "PDF inválido."
    assert (
        worker.friendly_error(ValueError("segredo interno"))
        == "Erro interno ao processar o arquivo."
    )
    assert worker.friendly_error(InvalidInputError("")) == worker.INTERNAL_ERROR


def test_run_job_reads_files_and_reports_missing(tmp_path, pdf_factory):
    path = write_pdf(tmp_path, pdf_factory)
    result = worker.run_job("pdf-rotate", [path], {"angle": "90"})
    assert result.data.startswith(b"%PDF")
    with pytest.raises(InvalidInputError):
        worker.run_job("pdf-rotate", [str(tmp_path / "sumiu.pdf")], {})
    with pytest.raises(InvalidInputError):
        worker.run_job("ferramenta-que-nao-existe", [path], {})


def test_tool_job_emits_failed_not_exceptions(qapp, tmp_path):
    job = worker.ToolJob("pdf-rotate", [str(tmp_path / "sumiu.pdf")], {})
    got = []
    job.signals.failed.connect(got.append)
    job.signals.finished.connect(lambda r: got.append(("ok", r)))
    worker.start_job(job)
    assert wait_for(qapp, lambda: bool(got))
    assert isinstance(got[0], str) and "Não foi possível ler" in got[0]


def test_ui_stays_responsive_while_job_runs(win, qapp, tmp_path, pdf_factory, monkeypatch):
    import threading

    gate = threading.Event()
    real = worker.run_job

    def slow(tool_id, paths, params):
        gate.wait(10)
        return real(tool_id, paths, params)

    monkeypatch.setattr(worker, "run_job", slow)
    path = write_pdf(tmp_path, pdf_factory)
    win.open_tool("pdf-rotate")
    ts = win.screen_widget
    ts.add_files([path])
    ts.start()
    t0 = time.monotonic()
    for _ in range(20):
        qapp.processEvents()  # a janela continua processando eventos
    assert time.monotonic() - t0 < 2 and ts.busy
    ts.cancel()
    assert not ts.busy and ts.status.text() == "Operação cancelada."
    gate.set()
    qapp.processEvents()
    time.sleep(0.2)
    qapp.processEvents()
    assert ts.result_view is None  # resultado cancelado é descartado


def test_create_app_configures_name_style_font_and_icon(qapp):
    from livreconvert.gui.app import create_app

    old_font = qapp.font()
    try:
        app = create_app([])
        assert app is qapp
        assert app.applicationName() == "LivreConvert"
        assert app.font().pixelSize() == 14
        assert not app.windowIcon().isNull()
    finally:
        qapp.setFont(old_font)


# ---------------------------------------------------------------- visual do Windows 11 (seção 7)


def _nested_cards(root):
    """Cartões que têm outro cartão dentro (proibido: sem card dentro de card)."""
    return [c for c in root.findChildren(widgets.Card) if c.findChildren(widgets.Card)]


def test_home_groups_are_single_cards_with_tool_rows(win):
    home = win.screen_widget
    assert list(home.cards) == ["pdf", "convert", "image", "security"]
    catalog = build_catalog()
    for gid, card in home.cards.items():
        ids = [t["id"] for t in catalog if t["group"] == gid]
        assert [r for r in card.rows] == [home.rows[i] for i in ids]
        assert len(card.findChildren(widgets.Divider)) == len(ids) - 1  # divisória só entre linhas
    row = home.rows["pdf-merge"]
    assert row.minimumHeight() >= 60 and row.icon_lbl.size().width() == 20
    assert row.name_lbl.font().pixelSize() == 14 and row.desc_lbl.font().pixelSize() == 12
    assert row.chevron_lbl.isVisibleTo(row)
    assert _nested_cards(home) == []


def test_tool_row_is_focusable_and_clickable_as_a_whole(win, qapp):
    from PySide6.QtTest import QTest

    row = win.screen_widget.rows["pdf-merge"]
    assert row.focusPolicy() != Qt.FocusPolicy.NoFocus
    QTest.mouseClick(row, Qt.MouseButton.LeftButton, pos=row.rect().center())
    assert win.current == "pdf-merge"


def test_disabled_tool_row_has_badge_and_no_chevron(qapp, settings):
    w = MainWindow(settings=settings, libreoffice=False)
    w.show()
    qapp.processEvents()
    try:
        row = w.screen_widget.rows["pdf-to-docx"]
        assert row.badge_lbl is not None and row.chevron_lbl.isHidden()
        assert row.focusPolicy() == Qt.FocusPolicy.NoFocus
    finally:
        dispose(qapp, w)


def test_narrow_home_rows_wrap_description_and_keep_min_height(win, qapp):
    win.resize(820, 700)
    qapp.processEvents()
    row = win.screen_widget.rows["pdf-compress"]
    assert row.desc_lbl.wordWrap() and row.minimumHeight() >= 60
    win.resize(1200, 820)
    qapp.processEvents()
    assert not row.desc_lbl.wordWrap() and row.minimumHeight() == 60


def test_content_layer_geometry_and_flat_in_narrow(win, qapp):
    layer = win.main_area
    assert isinstance(layer, window.LayerPanel) and not layer.is_flat()
    assert layer.x() == 248  # encaixada ao lado da navegação
    assert (layer.layout().contentsMargins().left(), layer.layout().contentsMargins().top()) == (1, 1)
    win.resize(820, 700)
    qapp.processEvents()
    assert layer.is_flat() and layer.layout().contentsMargins().left() == 0
    assert layer.x() == 0
    win.resize(1200, 820)
    qapp.processEvents()
    assert not layer.is_flat()


def test_layer_paints_base_corner_and_layer_fill(win, qapp):
    layer = win.main_area
    t = widgets.current_tokens()
    img = layer.grab().toImage()
    assert img.pixelColor(0, 0).name() == t["base"]  # canto superior esquerdo arredondado
    assert img.pixelColor(layer.width() - 2, layer.height() // 2).name() == t["layer"]
    assert img.pixelColor(0, layer.height() // 2).name() == t["line"]  # borda esquerda de 1 px


def test_topbar_has_no_bottom_border_and_matches_base(win):
    t = widgets.current_tokens()
    img = win.topbar.grab().toImage()
    h = win.topbar.height()
    assert img.pixelColor(img.width() // 2, h - 1).name() == t["base"]
    assert img.pixelColor(img.width() - 1, h // 2).name() == t["base"]


def test_nav_items_are_36px_and_indicator_marks_current(win, qapp):
    items = win.sidebar.items
    assert {i.height() for i in items.values()} == {36}
    assert win.sidebar.home_item.height() == 36
    ind = win.sidebar.content.indicator
    assert (ind.width(), ind.height()) == (3, 16)
    home = win.sidebar.home_item
    assert win.sidebar.content.indicator_y() == home.y() + 10
    win.open_tool("pdf-merge")
    qapp.processEvents()
    item = items["pdf-merge"]
    assert win.sidebar.content.indicator_y() == item.y() + 10
    assert ind.isVisible() and ind.x() == item.x()
    assert item.is_current() and not home.is_current()


def test_nav_indicator_slides_when_motion_is_on(win, qapp, motion):
    start = win.sidebar.content.indicator_y()
    win.open_tool("image-rotate")
    item = win.sidebar.items["image-rotate"]
    target = item.y() + 10
    assert win.sidebar.content.sliding()
    assert win.sidebar.content.indicator_y() != target  # ainda a caminho
    assert wait_for(qapp, lambda: not win.sidebar.content.sliding())
    assert win.sidebar.content.indicator_y() == target != start


def test_nav_indicator_jumps_when_effects_are_off(win, qapp):
    win.open_tool("image-rotate")
    assert not win.sidebar.content.sliding()
    assert win.sidebar.content.indicator_y() == win.sidebar.items["image-rotate"].y() + 10


def test_nav_indicator_hides_when_current_tool_is_filtered_out(win, qapp):
    win.open_tool("pdf-merge")
    win.search.setText("imagem")
    qapp.processEvents()
    assert win.sidebar.current_item() is None
    assert not win.sidebar.content.indicator.isVisible()
    win.search.setText("")
    qapp.processEvents()
    assert win.sidebar.content.indicator.isVisible()


def test_options_use_rows_with_fluent_controls_and_switches(win):
    win.open_tool("pdf-protect")
    ts = win.screen_widget
    row = ts.findChild(widgets.QWidget, "field-allow_print")
    sw = ts.inputs["allow_print"]
    assert isinstance(sw, widgets.Switch) and row in ts.form.rows
    assert (sw.width() - 4, sw.height() - 4) == (40, 20)  # 2 px de folga de cada lado para o foco
    assert sw.isChecked() and sw.knob_position() == 1.0
    assert row.minimumHeight() >= 60
    pw = ts.inputs["password"]
    assert 200 <= pw.minimumWidth() <= pw.maximumWidth() <= 280
    assert pw.mapTo(ts, pw.rect().topLeft()).x() > ts.width() // 2  # controle à direita
    win.open_tool("pdf-watermark")
    ts = win.screen_widget
    for name in ("text", "font_size", "opacity", "angle", "pages"):
        w = ts.inputs[name]
        assert 200 <= w.minimumWidth() <= w.maximumWidth() <= 280
    assert _nested_cards(ts) == []


def test_switch_toggles_and_animates(win, qapp, motion):
    win.open_tool("pdf-protect")
    sw = win.screen_widget.inputs["allow_copy"]
    assert not sw.isChecked() and sw.knob_position() == 0.0
    sw.click()
    assert sw.isChecked()
    assert wait_for(qapp, lambda: sw.knob_position() == 1.0)
    sw.click()
    assert not sw.isChecked()
    assert wait_for(qapp, lambda: sw.knob_position() == 0.0)


def test_switch_with_effects_off_jumps_and_keeps_accessible_name(win):
    win.open_tool("pdf-protect")
    sw = win.screen_widget.inputs["allow_copy"]
    sw.click()
    assert sw.knob_position() == 1.0
    assert sw.accessibleName() == "Permitir copiar conteúdo"
    sw.setEnabled(False)
    assert not sw.isEnabled()


def test_file_list_and_result_are_cards_without_nesting(win, qapp, tmp_path, pdf_factory):
    a = write_pdf(tmp_path, pdf_factory, "a.pdf")
    b = write_pdf(tmp_path, pdf_factory, "b.pdf")
    win.open_tool("pdf-merge")
    ts = win.screen_widget
    ts.add_files([a, b])
    assert ts.file_card.isVisibleTo(ts) and ts.file_card.findChild(widgets.FileList) is ts.file_list
    assert [r.last for r in ts.file_list.rows] == [False, True]
    assert _nested_cards(ts) == []
    ts.start()
    assert wait_for(qapp, lambda: ts.result_view is not None)
    assert isinstance(ts.result_view, widgets.Card)
    assert _nested_cards(ts.result_view) == [] and ts.result_view.findChildren(widgets.Card) == []


def test_info_result_is_one_card_with_the_table_inside(win, qapp, tmp_path, pdf_factory):
    path = write_pdf(tmp_path, pdf_factory, "info.pdf")
    win.open_tool("pdf-info")
    ts = win.screen_widget
    ts.add_files([path])
    ts.start()
    assert wait_for(qapp, lambda: ts.result_view is not None)
    assert isinstance(ts.result_view, widgets.Card)
    assert ts.result_view.findChild(widgets.KvTable) is not None
    assert _nested_cards(ts.result_view) == []


def test_buttons_are_32px_with_darker_primary_bottom_edge_and_strong_secondary_bottom(win):
    t = widgets.current_tokens()
    win.open_tool("pdf-compress")
    ts = win.screen_widget
    for btn in (ts.submit, ts.clear_btn, ts.pick):
        assert btn.height() == 32
    primary = widgets.Button("Salvar", "primary")
    bg, _edge, bottom, fg = primary._colors()
    assert bg.name() == t["accent"] and bottom.lightness() < bg.lightness()
    assert fg.name() == t["accent_ink"]
    img = primary.grab().toImage()
    assert img.pixelColor(img.width() // 2, img.height() - 1).name() == bottom.name()
    assert img.pixelColor(6, img.height() // 2).name() == bg.name()
    img = ts.pick.grab().toImage()
    assert img.pixelColor(img.width() // 2, img.height() - 1).name() == t["stroke_strong"]
    assert img.pixelColor(img.width() // 2, 0).name() == t["line"]
    assert img.pixelColor(6, img.height() // 2).name() == t["card"]


def test_search_box_is_a_textbox_with_strong_bottom_border(win):
    t = widgets.current_tokens()
    img = win.search.grab().toImage()
    assert img.pixelColor(img.width() // 2, img.height() - 1).name() == t["stroke_strong"]
    assert img.pixelColor(img.width() // 2, 0).name() == t["line"]


def test_text_field_gets_accent_bottom_border_on_focus(win, qapp):
    win.open_tool("pdf-watermark")
    ts = win.screen_widget
    field = ts.inputs["text"]
    field.setFocus(Qt.FocusReason.TabFocusReason)
    qapp.processEvents()
    t = widgets.current_tokens()
    img = field.grab().toImage()
    assert img.pixelColor(img.width() // 2, img.height() - 1).name() == t["accent"]
    assert img.pixelColor(img.width() // 2, img.height() - 2).name() == t["accent"]  # 2 px


def test_overlay_scrollbar_is_thin_hidden_until_scroll_and_grows_on_hover(win, qapp, motion):
    win.open_tool("pdf-watermark")
    win.resize(1200, 500)  # força rolagem
    qapp.processEvents()
    bar = win.scroll._bar
    assert bar.isVisibleTo(win.scroll) and bar.visible_amount() == 0.0
    assert bar._handle().width() == 2
    win.scroll.verticalScrollBar().setValue(40)
    assert wait_for(qapp, lambda: bar.visible_amount() == 1.0)
    bar._hot.to(1.0)
    assert wait_for(qapp, lambda: bar._handle().width() == 6)
    bar._hot.to(0.0)
    assert wait_for(qapp, lambda: bar._handle().width() == 2)


def test_overlay_scrollbar_drag_and_page_click_move_the_content(win, qapp):
    from PySide6.QtCore import QPointF

    win.open_tool("pdf-watermark")
    win.resize(1200, 500)
    qapp.processEvents()
    real = win.scroll.verticalScrollBar()
    bar = win.scroll._bar
    assert real.maximum() > 0
    handle = bar._handle()

    class Ev:
        def __init__(self, y, button=Qt.MouseButton.LeftButton):
            self._y, self._b = y, button

        def position(self):
            return QPointF(6, self._y)

        def button(self):
            return self._b

    bar.mousePressEvent(Ev(handle.bottom() + 5))  # clique no trilho, abaixo: uma página
    assert real.value() == min(real.maximum(), real.pageStep())
    real.setValue(0)
    handle = bar._handle()
    bar.mousePressEvent(Ev(handle.center().y()))
    bar.mouseMoveEvent(Ev(handle.center().y() + 10_000))
    assert real.value() == real.maximum()
    bar.mouseReleaseEvent(Ev(0))
    assert bar._drag_off is None


def test_overlay_scrollbar_hidden_when_content_fits(win, qapp):
    win.open_tool("pdf-rotate")
    win.resize(1200, 820)
    qapp.processEvents()
    assert win.scroll.verticalScrollBar().maximum() == 0
    assert win.scroll._bar.isHidden()


def test_drawer_slides_in_and_out_when_motion_is_on(win, qapp, motion):
    win.resize(820, 700)
    qapp.processEvents()
    win.set_drawer(True)
    assert not win.sidebar.isHidden()
    assert win.sidebar.x() < 0 or win.shell.drawer_progress() < 1.0  # no meio do deslize
    assert wait_for(qapp, lambda: win.shell.drawer_progress() == 1.0)
    assert win.sidebar.x() == 0 and win.sidebar.width() == 300
    win.set_drawer(False)
    assert not win.sidebar.isHidden()  # ainda deslizando para fora
    assert wait_for(qapp, lambda: win.sidebar.isHidden())
    assert win.backdrop.isHidden() and win.shell.drawer_progress() == 0.0


def test_drawer_jumps_when_effects_are_off(win, qapp):
    win.resize(820, 700)
    qapp.processEvents()
    win.set_drawer(True)
    assert win.shell.drawer_progress() == 1.0 and win.sidebar.x() == 0
    win.set_drawer(False)
    assert win.sidebar.isHidden() and win.backdrop.isHidden()


def test_drawer_has_right_border_property_only_when_narrow(win, qapp):
    assert not win.sidebar.property("drawer")
    win.resize(820, 700)
    qapp.processEvents()
    assert win.sidebar.property("drawer") is True
    win.resize(1200, 820)
    qapp.processEvents()
    assert win.sidebar.property("drawer") is False


def test_window_chrome_is_applied_on_show_and_on_theme_change(qapp, settings, monkeypatch):
    calls = []
    monkeypatch.setattr(
        window.winchrome,
        "apply_window_chrome",
        lambda hwnd, *, dark, caption, border: calls.append((hwnd, dark, caption, border)) or True,
    )
    settings.setValue("theme", "light")
    w = MainWindow(settings=settings, libreoffice=True)
    try:
        assert calls == []  # sem HWND real antes de mostrar
        w.show()
        qapp.processEvents()
        assert calls and isinstance(calls[-1][0], int)
        light = theme.tokens("light")
        assert calls[-1][1:] == (False, light["base"], light["line"])
        w.set_theme_pref("dark")
        dark = theme.tokens("dark")
        assert calls[-1][1:] == (True, dark["base"], dark["line"])
    finally:
        w.set_theme_pref("light")
        dispose(qapp, w)


def test_window_chrome_failure_never_breaks_the_window(qapp, settings, monkeypatch):
    def boom(*a, **k):
        raise OSError("sem DWM")

    monkeypatch.setattr(window.winchrome, "apply_window_chrome", boom)
    w = MainWindow(settings=settings, libreoffice=True)
    try:
        w.show()
        qapp.processEvents()
        assert w.apply_chrome() is False
    finally:
        dispose(qapp, w)


def test_motion_enabled_follows_windows_setting_and_fails_open(monkeypatch):
    from livreconvert.gui import winchrome

    monkeypatch.undo()  # volta ao motion_enabled real
    monkeypatch.setattr(winchrome, "animations_enabled", lambda: False)
    assert widgets.motion_enabled() is False
    monkeypatch.setattr(winchrome, "animations_enabled", lambda: True)
    assert widgets.motion_enabled() is True

    def boom():
        raise RuntimeError("falha")

    monkeypatch.setattr(winchrome, "animations_enabled", boom)
    assert widgets.motion_enabled() is True


def test_fade_animates_only_with_motion(qapp, monkeypatch):
    owner = widgets.QWidget()
    fade = widgets.Fade(owner, 40)
    fade.to(1.0)
    assert fade.value == 1.0 and not fade.running()  # efeitos desligados: salta
    fade.to(0.0)
    monkeypatch.setattr(widgets, "motion_enabled", lambda: True)
    fade.to(1.0)
    assert fade.running() and fade.value < 1.0
    assert wait_for(qapp, lambda: fade.value == 1.0)


def test_hover_fill_fades_in_on_buttons_and_rows(win, qapp, motion):
    row = win.screen_widget.rows["pdf-merge"]
    assert row._fade.value == 0.0
    row._fade.to(1.0)
    assert wait_for(qapp, lambda: row._fade.value == 1.0)
    row._fade.to(0.0)
    assert wait_for(qapp, lambda: row._fade.value == 0.0)


def test_disabled_button_never_shows_hover(win):
    win.open_tool("pdf-compress")
    ts = win.screen_widget
    assert not ts.submit.isEnabled()
    ts.submit._fade.value = 1.0
    assert ts.submit.hover_amount() == 0.0
