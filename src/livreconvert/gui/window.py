"""Janela principal: barra superior, barra lateral/gaveta, início e tela de cada ferramenta.

Reproduz api/static/index.html + app.js (mesmos textos, fluxo e medidas). O catálogo vem de
``api.catalog.build_catalog``; a execução, de ``service.run_tool`` (via ``worker``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import shiboken6
from PySide6.QtCore import (
    QByteArray,
    QEasingCurve,
    QRect,
    QRectF,
    QSettings,
    QSize,
    Qt,
    QUrl,
    QVariantAnimation,
    Slot,
)
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QGuiApplication,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..api.catalog import build_catalog
from ..desktop import sanitize_filename
from . import theme, widgets, winchrome
from .widgets import (
    Button,
    Card,
    ColorField,
    ComboField,
    FileList,
    FileRow,
    IconButton,
    LineField,
    LinkLabel,
    NavContent,
    OverlayScroll,
    ProgressBar,
    RowCard,
    Ruler,
    SearchBox,
    SideItem,
    StatBlock,
    Strip,
    Switch,
    TLabel,
    ToolRow,
    collect_themed,
    fmt_size,
    norm,
    pixmap,
    plural,
    render_value,
)
from .worker import SaveJob, ToolJob, start_job

GROUPS = [("pdf", "PDF"), ("convert", "Converter"), ("image", "Imagem"), ("security", "Segurança")]
NARROW_BELOW = 900  # px: abaixo disso a barra lateral vira gaveta
THEME_ORDER = ("system", "light", "dark")
THEME_INFO = {
    "system": ("monitor", "Tema do sistema"),
    "light": ("sun", "Tema claro"),
    "dark": ("moon", "Tema escuro"),
}
GITHUB_URL = "https://github.com/RenanGoncalez08/livreconvert"
MAX_INNER = 880
CONTROL_WIDTH = 240  # campos e seletores das linhas de opção (200 a 280 px)


def _group_list(tools: list[dict]) -> list[tuple[str, str]]:
    present = {t["group"] for t in tools}
    out = [(gid, label) for gid, label in GROUPS if gid in present]
    for g in sorted(present):
        if not any(g == gid for gid, _ in GROUPS):
            out.append((g, str(g)[:1].upper() + str(g)[1:]))
    return out


def _extension(name: str) -> str:
    m = re.search(r"\.([^.]+)$", name or "")
    return m.group(1).lower() if m else ""


def _left_wrap(inner: QWidget, margins: tuple[int, int, int, int]) -> QWidget:
    """``inner`` com as margens dadas, em caixa de largura máx. 880 alinhada à esquerda."""
    outer = QWidget()
    ol = QHBoxLayout(outer)
    ol.setContentsMargins(0, 0, 0, 0)
    ol.setSpacing(0)
    box = QWidget()
    box.setMaximumWidth(MAX_INNER)
    lay = QHBoxLayout(box)
    lay.setContentsMargins(*margins)
    lay.setSpacing(0)
    lay.addWidget(inner, 1)
    ol.addWidget(box, 1)
    ol.addStretch(0)
    outer.box = box
    return outer


# ---------------------------------------------------------------- barra superior


class Brand(QAbstractButton):
    """Logo + nome (leva ao início). Sem o nome no modo estreito."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.t = widgets.current_tokens()
        self._compact = False
        self._ring = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("LivreConvert, início")
        self.setFont(widgets.qfont(14, 600))
        self.setFixedHeight(32)
        self._apply_size()

    def set_compact(self, compact: bool) -> None:
        self._compact = compact
        self._apply_size()
        self.update()

    def _apply_size(self) -> None:
        self.setFixedWidth(24 if self._compact else 216)

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self.update()

    def keyPressEvent(self, ev) -> None:
        if not widgets.click_on_enter(self, ev):
            super().keyPressEvent(ev)

    def focusInEvent(self, ev) -> None:
        super().focusInEvent(ev)
        self._ring = ev.reason() != Qt.FocusReason.MouseFocusReason
        self.update()

    def focusOutEvent(self, ev) -> None:
        super().focusOutEvent(ev)
        self._ring = False
        self.update()

    def paintEvent(self, ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pm = pixmap("brand", "#000000", 24, widgets._dpr(self))
        p.drawPixmap(0, (self.height() - 24) // 2, pm)
        if not self._compact:
            p.setFont(self.font())
            p.setPen(QColor(self.t["ink"]))
            p.drawText(
                QRectF(32, 0, self.width() - 32, self.height()),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                "LivreConvert",
            )
        if self._ring and self.hasFocus():
            p.setPen(QPen(QColor(self.t["accent"]), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(-2, -2, 2, 2), 4, 4)
        p.end()


class Topbar(QWidget):
    """Barra de 48 px: Ferramentas (estreito), marca, busca e tema, posicionados à mão."""

    HEIGHT = 48

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Topbar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(self.HEIGHT)
        self.tools_btn = Button("Ferramentas", "secondary", "menu", self)
        self.tools_btn.setAccessibleName("Ferramentas")
        self.brand = Brand(self)
        self.search = SearchBox(self)
        self.theme_btn = IconButton("monitor", "icon", "", self)
        self.narrow = False
        self.tools_btn.hide()

    def set_narrow(self, narrow: bool) -> None:
        self.narrow = narrow
        self.tools_btn.setVisible(narrow)
        self.brand.set_compact(narrow)
        self.search.set_kbd_allowed(not narrow)
        self._layout()

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._layout()

    def _layout(self) -> None:
        h = self.HEIGHT  # sem borda: a separação vem das camadas
        pad = 16
        x = pad
        if self.narrow:
            b = self.tools_btn
            b.move(x, round((h - b.height()) / 2))
            x += b.sizeHint().width() + 16
            b.resize(b.sizeHint().width(), b.height())
        br = self.brand
        br.move(x, round((h - br.height()) / 2))
        x += br.width() + 16
        tb = self.theme_btn
        tb.move(self.width() - pad - tb.width(), round((h - tb.height()) / 2))
        avail = tb.x() - 16 - x
        s = self.search
        s.setGeometry(x, round((h - 32) / 2), max(80, min(420, avail)), 32)


# ---------------------------------------------------------------- barra lateral


class SideGroup(TLabel):
    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, 12, 600, "ink2", 16, parent=parent)
        self.setContentsMargins(8, 0, 8, 0)


class Sidebar(QFrame):
    """Lista de ferramentas por grupo, item ativo e rodapé "sobre"."""

    def __init__(self, window: MainWindow) -> None:
        super().__init__()
        self.setObjectName("Sidebar")
        self.win = window
        self.items: dict[str, SideItem] = {}
        self.home_item: SideItem | None = None
        self.content: NavContent | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.scroll = OverlayScroll()
        outer.addWidget(self.scroll, 1)
        self.about = QFrame()
        self.about.setObjectName("SidebarAbout")
        al = QVBoxLayout(self.about)
        al.setContentsMargins(16, 13, 16, 12)
        al.setSpacing(2)
        self.about_name = TLabel("", 12, 400, "ink2", 16)
        self.about_link = LinkLabel(
            "GitHub", lambda: QDesktopServices.openUrl(QUrl(GITHUB_URL)), 12
        )
        self.about_link.setFixedHeight(16)
        al.addWidget(self.about_name)
        al.addWidget(self.about_link, 0, Qt.AlignmentFlag.AlignLeft)
        outer.addWidget(self.about)
        self.paint_about()

    def paint_about(self) -> None:
        t = widgets.current_tokens()
        self.about_name.setText(f"LivreConvert {__version__}, código aberto (MIT)")
        self.about_link.apply_tokens(t)

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.paint_about()

    def rebuild(self) -> None:
        win = self.win
        content = NavContent()
        content.setObjectName("SideContent")
        lay = QVBoxLayout(content)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(0)
        self.items = {}
        home = SideItem("Todas as ferramentas", "layout-grid")
        home.set_current(win.current is None)
        home.clicked.connect(win.go_home)
        self.home_item = home
        lay.addWidget(home)
        any_item = False
        for gid, glabel in _group_list(win.catalog):
            tools = [t for t in win.catalog if t["group"] == gid and win.matches(t)]
            if not tools:
                continue
            any_item = True
            head = QWidget()
            hl = QVBoxLayout(head)
            hl.setContentsMargins(0, 16, 0, 4)
            hl.setSpacing(0)
            hl.addWidget(SideGroup(glabel))
            lay.addWidget(head)
            for i, tool in enumerate(tools):
                disabled = win.tool_disabled(tool)
                item = SideItem(
                    tool["name"], tool["icon"], disabled=disabled, tooltip="Requer LibreOffice"
                )
                item.setObjectName(f"side-{tool['id']}")
                if disabled:
                    item.setAccessibleDescription("Requer LibreOffice")
                else:
                    item.set_current(win.current == tool["id"])
                    item.clicked.connect(lambda _=False, tid=tool["id"]: win.open_tool(tid))
                self.items[tool["id"]] = item
                lay.addWidget(item)
                if i != len(tools) - 1:
                    lay.addSpacing(2)
        if not any_item and win.catalog:
            empty = TLabel("Nenhuma ferramenta encontrada.", 14, 400, "ink2", 21)
            empty.setContentsMargins(8, 0, 8, 0)
            wrap = QWidget()
            wl = QVBoxLayout(wrap)
            wl.setContentsMargins(0, 16, 0, 16)
            wl.addWidget(empty)
            lay.addWidget(wrap)
        lay.addStretch(1)
        self.content = content
        old = self.scroll.takeWidget()
        self.scroll.setWidget(content)
        if old is not None:
            old.deleteLater()
        for w in collect_themed(content):
            w.apply_tokens(widgets.current_tokens())
        content.set_current_item(self.current_item(), animate=False)

    def current_item(self) -> SideItem | None:
        if self.home_item is not None and self.home_item.is_current():
            return self.home_item
        for item in self.items.values():
            if item.is_current():
                return item
        return None

    def set_current(self, tool_id: str | None) -> None:
        """Marca o item atual; o indicador desliza até ele (sem animar se os efeitos estão off)."""
        if self.home_item is not None:
            self.home_item.set_current(tool_id is None)
        for tid, item in self.items.items():
            if not item.is_off():
                item.set_current(tid == tool_id)
        content = self.content
        if content is not None and shiboken6.isValid(content):
            item = self.current_item()
            content.set_current_item(item)
            if item is not None and item.isVisible():
                self.scroll.ensureWidgetVisible(item, 0, 24)

    def set_drawer(self, drawer: bool) -> None:
        """Na gaveta (modo estreito) a navegação ganha borda à direita, por estar sobre o conteúdo."""
        if self.property("drawer") != drawer:
            self.setProperty("drawer", drawer)
            self.style().unpolish(self)
            self.style().polish(self)

    def visible_ids(self) -> list[str]:
        return list(self.items)


class LayerPanel(QWidget):
    """Camada de conteúdo (Win11): um tom acima da base, borda de 1 px e raio 8 só no canto superior esquerdo."""

    RADIUS = 8

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Main")
        self.t = widgets.current_tokens()
        self._flat = False

    def apply_margins(self) -> None:
        """A borda ocupa 1 px em cima e à esquerda, a menos que a camada ocupe a janela toda."""
        lay = self.layout()
        if lay is None:
            return
        if self._flat:
            lay.setContentsMargins(0, 0, 0, 0)
        else:
            lay.setContentsMargins(1, 1, 0, 0)

    def set_flat(self, flat: bool) -> None:
        """Modo estreito: a camada vai de borda a borda, sem canto arredondado nem borda."""
        if flat != self._flat:
            self._flat = flat
            self.apply_margins()
            self.update()

    def is_flat(self) -> bool:
        return self._flat

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self.update()

    def paintEvent(self, ev) -> None:
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(t["base"]))
        if self._flat:
            p.fillRect(self.rect(), QColor(t["layer"]))
            p.end()
            return
        r = self.RADIUS
        fill = widgets.round_path(QRectF(0, 0, w, h), tl=r)
        p.fillPath(fill, QColor(t["layer"]))
        edge = QPainterPath()
        edge.moveTo(0.5, h)
        edge.lineTo(0.5, r + 0.5)
        edge.arcTo(QRectF(0.5, 0.5, 2 * r - 1, 2 * r - 1), 180, -90)
        edge.lineTo(w, 0.5)
        p.setPen(QPen(QColor(t["line"]), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(edge)
        p.end()


class Shell(QWidget):
    """Área abaixo da barra superior: navegação fixa (largo) ou gaveta deslizante sobre o conteúdo (estreito)."""

    NAV_WIDTH = 248
    DRAWER_MAX = 300

    def __init__(self, sidebar: QWidget, main: QWidget, backdrop: QWidget) -> None:
        super().__init__()
        self.sidebar = sidebar
        self.main = main
        self.backdrop = backdrop
        for w in (sidebar, main, backdrop):
            w.setParent(self)
        self.narrow = False
        self.drawer_open = False
        self._progress = 0.0  # 0 = gaveta fechada, 1 = aberta
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(widgets.SLIDE_MS)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_progress)
        self._anim.finished.connect(self._place)
        self._place()

    def drawer_progress(self) -> float:
        return self._progress

    def _on_progress(self, v) -> None:
        self._progress = float(v)
        self._place()

    def set_state(self, narrow: bool, drawer_open: bool) -> None:
        self.narrow = narrow
        self.drawer_open = drawer_open and narrow
        target = 1.0 if self.drawer_open else 0.0
        if not narrow or not self.isVisible() or not widgets.motion_enabled():
            self._anim.stop()
            self._progress = target
        elif target != self._progress and not (
            self._anim.state() == QVariantAnimation.State.Running
            and float(self._anim.endValue()) == target
        ):
            self._anim.stop()
            self._anim.setStartValue(self._progress)
            self._anim.setEndValue(target)
            self._anim.start()
        self._place()

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._place()

    def _place(self) -> None:
        w, h = self.width(), self.height()
        if not self.narrow:
            self.sidebar.setGeometry(0, 0, self.NAV_WIDTH, h)
            self.sidebar.show()
            self.main.setGeometry(self.NAV_WIDTH, 0, max(0, w - self.NAV_WIDTH), h)
            self.backdrop.hide()
            return
        self.main.setGeometry(0, 0, w, h)
        width = min(self.DRAWER_MAX, int(w * 0.86))
        shown = self.drawer_open or self._progress > 0
        self.sidebar.setGeometry(round(-width * (1 - self._progress)), 0, width, h)
        self.backdrop.setGeometry(0, 0, w, h)
        if hasattr(self.backdrop, "set_progress"):
            self.backdrop.set_progress(self._progress)
        self.sidebar.setVisible(shown)
        self.backdrop.setVisible(shown)
        if shown:
            self.backdrop.raise_()
            self.sidebar.raise_()


class Backdrop(QWidget):
    """Escurece o conteúdo atrás da gaveta (preto a 40%, que acompanha o deslize)."""

    clicked = None

    def __init__(self, on_click) -> None:
        super().__init__()
        self.setObjectName("Backdrop")
        self._on_click = on_click
        self._progress = 0.0

    def set_progress(self, p: float) -> None:
        self._progress = max(0.0, min(1.0, p))
        self.update()

    def paintEvent(self, ev) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, round(102 * self._progress)))
        painter.end()

    def mousePressEvent(self, ev) -> None:
        self._on_click()


# ---------------------------------------------------------------- início


def page_head(title: str, description: str) -> QWidget:
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 24)
    lay.setSpacing(4)
    h1 = TLabel(title, 20, 600, "ink", 28, wrap=True)
    h1.setFixedHeight(28) if len(title) < 40 else None
    lay.addWidget(h1)
    if description is not None:
        p = TLabel(description, 14, 400, "ink2", 21, wrap=True)
        lay.addWidget(p)
    box.h1 = h1
    return box


class HomeScreen(QWidget):
    """Início: cada grupo é um cartão com uma linha por ferramenta (ícone, nome, descrição, chevron)."""

    def __init__(self, window: MainWindow, warning: str | None = None) -> None:
        super().__init__()
        self.setObjectName("Content")
        self.win = window
        self.bar = None
        self.rows: dict[str, ToolRow] = {}
        self.cards: dict[str, RowCard] = {}
        self._narrow = window.narrow
        self.lay = QVBoxLayout(self)
        self.lay.setSpacing(0)
        self.lay.addWidget(
            page_head("Ferramentas", "Tudo roda neste computador. Nenhum arquivo sai dele.")
        )
        if warning:
            strip = Strip(warning, None, "Escolha uma ferramenta na lista.")
            wrap = QWidget()
            wl = QVBoxLayout(wrap)
            wl.setContentsMargins(0, 0, 0, 16)
            wl.addWidget(strip)
            self.lay.addWidget(wrap)
        self.list_box = QWidget()
        self.list_lay = QVBoxLayout(self.list_box)
        self.list_lay.setContentsMargins(0, 0, 0, 0)
        self.list_lay.setSpacing(0)
        self.lay.addWidget(self.list_box)
        self.empty = TLabel("Nenhuma ferramenta encontrada.", 14, 400, "ink2", 21)
        self.lay.addWidget(self.empty)
        self.lay.addStretch(1)
        self.set_narrow(self._narrow)
        self.paint()

    def set_narrow(self, narrow: bool) -> None:
        self._narrow = narrow
        self.lay.setContentsMargins(*((16, 20, 16, 24) if narrow else (32, 24, 32, 32)))
        for row in self.rows.values():
            row.set_narrow(narrow)

    def paint(self) -> None:
        win = self.win
        while self.list_lay.count():
            item = self.list_lay.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()
        self.rows = {}
        self.cards = {}
        total = 0
        for gid, glabel in _group_list(win.catalog):
            tools = [t for t in win.catalog if t["group"] == gid and win.matches(t)]
            if not tools:
                continue
            total += len(tools)
            group = QWidget()
            gl = QVBoxLayout(group)
            gl.setContentsMargins(0, 0, 0, 24)
            gl.setSpacing(8)
            gl.addWidget(TLabel(glabel, 16, 600, "ink", 24))
            card = RowCard()
            card.setObjectName(f"group-{gid}")
            for tool in tools:
                disabled = win.tool_disabled(tool)
                row = ToolRow(tool["name"], tool.get("description", ""), tool["icon"], disabled)
                row.setObjectName(f"row-{tool['id']}")
                row.set_narrow(self._narrow)
                if not disabled:
                    row.clicked.connect(lambda _=False, tid=tool["id"]: win.open_tool(tid))
                self.rows[tool["id"]] = row
                card.add_row(row)
            self.cards[gid] = card
            gl.addWidget(card)
            self.list_lay.addWidget(group)
        self.empty.setVisible(total == 0 and bool(win.catalog))
        for w in collect_themed(self.list_box):
            w.apply_tokens(widgets.current_tokens())


# ---------------------------------------------------------------- ferramenta


@dataclass
class PickedFile:
    path: str
    name: str
    size: int


class ToolScreen(QWidget):
    """Tela de uma ferramenta: Arquivos -> Opções -> barra de ações, e o resultado."""

    def __init__(self, window: MainWindow, tool: dict) -> None:
        super().__init__()
        self.setObjectName("Content")
        self.win = window
        self.tool = tool
        self.multiple = bool(tool.get("multiple"))
        self.min_files = max(1, int(tool.get("min_files") or 1))
        self.accept = [str(a).lower() for a in tool.get("accept") or []]
        self.disabled_tool = window.tool_disabled(tool)
        self.files: list[PickedFile] = []
        self.busy = False
        self._job: ToolJob | None = None
        self._save_job: SaveJob | None = None
        self._cancelled = False
        self.result = None
        self.result_view: QWidget | None = None
        self.inputs: dict[str, QWidget] = {}
        self.options = list(tool.get("options") or [])
        self._narrow = window.narrow
        self._saved_path: str | None = None

        formats = (
            ", ".join(a.lstrip(".").upper() for a in self.accept)
            if self.accept
            else "qualquer formato"
        )
        self.formats = formats

        self.lay = QVBoxLayout(self)
        self.lay.setSpacing(0)
        self.lay.addWidget(page_head(tool["name"], tool.get("description") or ""))
        if self.disabled_tool:
            strip = Strip(
                "Requer LibreOffice",
                "Instale o LibreOffice neste computador para usar esta ferramenta.",
                None,
                kind="warn",
            )
            wrap = QWidget()
            wl = QVBoxLayout(wrap)
            wl.setContentsMargins(0, 0, 0, 16)
            wl.addWidget(strip)
            self.lay.addWidget(wrap)
        self.result_slot = QVBoxLayout()
        self.result_slot.setContentsMargins(0, 0, 0, 0)
        self.lay.addLayout(self.result_slot)
        self._build_files_section()
        self._build_options_section()
        self.lay.addStretch(1)
        self._build_bar()
        self.set_narrow(self._narrow)
        self.refresh()

    # ---- construção

    def _section(self, title: str) -> tuple[QWidget, QVBoxLayout]:
        """Seção: título de 16 px e, abaixo, o conteúdo (zona de soltar ou cartão)."""
        sec = QWidget()
        bl = QVBoxLayout(sec)
        bl.setContentsMargins(0, 0, 0, 24)
        bl.setSpacing(0)
        bl.addWidget(TLabel(title, 16, 600, "ink", 24))
        bl.addSpacing(8)
        return sec, bl

    def _build_files_section(self) -> None:
        self.files_section, bl = self._section("Arquivos")
        self.drop = widgets.DropZone()
        dl = QVBoxLayout(self.drop)
        dl.setContentsMargins(16, 16, 16, 16)
        dl.setSpacing(8)
        dl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        line = QWidget()
        line.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        ll = QHBoxLayout(line)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(12)
        self.drop_icon = QLabel()
        self.drop_icon.setFixedSize(18, 18)
        ll.addWidget(self.drop_icon)
        ll.addWidget(
            TLabel(
                "Solte arquivos aqui ou" if self.multiple else "Solte o arquivo aqui ou",
                14,
                400,
                "ink",
                21,
            )
        )
        self.pick = Button(
            "Escolher arquivos" if self.multiple else "Escolher arquivo", "secondary"
        )
        self.pick.setObjectName("pick")
        self.pick.clicked.connect(self.choose_files)
        ll.addWidget(self.pick)
        dl.addWidget(line, 0, Qt.AlignmentFlag.AlignHCenter)
        note = f"Formatos aceitos: {self.formats}.{' Aceita vários arquivos.' if self.multiple else ''}"
        self.formats_lbl = TLabel(note, 13, 400, "ink2", 20)
        self.formats_lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        dl.addWidget(self.formats_lbl, 0, Qt.AlignmentFlag.AlignHCenter)
        self.drop.files_dropped.connect(self.add_files)
        bl.addWidget(self.drop)
        self.file_note_box = QWidget()
        self.file_note = QVBoxLayout(self.file_note_box)
        self.file_note.setContentsMargins(0, 12, 0, 0)
        self.file_note.setSpacing(0)
        self.file_note_box.hide()
        bl.addWidget(self.file_note_box)
        self.list_wrap = QWidget()
        lw = QVBoxLayout(self.list_wrap)
        lw.setContentsMargins(0, 12, 0, 0)
        lw.setSpacing(0)
        self.file_card = Card()
        fc = QVBoxLayout(self.file_card)
        fc.setContentsMargins(1, 1, 1, 1)
        fc.setSpacing(0)
        self.file_list = FileList()
        self.file_list.reordered.connect(self.move)
        fc.addWidget(self.file_list)
        lw.addWidget(self.file_card)
        bl.addWidget(self.list_wrap)
        self.empty_lbl = TLabel("Nenhum arquivo selecionado.", 13, 400, "ink2", 20)
        empty_wrap = QWidget()
        el = QVBoxLayout(empty_wrap)
        el.setContentsMargins(0, 12, 0, 0)
        el.addWidget(self.empty_lbl)
        self.empty_wrap = empty_wrap
        bl.addWidget(empty_wrap)
        self.lay.addWidget(self.files_section)
        self._paint_drop_icon()

    def _paint_drop_icon(self) -> None:
        self.drop_icon.setPixmap(
            pixmap("upload", widgets.current_tokens()["ink2"], 18, widgets._dpr(self))
        )

    def _build_options_section(self) -> None:
        self.opts_section = None
        if not self.options:
            return
        self.opts_section, bl = self._section("Opções")
        self.form = RowCard()  # um cartão "Opções"; cada opção é uma linha (sem cartão dentro de cartão)
        self.field_boxes: list[tuple[dict, QWidget]] = []
        for o in self.options:
            box = self._build_field(o)
            self.field_boxes.append((o, box))
            self.form.add_row(box)
        bl.addWidget(self.form)
        self.lay.addWidget(self.opts_section)

    def _build_field(self, o: dict) -> QWidget:
        """Linha da opção: rótulo e ajuda à esquerda, controle (200 a 280 px) à direita."""
        name = o["name"]
        typ = o.get("type", "text")
        label = o.get("label") or name
        box = QWidget()
        box.setObjectName(f"field-{name}")
        box.setMinimumHeight(60)
        box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        hl = QHBoxLayout(box)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(16)
        default = o.get("default")
        hint_text = o.get("help") or o.get("description")
        if typ == "select":
            w: QWidget = ComboField()
            for c in o.get("choices") or []:
                w.addItem(str(c.get("label", c["value"])), str(c["value"]))
            if default is not None:
                idx = w.findData(str(default))
                if idx >= 0:
                    w.setCurrentIndex(idx)
        elif typ == "checkbox":
            w = Switch(label)
            w.setChecked(default is True or default == "true")
        elif typ == "number":
            w = LineField("number")
            w.minimum = float(o["min"]) if o.get("min") is not None else None
            w.maximum = float(o["max"]) if o.get("max") is not None else None
            w.step = float(o["step"]) if o.get("step") not in (None, "any") else None
            if default not in (None, ""):
                w.setText(str(default).replace(".", ","))
        elif typ == "password":
            w = LineField("password")
            if default:
                w.setText(str(default))
        elif typ == "color":
            w = ColorField(str(default or "#000000"))
        else:
            w = LineField("text")
            if default not in (None, ""):
                w.setText(str(default))
        if o.get("placeholder") and isinstance(w, LineField):
            w.setPlaceholderText(str(o["placeholder"]))
        if o.get("required") and isinstance(w, LineField):
            w.required = True
        w.setObjectName(f"opt-{name}")
        if isinstance(w, (LineField, ComboField)):
            w.setFixedWidth(CONTROL_WIDTH)
        self.inputs[name] = w
        text = QVBoxLayout()
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(0)
        lbl = TLabel(label, 14, 400, "ink", 20, wrap=True)
        lbl.setObjectName(f"label-{name}")
        text.addWidget(lbl)
        if hint_text:
            text.addWidget(TLabel(hint_text, 12, 400, "ink2", 16, wrap=True))
        hl.addLayout(text, 1)
        hl.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
        return box

    def _build_bar(self) -> None:
        self.bar = QWidget()
        self.bar.setObjectName("BarArea")
        self.bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer = QVBoxLayout(self.bar)
        outer.setContentsMargins(0, 1, 0, 0)  # 1 px = borda de cima
        outer.setSpacing(0)
        self.progress = ProgressBar()
        self.progress.hide()
        outer.addWidget(self.progress)
        self.error_box = QWidget()
        eb = QVBoxLayout(self.error_box)
        eb.setContentsMargins(0, 0, 0, 0)
        self.error_lay = eb
        self.error_wrap = _left_wrap(self.error_box, (32, 12, 32, 0))
        self.error_wrap.hide()
        outer.addWidget(self.error_wrap)
        self.submit = Button(self.tool["name"], "primary")
        self.submit.setObjectName("submit")
        self.submit.clicked.connect(self.start)
        self.clear_btn = Button("Limpar", "secondary")
        self.clear_btn.setObjectName("clear")
        self.clear_btn.clicked.connect(self.clear_all)
        self.cancel_btn = Button("Cancelar", "secondary")
        self.cancel_btn.setObjectName("cancel")
        self.cancel_btn.clicked.connect(self.cancel)
        self.cancel_btn.hide()
        self.status = TLabel("", 13, 400, "ink2", 20)
        self.status.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)
        rl.addWidget(self.submit)
        rl.addWidget(self.clear_btn)
        rl.addWidget(self.cancel_btn)
        rl.addWidget(self.status, 1)
        self.bar_row = row
        self.bar_wrap = _left_wrap(row, (32, 12, 32, 12))
        outer.addWidget(self.bar_wrap)

    # ---- modo estreito

    def set_narrow(self, narrow: bool) -> None:
        self._narrow = narrow
        self.lay.setContentsMargins(*((16, 20, 16, 24) if narrow else (32, 24, 32, 32)))
        side = 16 if narrow else 32
        self.bar_wrap.box.layout().setContentsMargins(side, 12, side, 12)
        self.error_wrap.box.layout().setContentsMargins(side, 12, side, 0)

    # ---- arquivos

    def accepts(self, name: str) -> bool:
        if not self.accept:
            return True
        low = name.lower()
        return any(low.endswith(a) for a in self.accept if a.startswith(".")) or any(
            a == low for a in self.accept
        )

    def choose_files(self) -> None:
        if self.busy:
            return
        patterns = " ".join(f"*{a}" for a in self.accept if a.startswith("."))
        filt = (
            f"Arquivos aceitos ({patterns});;Todos os arquivos (*)"
            if patterns
            else "Todos os arquivos (*)"
        )
        start = self.win.settings.value("last_open_dir", "", str) or ""
        if self.multiple:
            paths, _ = QFileDialog.getOpenFileNames(self.win, "Escolher arquivos", start, filt)
        else:
            path, _ = QFileDialog.getOpenFileName(self.win, "Escolher arquivo", start, filt)
            paths = [path] if path else []
        if paths:
            self.win.settings.setValue("last_open_dir", str(Path(paths[0]).parent))
            self.add_files(paths)

    @Slot(list)
    def add_files(self, paths: list[str]) -> None:
        if self.busy:
            return
        self.clear_output()
        picked: list[PickedFile] = []
        rejected = 0
        for raw in paths:
            p = Path(raw)
            if not p.is_file() or not self.accepts(p.name):
                rejected += 1
                continue
            try:
                size = p.stat().st_size
            except OSError:
                rejected += 1
                continue
            picked.append(PickedFile(str(p), p.name, size))
        self._clear_layout(self.file_note)
        self.file_note_box.setVisible(bool(rejected))
        if rejected:
            self.file_note.addWidget(
                Strip(
                    plural(rejected, "arquivo ignorado", "arquivos ignorados"),
                    f"Formato não aceito. Use: {self.formats}.",
                    None,
                )
            )
            self._theme_new(self.files_section)
        if not picked:
            return
        self.files = (self.files + picked) if self.multiple else [picked[0]]
        self.refresh()

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _theme_new(self, root: QWidget) -> None:
        for w in collect_themed(root):
            w.apply_tokens(widgets.current_tokens())

    def clear_output(self) -> None:
        self._clear_layout(self.error_lay)
        self.error_wrap.hide()

    def clear_all(self) -> None:
        if self.busy:
            return
        self.files = []
        self._clear_layout(self.file_note)
        self.file_note_box.hide()
        self.clear_output()
        self.refresh()

    def idle_status(self) -> str:
        if len(self.files) < self.min_files:
            return (
                f"Selecione pelo menos {self.min_files} arquivos."
                if self.min_files > 1
                else "Selecione um arquivo para começar."
            )
        total = sum(f.size for f in self.files)
        return f"{plural(len(self.files), 'arquivo', 'arquivos')}, {fmt_size(total)}"

    def refresh(self) -> None:
        rows = [
            FileRow(
                i,
                f.name,
                f.size,
                self.multiple,
                len(self.files),
                self.busy,
                on_up=lambda i=i: self.move(i, i - 1),
                on_down=lambda i=i: self.move(i, i + 1),
                on_remove=lambda i=i: self.remove(i),
            )
            for i, f in enumerate(self.files)
        ]
        self.file_list.set_rows(rows)
        self.empty_wrap.setVisible(not self.files)
        self.list_wrap.setVisible(bool(self.files))
        ready = len(self.files) >= self.min_files and not self.disabled_tool and not self.busy
        self.submit.setEnabled(ready)
        self.clear_btn.setEnabled(not self.busy and bool(self.files))
        if not self.busy:
            self.status.setText(self.idle_status())
        self._theme_new(self.list_wrap)

    @Slot(int, int)
    def move(self, i: int, j: int) -> None:
        if self.busy or j < 0 or j >= len(self.files) or i == j:
            return
        f = self.files.pop(i)
        self.files.insert(j, f)
        self.refresh()

    def remove(self, i: int) -> None:
        if self.busy or not (0 <= i < len(self.files)):
            return
        del self.files[i]
        self.clear_output()
        self.refresh()

    # ---- execução

    def collect_params(self) -> dict[str, object]:
        params: dict[str, object] = {}
        for o in self.options:
            w = self.inputs.get(o["name"])
            if w is None:
                continue
            typ = o.get("type", "text")
            if typ == "checkbox":
                params[o["name"]] = "true" if w.isChecked() else "false"
                continue
            if typ == "select":
                value = w.currentData()
            elif typ == "color":
                value = w.value()
            elif typ == "number":
                value = w.value_text()
            else:
                value = w.text()
            if value not in ("", None):
                params[o["name"]] = value
        return params

    def validate(self) -> bool:
        for o in self.options:
            w = self.inputs.get(o["name"])
            if isinstance(w, LineField):
                problem = w.problem()
                if problem:
                    widgets.show_problem(w, problem)
                    return False
        return True

    def set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.drop.enabled_drop = not busy
        self.pick.setEnabled(not busy)
        for w in self.inputs.values():
            w.setEnabled(not busy)
        self.submit.set_loading(busy)
        self.submit.setText("Processando…" if busy else self.tool["name"])
        self.cancel_btn.setVisible(busy)
        self.clear_btn.setVisible(not busy)
        self.progress.setVisible(busy)
        self.refresh()

    @Slot()
    def start(self) -> None:
        if self.busy or len(self.files) < self.min_files or self.disabled_tool:
            return
        if not self.validate():
            return
        self.clear_output()
        self._size_before = sum(f.size for f in self.files)
        self._files_at_start = list(self.files)
        params = self.collect_params()
        self._cancelled = False
        self.progress.set_value(1.0)
        self.set_busy(True)
        self.status.setText("Processando…")
        job = ToolJob(self.tool["id"], [f.path for f in self.files], params)
        job.signals.finished.connect(self._on_done)
        job.signals.failed.connect(self._on_failed)
        self._job = job
        start_job(job)

    def cancel(self) -> None:
        if not self.busy:
            return
        self._cancelled = True
        self._job = None
        self.set_busy(False)
        self.status.setText("Operação cancelada.")

    @Slot(object)
    def _on_done(self, result) -> None:
        if self._cancelled or self.sender() is not getattr(self._job, "signals", None):
            return
        self._job = None
        self.set_busy(False)
        from ..service import FileResult, InfoResult

        if isinstance(result, InfoResult):
            self.show_info(result.info)
        elif isinstance(result, FileResult):
            self.show_file(result)
        else:
            self.show_error("A resposta do processamento é inválida.")

    @Slot(str)
    def _on_failed(self, message: str) -> None:
        if self._cancelled or self.sender() is not getattr(self._job, "signals", None):
            return
        self._job = None
        self.set_busy(False)
        self.show_error(message)

    def show_error(self, message: str) -> None:
        self._clear_layout(self.error_lay)
        self.error_lay.addWidget(
            Strip(
                "Não foi possível concluir",
                message,
                "Confira os arquivos e as opções e tente de novo.",
            )
        )
        self.error_wrap.show()
        self._theme_new(self.error_wrap)

    # ---- resultado

    def _set_result(self, view: QWidget) -> None:
        self.clear_result()
        self.result_view = view
        self.result_slot.addWidget(view)
        self._theme_new(view)
        self.bar.hide()
        self.files_section.hide()
        if self.opts_section is not None:
            self.opts_section.hide()
        self.win.scroll_top()

    def clear_result(self) -> None:
        if self.result_view is not None:
            self.result_slot.removeWidget(self.result_view)
            self.result_view.deleteLater()
            self.result_view = None

    def restart(self) -> None:
        self.clear_result()
        self.result = None
        self.files = []
        self._clear_layout(self.file_note)
        self.file_note_box.hide()
        self.clear_output()
        self.bar.show()
        self.files_section.show()
        if self.opts_section is not None:
            self.opts_section.show()
        self.refresh()
        self.pick.setFocus(Qt.FocusReason.OtherFocusReason)

    def _result_shell(self, with_name: str | None) -> tuple[QWidget, QVBoxLayout]:
        wrap = Card()  # o resultado é um cartão; o que há dentro são linhas e botões
        wrap.setObjectName("result-wrap")
        bl = QVBoxLayout(wrap)
        bl.setContentsMargins(21, 21, 21, 21)  # 20 px de respiro mais 1 px da borda
        bl.setSpacing(16)
        head = QWidget()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(12)
        ico = QLabel()
        ico.setFixedSize(20, 20)
        ico.setPixmap(
            pixmap("check", widgets.current_tokens()["success"], 20, widgets._dpr(self), 2.25)
        )
        ico_col = QVBoxLayout()
        ico_col.setContentsMargins(0, 2, 0, 0)
        ico_col.addWidget(ico)
        ico_col.addStretch(1)
        hl.addLayout(ico_col)
        texts = QVBoxLayout()
        texts.setContentsMargins(0, 0, 0, 0)
        texts.setSpacing(0)
        title = TLabel("Pronto", 16, 600, "success", 24)
        title.setObjectName("result-title")
        texts.addWidget(title)
        if with_name:
            name = TLabel(with_name, 14, 500, "ink", 21, wrap=True)
            name.setObjectName("result-name")
            name.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            texts.addWidget(name)
        hl.addLayout(texts, 1)
        bl.addWidget(head)
        wrap.body_layout = bl
        wrap.ico_label = ico
        return wrap, bl

    def show_info(self, info: dict) -> None:
        self.result = info
        wrap, bl = self._result_shell(None)
        holder = QWidget()
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(render_value(info, 0))
        holder.setObjectName("info-table")
        bl.addWidget(holder)
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)
        again = Button("Começar de novo", "secondary")
        again.setObjectName("restart")
        again.clicked.connect(self.restart)
        rl.addWidget(again)
        rl.addStretch(1)
        bl.addWidget(row)
        self._set_result(wrap)
        again.setFocus(Qt.FocusReason.OtherFocusReason)

    def show_file(self, result) -> None:
        self.result = result
        fname = result.filename or (self.tool["id"] + ".bin")
        after = len(result.data)
        before = self._size_before
        files = self._files_at_start
        same_kind = len(files) == 1 and _extension(files[0].name) == _extension(fname)
        wrap, bl = self._result_shell(fname)
        if same_kind and before > 0:
            if after < before:
                pct = max(1, round((1 - after / before) * 100))
                frac = min(1.0, max(0.0, after / before))
                ruler = Ruler(frac)
                ruler.setObjectName("ruler")
                ruler.setToolTip(
                    f"Antes {fmt_size(before)}, depois {fmt_size(after)}, redução de {pct}%"
                )
                bl.addWidget(ruler)
                nums = QWidget()
                nl = QHBoxLayout(nums)
                nl.setContentsMargins(0, 0, 0, 0)
                nl.setSpacing(32)
                nl.addWidget(StatBlock("Antes", fmt_size(before)))
                nl.addWidget(StatBlock("Depois", fmt_size(after)))
                nl.addWidget(StatBlock("Redução", f"−{pct}%", good=True))
                nl.addStretch(1)
                bl.addWidget(nums)
            else:
                bl.addWidget(
                    TLabel(
                        f"O arquivo já estava otimizado. Antes {fmt_size(before)}, depois {fmt_size(after)}.",
                        14,
                        400,
                        "ink2",
                        21,
                        wrap=True,
                    )
                )
        else:
            bl.addWidget(TLabel(f"Tamanho: {fmt_size(after)}", 14, 400, "ink2", 21, wrap=True))
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)
        self.save_btn = Button("Salvar", "primary", "download")
        self.save_btn.setObjectName("save")
        self.save_btn.clicked.connect(self.save)
        self.folder_btn = Button("Abrir pasta", "secondary", "folder-open")
        self.folder_btn.setObjectName("open-folder")
        self.folder_btn.clicked.connect(self.open_folder)
        self.folder_btn.hide()
        again = Button("Começar de novo", "secondary")
        again.setObjectName("restart")
        again.clicked.connect(self.restart)
        rl.addWidget(self.save_btn)
        rl.addWidget(self.folder_btn)
        rl.addWidget(again)
        rl.addStretch(1)
        bl.addWidget(row)
        self.save_msg = TLabel("", 13, 400, "ink2", 20, wrap=True)
        self.save_msg.setObjectName("savemsg")
        self.save_msg.hide()
        bl.addWidget(self.save_msg)
        self._saved_path = None
        self._set_result(wrap)
        self.save_btn.setFocus(Qt.FocusReason.OtherFocusReason)

    # ---- salvar

    def _say(self, text: str, error: bool = False) -> None:
        self.save_msg.set_role("danger" if error else "ink2")
        self.save_msg.setText(text)
        self.save_msg.setVisible(bool(text))

    def _result_alive(self) -> bool:
        """False se o resultado já foi descartado ("Começar de novo") antes do fim do salvamento."""
        view = self.result_view
        return view is not None and shiboken6.isValid(view) and shiboken6.isValid(self.save_btn)

    @Slot()
    def save(self) -> None:
        result = self.result
        if result is None or not hasattr(result, "data"):
            return
        name = sanitize_filename(result.filename)
        start_dir = self.win.settings.value("last_save_dir", "", str) or self.win.default_dir()
        ext = _extension(name)
        filt = (
            f"Arquivo {ext.upper()} (*.{ext});;Todos os arquivos (*)"
            if ext
            else "Todos os arquivos (*)"
        )
        path, _ = QFileDialog.getSaveFileName(self.win, "Salvar", str(Path(start_dir) / name), filt)
        if not path:
            self._say("Salvamento cancelado.")
            return
        self.win.settings.setValue("last_save_dir", str(Path(path).parent))
        self.save_btn.setEnabled(False)
        self._say("Salvando…")
        job = SaveJob(path, result.data)
        job.signals.finished.connect(self._on_saved)
        job.signals.failed.connect(self._on_save_failed)
        self._save_job = job
        start_job(job)

    @Slot(object)
    def _on_saved(self, path) -> None:
        if not self._result_alive():
            return
        self.save_btn.setEnabled(True)
        self._saved_path = str(path)
        self._say(f"Salvo em {path}")
        self.folder_btn.show()

    @Slot(str)
    def _on_save_failed(self, message: str) -> None:
        if not self._result_alive():
            return
        self.save_btn.setEnabled(True)
        self._say(f"Erro ao salvar: {message}", error=True)

    @Slot()
    def open_folder(self) -> None:
        if not self._saved_path:
            return
        folder = Path(self._saved_path).parent
        if not folder.is_dir():
            self._say("Não foi possível abrir a pasta: Pasta não encontrada.", error=True)
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            self._say("Não foi possível abrir a pasta: erro desconhecido", error=True)


# ---------------------------------------------------------------- janela


DEFAULT_SIZE = QSize(1200, 820)
MIN_SIZE = QSize(800, 600)
SCREEN_FRACTION = 0.92  # a janela nunca passa de 92% da área útil da tela


def initial_geometry(available: QRect) -> QRect:
    """Geometria inicial: 1200x820 limitado a 92% da área útil, centralizada nela.

    O mínimo da janela (800x600) vence em telas minúsculas.
    """
    w = max(MIN_SIZE.width(), min(DEFAULT_SIZE.width(), int(available.width() * SCREEN_FRACTION)))
    h = max(MIN_SIZE.height(), min(DEFAULT_SIZE.height(), int(available.height() * SCREEN_FRACTION)))
    rect = QRect(0, 0, w, h)
    rect.moveCenter(available.center())
    return rect


def geometry_is_visible(frame: QRect, screens: list[QRect]) -> bool:
    """A geometria salva só vale se uma boa parte dela (barra de título incluída) cai em alguma tela."""
    for area in screens:
        inter = frame.intersected(area)
        if inter.width() >= 120 and inter.height() >= 60:
            return True
    return False


class MainWindow(QMainWindow):
    """Janela principal do LivreConvert."""

    def __init__(
        self,
        settings: QSettings | None = None,
        libreoffice: bool | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("LivreConvert")
        self.resize(DEFAULT_SIZE)
        self.setMinimumSize(MIN_SIZE)
        self.settings = settings or QSettings("LivreConvert", "LivreConvert")
        if libreoffice is None:
            from ..tools.office import libreoffice_available

            libreoffice = bool(libreoffice_available())
        self.libreoffice = libreoffice
        self.catalog: list[dict] = build_catalog()
        self.by_id = {t["id"]: t for t in self.catalog}
        self.current: str | None = None
        self.filter = ""
        self.narrow = False
        self.drawer_open = False
        self.screen_widget: QWidget | None = None
        self.mode = "light"

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        col = QVBoxLayout(root)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        self.topbar = Topbar()
        col.addWidget(self.topbar)

        self.sidebar = Sidebar(self)
        self.main_area = LayerPanel()
        ml = QVBoxLayout(self.main_area)
        ml.setSpacing(0)
        self.main_area.apply_margins()
        self.scroll = OverlayScroll()
        self.scroll.setObjectName("MainScroll")
        ml.addWidget(self.scroll, 1)
        self.bar_slot = QVBoxLayout()
        self.bar_slot.setContentsMargins(0, 0, 0, 0)
        ml.addLayout(self.bar_slot)
        self.backdrop = Backdrop(lambda: self.set_drawer(False))
        self.shell = Shell(self.sidebar, self.main_area, self.backdrop)
        col.addWidget(self.shell, 1)

        self.search = self.topbar.search
        self.search.textChanged.connect(self.set_filter)
        self.search.returnPressed.connect(self._search_enter)
        self.topbar.brand.clicked.connect(self.go_home)
        self.topbar.theme_btn.clicked.connect(self.cycle_theme)
        self.topbar.tools_btn.clicked.connect(lambda: self.set_drawer(not self.drawer_open))
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.focus_search)

        self.pref = self._saved_pref()
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._on_scheme_changed)
        self.apply_theme()
        self._update_narrow(self.width())
        self.sidebar.rebuild()
        self.go_home()

    # ---- catálogo e busca

    def tool_disabled(self, tool: dict) -> bool:
        return tool.get("requires") == "libreoffice" and not self.libreoffice

    def matches(self, tool: dict) -> bool:
        q = norm(self.filter).strip()
        return not q or q in norm(f"{tool['name']} {tool.get('description', '')}")

    def set_filter(self, text: str) -> None:
        self.filter = text
        self.sidebar.rebuild()
        if isinstance(self.screen_widget, HomeScreen):
            self.screen_widget.paint()

    def _search_enter(self) -> None:
        if not self.filter.strip():
            return
        for t in self.catalog:
            if self.matches(t) and not self.tool_disabled(t):
                self.open_tool(t["id"])
                return

    def focus_search(self) -> None:
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search.selectAll()

    # ---- navegação

    def default_dir(self) -> str:
        from PySide6.QtCore import QStandardPaths

        return QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        ) or str(Path.home())

    def scroll_top(self) -> None:
        self.scroll.verticalScrollBar().setValue(0)

    def _set_screen(self, screen: QWidget) -> None:
        self._dispose_screen()
        self.set_drawer(False)
        self.screen_widget = screen
        holder = QWidget()
        holder.setObjectName("Content")
        holder.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(0)
        screen.setMaximumWidth(MAX_INNER)
        screen.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        hl.addWidget(screen, 1)
        hl.addStretch(0)
        old = self.scroll.takeWidget()
        self.scroll.setWidget(holder)
        if old is not None:
            old.deleteLater()
        bar = getattr(screen, "bar", None)
        if bar is not None:
            self.bar_slot.addWidget(bar)
        for w in collect_themed(holder) + (collect_themed(bar) if bar is not None else []):
            w.apply_tokens(widgets.current_tokens())
        self.scroll_top()
        holder.setFocus(Qt.FocusReason.OtherFocusReason)  # como o foco no título da página (app.js)

    def _dispose_screen(self) -> None:
        sw = self.screen_widget
        if sw is None:
            return
        if isinstance(sw, ToolScreen):
            sw._cancelled = True
            sw._job = None
        bar = getattr(sw, "bar", None)
        if bar is not None:
            self.bar_slot.removeWidget(bar)
            bar.hide()
            bar.deleteLater()
        self.screen_widget = None

    def go_home(self, warning: str | None = None) -> None:
        if not isinstance(warning, str):
            warning = None
        self.current = None
        self.setWindowTitle("LivreConvert")
        self._set_screen(HomeScreen(self, warning))
        self.sidebar.set_current(None)

    def open_tool(self, tool_id: str) -> None:
        tool = self.by_id.get(tool_id)
        if tool is None:
            self.go_home("Ferramenta não encontrada.")
            return
        self.current = tool_id
        self.setWindowTitle(f"{tool['name']} - LivreConvert")
        self._set_screen(ToolScreen(self, tool))
        self.sidebar.set_current(tool_id)

    # ---- gaveta e modo estreito

    def set_drawer(self, open_: bool) -> None:
        self.drawer_open = bool(open_) and self.narrow
        self.shell.set_state(self.narrow, self.drawer_open)

    def _update_narrow(self, width: int) -> None:
        narrow = width < NARROW_BELOW
        changed = narrow != self.narrow
        self.narrow = narrow
        if changed:
            if not narrow:
                self.drawer_open = False
            self.topbar.set_narrow(narrow)
            self.main_area.set_flat(narrow)
            self.sidebar.set_drawer(narrow)
            sw = self.screen_widget
            if sw is not None and hasattr(sw, "set_narrow"):
                sw.set_narrow(narrow)
        self.shell.set_state(self.narrow, self.drawer_open)

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._update_narrow(ev.size().width())

    def keyPressEvent(self, ev) -> None:
        if ev.key() == Qt.Key.Key_Escape and self.drawer_open:
            self.set_drawer(False)
            self.topbar.tools_btn.setFocus(Qt.FocusReason.OtherFocusReason)
            ev.accept()
            return
        if ev.key() == Qt.Key.Key_Slash and not (
            ev.modifiers()
            & (
                Qt.KeyboardModifier.ControlModifier
                | Qt.KeyboardModifier.AltModifier
                | Qt.KeyboardModifier.MetaModifier
            )
        ):
            self.focus_search()
            ev.accept()
            return
        super().keyPressEvent(ev)

    # ---- tema

    def _saved_pref(self) -> str:
        value = self.settings.value("theme", "system", str)
        return value if value in ("light", "dark") else "system"

    def theme_label(self, pref: str | None = None) -> str:
        pref = pref or self.pref
        name = THEME_INFO[pref][1]
        nxt = THEME_INFO[THEME_ORDER[(THEME_ORDER.index(pref) + 1) % 3]][1].lower()
        return f"{name}. Mudar para {nxt}"

    def apply_theme(self) -> None:
        self.mode = theme.resolve_mode(self.pref, theme.system_is_dark())
        widgets.set_mode(self.mode)
        t = theme.tokens(self.mode)
        app = QApplication.instance()
        if app is not None:
            app.setPalette(theme.palette(self.mode))
            app.setStyleSheet(theme.stylesheet(self.mode))
        icon_name, _ = THEME_INFO[self.pref]
        label = self.theme_label()
        self.topbar.theme_btn.set_icon_name(icon_name, label)
        for w in collect_themed(self):
            w.apply_tokens(t)
        if self.isVisible():
            self.apply_chrome()

    def apply_chrome(self) -> bool:
        """Barra de título do Windows 11 na cor da topbar, no modo do tema (só no Windows)."""
        t = theme.tokens(self.mode)
        try:
            return winchrome.apply_window_chrome(
                int(self.winId()), dark=self.mode == "dark", caption=t["base"], border=t["line"]
            )
        except Exception:  # noqa: BLE001 (cosmético: nunca derruba a janela)
            return False

    @Slot()
    def _on_scheme_changed(self, *_args) -> None:
        if self.pref == "system":
            self.apply_theme()

    def cycle_theme(self) -> None:
        nxt = THEME_ORDER[(THEME_ORDER.index(self.pref) + 1) % 3]
        self.set_theme_pref(nxt)

    def set_theme_pref(self, pref: str) -> None:
        self.pref = pref if pref in THEME_ORDER else "system"
        if self.pref == "system":
            self.settings.remove("theme")
        else:
            self.settings.setValue("theme", self.pref)
        self.apply_theme()

    # ---- eventos de janela

    def apply_class_icon(self) -> bool:
        """Põe o logo no ícone da classe da janela, que é o que a barra de tarefas usa (Windows)."""
        try:
            return winchrome.apply_class_icon_from_window(int(self.winId()))
        except Exception:  # noqa: BLE001 (cosmético: nunca derruba a janela)
            return False

    def showEvent(self, ev) -> None:
        self.apply_class_icon()
        super().showEvent(ev)
        self.apply_chrome()  # o HWND só existe de fato depois de mostrar

    def closeEvent(self, ev) -> None:
        self.save_window_state()
        self._dispose_screen()
        super().closeEvent(ev)

    # ---- posição e tamanho da janela

    def _target_screen(self):
        from PySide6.QtGui import QCursor

        return QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()

    def place_window(self) -> bool:
        """Posiciona antes de mostrar e já põe o logo na classe da janela (barra de tarefas).

        Devolve True se a janela deve abrir maximizada.
        """
        maximized = self._place_geometry()
        self.apply_class_icon()  # só depois da geometria: winId() cria a janela nativa
        return maximized

    def _place_geometry(self) -> bool:
        """Restaura a geometria salva ou centraliza o padrão."""
        screens = [s.availableGeometry() for s in QGuiApplication.screens()]
        data = self.settings.value("window/geometry", None)
        if isinstance(data, QByteArray) and not data.isEmpty() and self.restoreGeometry(data):
            frame = self.frameGeometry()
            fits = all(
                frame.width() <= a.width() + 2 and frame.height() <= a.height() + 2
                for a in screens
                if a.intersects(frame)
            )
            if geometry_is_visible(frame, screens) and (fits or self.isMaximized()):
                return bool(self.settings.value("window/maximized", False, bool))
        screen = self._target_screen()
        if screen is not None:
            self.setGeometry(initial_geometry(screen.availableGeometry()))
        return False

    def save_window_state(self) -> None:
        if not self.isVisible():
            return
        self.settings.setValue("window/geometry", self.saveGeometry())
        self.settings.setValue("window/maximized", self.isMaximized())

    def sizeHint(self) -> QSize:
        return QSize(DEFAULT_SIZE)


__all__ = ["HomeScreen", "MainWindow", "PickedFile", "ToolScreen"]
