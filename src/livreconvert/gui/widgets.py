"""Controles da interface nativa, desenhados com os tokens de docs/DESIGN.md.

Cada controle guarda ``self.t`` (tokens do tema atual) e implementa ``apply_tokens`` para trocar
de tema sem recriar a tela. Medidas, raios e pesos de fonte seguem api/static/app.css.
"""

from __future__ import annotations

import contextlib
import math
import re
import time
import unicodedata
from collections.abc import Callable

from PySide6.QtCore import (
    QEvent,
    QMimeData,
    QPoint,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDrag,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
    QRegularExpressionValidator,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QScrollBar,
    QSizePolicy,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from . import icons, theme

# ---------------------------------------------------------------- estado de tema compartilhado

_MODE = {"value": "light"}


def set_mode(mode: str) -> None:
    _MODE["value"] = "dark" if mode == "dark" else "light"


def current_tokens() -> dict[str, str]:
    return theme.tokens(_MODE["value"])


# ---------------------------------------------------------------- utilidades

ICON_FALLBACK = "file"


def fmt_size(n: float) -> str:
    """Tamanho legível em pt-BR, igual ao fmtSize de app.js."""
    if n is None or (isinstance(n, float) and not math.isfinite(n)):
        return "-"
    if n < 1024:
        return f"{int(n)} B"
    units = ["KB", "MB", "GB"]
    v = n / 1024
    i = 0
    while v >= 1024 and i < len(units) - 1:
        v /= 1024
        i += 1
    text = f"{v:.2f}" if v < 10 else f"{v:.1f}"
    return f"{text.replace('.', ',')} {units[i]}"


def plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def norm(text: object) -> str:
    """Minúsculas sem acentos (busca), igual ao norm de app.js."""
    s = unicodedata.normalize("NFD", str(text or ""))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def qfont(px: int, weight: int = 400) -> QFont:
    f = QFont(QGuiApplication.font())
    f.setPixelSize(px)
    f.setWeight(QFont.Weight(weight))
    with contextlib.suppress(Exception):  # tabular-nums (Qt 6.7+); sem suporte, segue sem
        f.setFeature(QFont.Tag("tnum"), 1)
    return f


def pixmap(
    name: str, color: str, size: int, dpr: float = 1.0, stroke: float | None = None
) -> QPixmap:
    """Pixmap do ícone ``name`` (cai em "file" se o nome não existir)."""
    if name not in icons.ICONS:
        name = ICON_FALLBACK
    if stroke is None:
        return icons.icon_pixmap(name, color, size, dpr)
    from PySide6.QtCore import QRectF as _R
    from PySide6.QtGui import QImage
    from PySide6.QtSvg import QSvgRenderer

    svg = icons.ICONS[name].replace('stroke-width="1.75"', f'stroke-width="{stroke}"')
    renderer = QSvgRenderer(svg.replace("currentColor", color).encode("utf-8"))
    px = max(1, round(size * dpr))
    image = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    renderer.render(painter, _R(0, 0, px, px))
    painter.end()
    pm = QPixmap.fromImage(image)
    pm.setDevicePixelRatio(dpr)
    return pm


def _dpr(widget: QWidget) -> float:
    try:
        return max(1.0, float(widget.devicePixelRatioF()))
    except Exception:  # noqa: BLE001
        return 1.0


def draw_ring(widget: QWidget, color: str, radius: float = 4) -> None:
    """Anel de foco de 2 px (docs/DESIGN.md), desenhado por dentro da borda do controle."""
    p = QPainter(widget)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(color), 2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(widget.rect()).adjusted(1, 1, -1, -1), radius - 1, radius - 1)
    p.end()


# ---------------------------------------------------------------- rótulos


class TLabel(QLabel):
    """Rótulo com cor de token (``role``), fonte px/peso e altura de linha fixa."""

    def __init__(
        self,
        text: str = "",
        size: int = 14,
        weight: int = 400,
        role: str = "ink",
        line: int | None = None,
        wrap: bool = False,
        dim: float = 1.0,
        dim_bg: str = "surface",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self.t = current_tokens()
        self._role = role
        self._dim = dim
        self._dim_bg = dim_bg
        self.setFont(qfont(size, weight))
        self.setForegroundRole(QPalette.ColorRole.WindowText)  # filhos de botões herdam ButtonText
        self.setWordWrap(wrap)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if line:
            self.setMinimumHeight(line)
            if not wrap:
                self.setFixedHeight(line)
        self._paint_color()

    def set_role(self, role: str) -> None:
        self._role = role
        self._paint_color()

    def set_dim(self, dim: float) -> None:
        self._dim = dim
        self._paint_color()

    def _paint_color(self) -> None:
        color = self.t[self._role]
        if self._dim < 1.0:
            color = theme.mix(color, self.t[self._dim_bg], self._dim)
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.WindowText, QColor(color))
        self.setPalette(pal)

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self._paint_color()


class ElidedLabel(TLabel):
    """Rótulo de uma linha que corta com reticências (text-overflow: ellipsis)."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(0)

    def sizeHint(self) -> QSize:
        if self.wordWrap():
            return super().sizeHint()
        fm = QFontMetrics(self.font())
        return QSize(fm.horizontalAdvance(self.text()) + 1, super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, ev) -> None:
        if self.wordWrap():
            super().paintEvent(ev)
            return
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(QColor(self.palette().color(QPalette.ColorRole.WindowText)))
        fm = QFontMetrics(self.font())
        text = fm.elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())
        p.drawText(
            self.rect(), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), text
        )
        p.end()


class Divider(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Divider")
        self.setFixedHeight(1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)


# ---------------------------------------------------------------- botões


class _PaintButton(QPushButton):
    """Base de botões desenhados à mão: hover, pressionado, desabilitado e anel de foco."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.t = current_tokens()
        self._ring = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self.update()

    def enterEvent(self, ev) -> None:
        super().enterEvent(ev)
        self.update()

    def leaveEvent(self, ev) -> None:
        super().leaveEvent(ev)
        self.update()

    def focusInEvent(self, ev) -> None:
        super().focusInEvent(ev)
        self._ring = ev.reason() in (
            Qt.FocusReason.TabFocusReason,
            Qt.FocusReason.BacktabFocusReason,
            Qt.FocusReason.ShortcutFocusReason,
        )
        self.update()

    def focusOutEvent(self, ev) -> None:
        super().focusOutEvent(ev)
        self._ring = False
        self.update()

    def changeEvent(self, ev) -> None:
        if ev.type() == QEvent.Type.EnabledChange:
            self.setCursor(
                Qt.CursorShape.PointingHandCursor
                if self.isEnabled()
                else Qt.CursorShape.ForbiddenCursor
            )
        super().changeEvent(ev)

    def hovered(self) -> bool:
        return self.isEnabled() and self.underMouse()

    def paint_ring(self) -> None:
        if self._ring and self.hasFocus():
            draw_ring(self, self.t["accent"])


class Button(_PaintButton):
    """Botão .btn: ``primary`` (36 px), ``secondary`` (32 px, borda) ou ``accent`` (32 px)."""

    def __init__(
        self,
        text: str = "",
        variant: str = "secondary",
        icon_name: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._variant = variant
        self._icon_name = icon_name
        self._label = text
        self._loading = False
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.update)
        self._height = 36 if variant == "primary" else 32
        self._pad = 16 if variant == "primary" else 12
        self.setFixedHeight(self._height)
        self.setFont(qfont(14, 500))
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)

    # API
    def setText(self, text: str) -> None:
        self._label = text
        self.updateGeometry()
        self.update()

    def text(self) -> str:
        return self._label

    def set_loading(self, loading: bool) -> None:
        self._loading = loading
        if loading:
            self._timer.start()
        else:
            self._timer.stop()
        self.updateGeometry()
        self.update()

    def is_loading(self) -> bool:
        return self._loading

    # medidas
    def _lead_width(self) -> int:
        if self._loading:
            return 14
        return 16 if self._icon_name else 0

    def sizeHint(self) -> QSize:
        fm = QFontMetrics(self.font())
        tw = fm.horizontalAdvance(self._label)
        lead = self._lead_width()
        gap = 8 if lead and self._label else 0
        return QSize(self._pad * 2 + lead + gap + tw + 2, self._height)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # cores por estado
    def _colors(self) -> tuple[QColor, QColor | None, QColor]:
        t = self.t
        v = self._variant
        enabled = self.isEnabled()
        down = self.isDown()
        hover = self.hovered()
        if v in ("primary", "accent"):
            bg = t["accent_hover"] if (hover or down) else t["accent"]
            if down:
                bg = theme.mix("#000000", bg, 0.05)
            fg = t["accent_ink"]
            border = None
        else:
            bg = t["line"] if down else (t["accent_subtle"] if hover else t["surface"])
            fg = t["ink"]
            border = t["line"]
        if not enabled:
            base = t["surface"]
            bg = theme.mix(t["accent"] if v != "secondary" else t["surface"], base, 0.45)
            fg = theme.mix(fg, base, 0.45)
            border = theme.mix(t["line"], base, 0.45) if border else None
        return QColor(bg), (QColor(border) if border else None), QColor(fg)

    def paintEvent(self, ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg, border, fg = self._colors()
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(r, 4, 4)
        if border is not None:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(border, 1))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 3.5, 3.5)
        fm = QFontMetrics(self.font())
        tw = fm.horizontalAdvance(self._label)
        lead = self._lead_width()
        gap = 8 if lead and self._label else 0
        total = lead + gap + tw
        x = (self.width() - total) / 2
        cy = self.height() / 2
        if self._loading:
            self._paint_spinner(p, x, cy, fg)
        elif self._icon_name:
            dpr = _dpr(self)
            pm = pixmap(self._icon_name, fg.name(), 16, dpr)
            p.drawPixmap(QPointF(x, cy - 8), pm)
        p.setFont(self.font())
        p.setPen(fg)
        text_rect = QRectF(x + lead + gap, 0, tw + 2, self.height())
        p.drawText(
            text_rect, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), self._label
        )
        p.end()
        self.paint_ring()

    def _paint_spinner(self, p: QPainter, x: float, cy: float, fg: QColor) -> None:
        angle = (time.monotonic() * 1000 % 800) / 800 * 360
        p.save()
        p.translate(x + 7, cy)
        p.rotate(angle)
        pen = QPen(fg, 2)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(-6, -6, 12, 12), 45 * 16, 270 * 16)
        p.restore()


class IconButton(_PaintButton):
    """Botão só com ícone: ``icon`` (32 px, barra superior) ou ``mini`` (28 px, lista de arquivos)."""

    def __init__(
        self,
        icon_name: str,
        kind: str = "icon",
        tooltip: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._kind = kind
        side = 28 if kind == "mini" else 32
        self.setFixedSize(side, side)
        if tooltip:
            self.setToolTip(tooltip)
            self.setAccessibleName(tooltip)

    def icon_name(self) -> str:
        return self._icon_name

    def set_icon_name(self, name: str, tooltip: str | None = None) -> None:
        self._icon_name = name
        if tooltip is not None:
            self.setToolTip(tooltip)
            self.setAccessibleName(tooltip)
        self.update()

    def paintEvent(self, ev) -> None:
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        enabled = self.isEnabled()
        down = self.isDown()
        hover = self.hovered()
        bg = None
        fg = t["ink"] if hover or down else t["ink2"]
        if down:
            bg = t["line"]
        elif hover:
            bg = t["accent_subtle"]
        if not enabled:
            fg = theme.mix(t["ink2"], t["surface"], 0.35 if self._kind == "mini" else 0.45)
        if bg:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(bg))
            p.drawRoundedRect(QRectF(self.rect()), 4, 4)
        pm = pixmap(self._icon_name, fg, 16, _dpr(self))
        p.drawPixmap(QPointF((self.width() - 16) / 2, (self.height() - 16) / 2), pm)
        p.end()
        self.paint_ring()


class Checkbox(QCheckBox):
    """Caixa de seleção no estilo do navegador (accent-color), com o texto ao lado."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.t = current_tokens()
        self._label = text
        self._ring = False
        self.setFont(qfont(14, 400))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self.update()

    def text(self) -> str:
        return self._label

    def sizeHint(self) -> QSize:
        fm = QFontMetrics(self.font())
        return QSize(16 + 8 + fm.horizontalAdvance(self._label) + 2, 21)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def focusInEvent(self, ev) -> None:
        super().focusInEvent(ev)
        self._ring = ev.reason() != Qt.FocusReason.MouseFocusReason
        self.update()

    def focusOutEvent(self, ev) -> None:
        super().focusOutEvent(ev)
        self._ring = False
        self.update()

    def hitButton(self, pos: QPoint) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, ev) -> None:
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(0.5, (self.height() - 16) / 2 + 0.5, 15, 15)
        enabled = self.isEnabled()
        if self.isChecked():
            fill, edge = t["accent"], t["accent"]
        else:
            fill, edge = t["surface"], t["ink2"]
        if not enabled:
            fill = theme.mix(fill, t["surface"], 0.55)
            edge = theme.mix(edge, t["surface"], 0.55)
        p.setPen(QPen(QColor(edge), 1))
        p.setBrush(QColor(fill))
        p.drawRoundedRect(box, 3, 3)
        if self.isChecked():
            path = QPainterPath()
            x0, y0 = box.left(), box.top()
            path.moveTo(x0 + 3.2, y0 + 7.8)
            path.lineTo(x0 + 6.2, y0 + 10.8)
            path.lineTo(x0 + 11.8, y0 + 4.4)
            ink = t["accent_ink"] if enabled else theme.mix(t["accent_ink"], t["surface"], 0.55)
            pen = QPen(QColor(ink), 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        color = t["ink"] if enabled else theme.mix(t["ink"], t["surface"], 0.55)
        p.setFont(self.font())
        p.setPen(QColor(color))
        p.drawText(
            QRectF(24, 0, self.width() - 24, self.height()),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            self._label,
        )
        if self._ring and self.hasFocus():
            p.setPen(QPen(QColor(t["accent"]), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(-1, self.height() / 2 - 9, 18, 18), 4, 4)
        p.end()


# ---------------------------------------------------------------- campos


class LineField(QLineEdit):
    """Campo de texto com anel de foco. ``kind``: text | password | number."""

    def __init__(self, kind: str = "text", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.t = current_tokens()
        self.kind = kind
        self.minimum: float | None = None
        self.maximum: float | None = None
        self.step: float | None = None
        self.required = False
        self.setFixedHeight(32)
        self.setFont(qfont(14, 400))
        if kind == "password":
            self.setEchoMode(QLineEdit.EchoMode.Password)
        if kind == "number":
            self.setValidator(QRegularExpressionValidator(r"^-?\d*[.,]?\d*$", self))

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self.update()

    def paintEvent(self, ev) -> None:
        super().paintEvent(ev)
        if self.hasFocus():
            draw_ring(self, self.t["accent"])

    def keyPressEvent(self, ev) -> None:
        if self.kind == "number" and ev.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self._bump(1 if ev.key() == Qt.Key.Key_Up else -1)
            return
        super().keyPressEvent(ev)

    def _bump(self, direction: int) -> None:
        step = self.step or 1
        try:
            cur = (
                float(self.text().replace(",", ".")) if self.text().strip() else (self.minimum or 0)
            )
        except ValueError:
            cur = self.minimum or 0
        val = cur + direction * step
        if self.minimum is not None:
            val = max(self.minimum, val)
        if self.maximum is not None:
            val = min(self.maximum, val)
        self.setText(_num_text(val))

    def value_text(self) -> str:
        text = self.text().strip()
        return text.replace(",", ".") if self.kind == "number" else self.text()

    def problem(self) -> str | None:
        """Mensagem de validação (como o balão do navegador) ou None se estiver válido."""
        raw = self.text() if self.kind != "number" else self.text().strip()
        if not raw:
            return "Preencha este campo." if self.required else None
        if self.kind != "number":
            return None
        try:
            val = float(raw.replace(",", "."))
        except ValueError:
            return "Insira um número."
        if self.minimum is not None and val < self.minimum:
            return f"O valor deve ser maior ou igual a {_num_text(self.minimum)}."
        if self.maximum is not None and val > self.maximum:
            return f"O valor deve ser menor ou igual a {_num_text(self.maximum)}."
        if self.step:
            base = self.minimum if self.minimum is not None else 0.0
            ratio = (val - base) / self.step
            if abs(ratio - round(ratio)) > 1e-6:
                lo = base + math.floor(ratio) * self.step
                hi = lo + self.step
                return (
                    "Insira um valor válido. Os dois valores válidos mais próximos são "
                    f"{_num_text(lo)} e {_num_text(hi)}."
                )
        return None


def _num_text(v: float) -> str:
    if abs(v - round(v)) < 1e-9:
        return str(round(v))
    return f"{v:.6f}".rstrip("0").rstrip(".")


class ComboField(QComboBox):
    """Select com chevron e anel de foco."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.t = current_tokens()
        self.setFixedHeight(32)
        self.setFont(qfont(14, 400))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMaxVisibleItems(12)
        self.view().setFont(qfont(14, 400))

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self.update()

    def wheelEvent(self, ev) -> None:
        ev.ignore()  # rolar a página não deve trocar a opção por acidente

    def paintEvent(self, ev) -> None:
        super().paintEvent(ev)
        color = (
            self.t["ink2"]
            if self.isEnabled()
            else theme.mix(self.t["ink2"], self.t["surface"], 0.55)
        )
        p = QPainter(self)
        pm = pixmap("chevron-down", color, 16, _dpr(self))
        p.drawPixmap(QPointF(self.width() - 8 - 16 - 2, (self.height() - 16) / 2), pm)
        p.end()
        if self.hasFocus():
            draw_ring(self, self.t["accent"])


class ColorField(QPushButton):
    """Seletor de cor (input type=color): amostra de 48x32 que abre o QColorDialog."""

    changed = Signal(str)

    def __init__(self, value: str = "#000000", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.t = current_tokens()
        self._value = value if re.fullmatch(r"#[0-9a-fA-F]{6}", value or "") else "#000000"
        self._ring = False
        self.setFixedSize(48, 32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(self._value)
        self.clicked.connect(self.choose)

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self.update()

    def value(self) -> str:
        return self._value

    def set_value(self, value: str) -> None:
        if re.fullmatch(r"#[0-9a-fA-F]{6}", value or ""):
            self._value = value.lower()
            self.setToolTip(self._value)
            self.update()
            self.changed.emit(self._value)

    def choose(self) -> None:
        color = QColorDialog.getColor(QColor(self._value), self.window(), "Escolher cor")
        if color.isValid():
            self.set_value(color.name())

    def focusInEvent(self, ev) -> None:
        super().focusInEvent(ev)
        self._ring = ev.reason() != Qt.FocusReason.MouseFocusReason
        self.update()

    def focusOutEvent(self, ev) -> None:
        super().focusOutEvent(ev)
        self._ring = False
        self.update()

    def paintEvent(self, ev) -> None:
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        enabled = self.isEnabled()
        p.setPen(
            QPen(QColor(t["line"] if enabled else theme.mix(t["line"], t["surface"], 0.55)), 1)
        )
        p.setBrush(QColor(t["surface"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 3.5, 3.5)
        p.setPen(QPen(QColor(t["line"]), 1))
        p.setBrush(QColor(self._value))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(5.5, 7.5, -5.5, -7.5), 1, 1)
        p.end()
        if self._ring and self.hasFocus():
            draw_ring(self, t["accent"])


def show_problem(widget: QWidget, text: str) -> None:
    """Balão de validação abaixo do campo (como reportValidity do navegador)."""
    widget.setFocus(Qt.FocusReason.OtherFocusReason)
    pos = widget.mapToGlobal(QPoint(8, widget.height() + 2))
    QToolTip.showText(pos, text, widget, widget.rect(), 4000)


# ---------------------------------------------------------------- busca


class SearchBox(QLineEdit):
    """Campo de busca da barra superior: lupa à esquerda e atalho "Ctrl K" à direita."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.t = current_tokens()
        self.setObjectName("Search")
        self.setFixedHeight(32)
        self.setFont(qfont(14, 400))
        self.setPlaceholderText("Buscar ferramenta")
        self.setAccessibleName("Buscar ferramenta")
        self.setClearButtonEnabled(False)
        self._icon = QLabel(self)
        self._icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._icon.setFixedSize(16, 16)
        self._kbd = QLabel("Ctrl K", self)
        self._kbd.setObjectName("Kbd")
        self._kbd.setFont(qfont(12, 400))
        self._kbd.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._kbd.setFixedHeight(20)
        self._kbd.adjustSize()
        self._kbd_allowed = True
        self._place()
        self.apply_tokens(self.t)

    def set_kbd_allowed(self, allowed: bool) -> None:
        self._kbd_allowed = allowed
        self._sync_kbd()

    def _sync_kbd(self) -> None:
        self._kbd.setVisible(self._kbd_allowed and not self.hasFocus())

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self._icon.setPixmap(pixmap("search", t["ink2"], 16, _dpr(self)))
        pal = self._kbd.palette()
        pal.setColor(QPalette.ColorRole.WindowText, QColor(t["ink2"]))
        self._kbd.setPalette(pal)
        self.update()

    def _place(self) -> None:
        self._icon.move(10, 8)
        w = self._kbd.sizeHint().width()
        self._kbd.setGeometry(self.width() - 8 - w, 6, w, 20)

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._place()

    def keyPressEvent(self, ev) -> None:
        if ev.key() == Qt.Key.Key_Escape and self.text():
            self.clear()
            ev.accept()
            return
        super().keyPressEvent(ev)

    def focusInEvent(self, ev) -> None:
        super().focusInEvent(ev)
        self._sync_kbd()

    def focusOutEvent(self, ev) -> None:
        super().focusOutEvent(ev)
        self._sync_kbd()

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        self._sync_kbd()

    def paintEvent(self, ev) -> None:
        super().paintEvent(ev)
        if self.hasFocus():
            draw_ring(self, self.t["accent"])


# ---------------------------------------------------------------- barra lateral e lista inicial


class SideItem(QAbstractButton):
    """Item da barra lateral: ícone de 18 px, nome (peso 500), estados e ``current``."""

    def __init__(
        self,
        text: str,
        icon_name: str,
        disabled: bool = False,
        tooltip: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.t = current_tokens()
        self._text = text
        self._icon_name = icon_name
        self._current = False
        self._off = disabled
        self._ring = False
        self.setFont(qfont(14, 500))
        self.setFixedHeight(32)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAccessibleName(text)
        if disabled:
            self.setCursor(Qt.CursorShape.ForbiddenCursor)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.setToolTip(tooltip)
        else:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self.update()

    def set_current(self, current: bool) -> None:
        self._current = current
        self.update()

    def is_current(self) -> bool:
        return self._current

    def is_off(self) -> bool:
        return self._off

    def text(self) -> str:
        return self._text

    def sizeHint(self) -> QSize:
        return QSize(200, 32)

    def enterEvent(self, ev) -> None:
        super().enterEvent(ev)
        self.update()

    def leaveEvent(self, ev) -> None:
        super().leaveEvent(ev)
        self.update()

    def focusInEvent(self, ev) -> None:
        super().focusInEvent(ev)
        self._ring = ev.reason() in (
            Qt.FocusReason.TabFocusReason,
            Qt.FocusReason.BacktabFocusReason,
            Qt.FocusReason.ShortcutFocusReason,
        )
        self.update()

    def focusOutEvent(self, ev) -> None:
        super().focusOutEvent(ev)
        self._ring = False
        self.update()

    def paintEvent(self, ev) -> None:
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover = self.underMouse() and not self._off
        down = self.isDown() and not self._off
        bg = None
        if self._current:
            bg = t["accent_subtle"]
        if hover or down:
            bg = t["line"] if not self._current or down else t["accent_subtle"]
            if self._current and hover and not down:
                bg = t["line"]  # :hover vem depois de [aria-current] só na especificidade igual
        ink = t["accent"] if self._current else t["ink"]
        ico = t["accent"] if self._current else t["ink2"]
        if self._off:
            ink = theme.mix(ink, t["canvas"], 0.6)
            ico = theme.mix(ico, t["canvas"], 0.6)
            bg = None
        if bg:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(bg))
            p.drawRoundedRect(QRectF(self.rect()), 4, 4)
        p.drawPixmap(
            QPointF(8, (self.height() - 18) / 2), pixmap(self._icon_name, ico, 18, _dpr(self))
        )
        p.setFont(self.font())
        p.setPen(QColor(ink))
        fm = QFontMetrics(self.font())
        text = fm.elidedText(self._text, Qt.TextElideMode.ElideRight, self.width() - 8 - 18 - 8 - 8)
        p.drawText(
            QRectF(34, 0, self.width() - 42, self.height()),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            text,
        )
        p.end()
        if self._ring and self.hasFocus():
            draw_ring(self, t["accent"])


class ToolRow(QAbstractButton):
    """Linha da lista inicial: ícone, nome, descrição de uma linha e, se preciso, selo."""

    def __init__(
        self,
        name: str,
        description: str,
        icon_name: str,
        disabled: bool = False,
        badge: str = "Requer LibreOffice",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.t = current_tokens()
        self._off = disabled
        self._ring = False
        self._narrow = False
        self._name = name
        self.setAccessibleName(name)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMinimumHeight(45)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        dim = 0.6 if disabled else 1.0
        self.icon_lbl = QLabel()
        self.icon_lbl.setFixedSize(24, 18)
        self.icon_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._icon_name = icon_name
        self.name_lbl = ElidedLabel(name, 14, 500, "ink", 21, dim=dim)
        self.desc_lbl = ElidedLabel(description or "", 13, 400, "ink2", 20, dim=dim)
        self.badge_lbl = None
        if disabled:
            self.badge_lbl = QLabel(badge)
            self.badge_lbl.setObjectName("Badge")
            self.badge_lbl.setFont(qfont(12, 400))
            self.badge_lbl.setFixedHeight(20)
            self.badge_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.badge_lbl.setPalette(self._badge_palette())
        for w in (self.name_lbl, self.desc_lbl):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(8, 6, 8, 7)
        self._grid.setHorizontalSpacing(12)
        self._grid.setVerticalSpacing(0)
        self._layout_items()
        self._paint_icon()
        if disabled:
            self.setCursor(Qt.CursorShape.ForbiddenCursor)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        else:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _badge_palette(self) -> QPalette:
        pal = QPalette()
        pal.setColor(QPalette.ColorRole.WindowText, QColor(self.t["warning"]))
        return pal

    def _paint_icon(self) -> None:
        color = self.t["ink2"]
        if self._off:
            color = theme.mix(color, self.t["surface"], 0.6)
        self.icon_lbl.setPixmap(pixmap(self._icon_name, color, 18, _dpr(self)))

    def set_narrow(self, narrow: bool) -> None:
        if narrow != self._narrow:
            self._narrow = narrow
            self._layout_items()

    def _layout_items(self) -> None:
        g = self._grid
        for w in (self.icon_lbl, self.name_lbl, self.desc_lbl, self.badge_lbl):
            if w is not None:
                g.removeWidget(w)
        al = Qt.AlignmentFlag.AlignVCenter
        g.setVerticalSpacing(12 if self._narrow else 0)
        if self._narrow:
            self.name_lbl.setMinimumWidth(0)
            self.name_lbl.setMaximumWidth(16777215)
            self.name_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            self.desc_lbl.setWordWrap(True)
            self.desc_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            g.addWidget(self.icon_lbl, 0, 0, alignment=al)
            g.addWidget(self.name_lbl, 0, 1, alignment=al)
            if self.badge_lbl is not None:
                g.addWidget(self.badge_lbl, 0, 2, alignment=al)
            g.addWidget(self.desc_lbl, 1, 1, 1, 2)
            g.setColumnStretch(1, 1)
            g.setColumnStretch(2, 0)
            g.setColumnStretch(3, 0)
        else:
            self.desc_lbl.setWordWrap(False)
            self.desc_lbl.setFixedHeight(20)
            self.setMinimumHeight(45)
            self.desc_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            self.name_lbl.setFixedWidth(220)
            self.name_lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            g.addWidget(self.icon_lbl, 0, 0, alignment=al)
            g.addWidget(self.name_lbl, 0, 1, alignment=al)
            g.addWidget(self.desc_lbl, 0, 2, alignment=al)
            if self.badge_lbl is not None:
                g.addWidget(self.badge_lbl, 0, 3, alignment=al)
            g.setColumnStretch(1, 0)
            g.setColumnStretch(2, 1)
            g.setColumnStretch(3, 0)
        self._fit_desc()
        self.updateGeometry()

    def _fit_desc(self) -> None:
        """No modo estreito a descrição quebra linhas: ajusta a altura da linha ao texto."""
        if not self._narrow:
            return
        width = max(40, self.width() - 16 - 24 - 12)
        fm = QFontMetrics(self.desc_lbl.font())
        lines_h = fm.boundingRect(
            0, 0, width, 10000, int(Qt.TextFlag.TextWordWrap), self.desc_lbl.text()
        ).height()
        h = max(20, lines_h)
        if h != self.desc_lbl.height() or self.minimumHeight() != 6 + 21 + 12 + h + 7:
            self.desc_lbl.setFixedHeight(h)
            self.setMinimumHeight(6 + 21 + 12 + h + 7)

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._fit_desc()

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        for w in (self.name_lbl, self.desc_lbl):
            w.apply_tokens(t)
        if self.badge_lbl is not None:
            self.badge_lbl.setPalette(self._badge_palette())
        self._paint_icon()
        self.update()

    def enterEvent(self, ev) -> None:
        super().enterEvent(ev)
        self.update()

    def leaveEvent(self, ev) -> None:
        super().leaveEvent(ev)
        self.update()

    def focusInEvent(self, ev) -> None:
        super().focusInEvent(ev)
        self._ring = ev.reason() in (
            Qt.FocusReason.TabFocusReason,
            Qt.FocusReason.BacktabFocusReason,
            Qt.FocusReason.ShortcutFocusReason,
        )
        self.update()

    def focusOutEvent(self, ev) -> None:
        super().focusOutEvent(ev)
        self._ring = False
        self.update()

    def paintEvent(self, ev) -> None:
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = QRectF(0, 0, self.width(), self.height() - 1)
        if not self._off and (self.isDown() or self.underMouse()):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t["line"] if self.isDown() else t["accent_subtle"]))
            p.drawRoundedRect(body, 4, 4)
        p.setPen(QPen(QColor(t["line"]), 1))
        p.drawLine(QPointF(0, self.height() - 0.5), QPointF(self.width(), self.height() - 0.5))
        p.end()
        if self._ring and self.hasFocus():
            q = QPainter(self)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            q.setPen(QPen(QColor(t["accent"]), 2))
            q.setBrush(Qt.BrushStyle.NoBrush)
            q.drawRoundedRect(body.adjusted(1, 1, -1, -1), 3, 3)
            q.end()


class LinkLabel(QLabel):
    """Link de texto (cor accent, sublinhado) que chama ``on_click`` ao clicar."""

    def __init__(
        self, text: str, on_click: Callable[[], None], size: int = 12, parent=None
    ) -> None:
        super().__init__(text, parent)
        self.t = current_tokens()
        self._on_click = on_click
        f = qfont(size, 400)
        f.setUnderline(True)
        self.setFont(f)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self._paint()

    def _paint(self) -> None:
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.WindowText, QColor(self.t["accent"]))
        self.setPalette(pal)

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self._paint()

    def mouseReleaseEvent(self, ev) -> None:
        if ev.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            ev.position().toPoint()
        ):
            self._on_click()
        super().mouseReleaseEvent(ev)


class OverlayScroll(QScrollArea):
    """QScrollArea com barra de rolagem fina que flutua sobre o conteúdo (não ocupa largura)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._bar = QScrollBar(Qt.Orientation.Vertical, self)
        real = self.verticalScrollBar()
        real.rangeChanged.connect(self._range)
        real.valueChanged.connect(self._bar.setValue)
        self._bar.valueChanged.connect(real.setValue)
        self._bar.hide()

    def _range(self, lo: int, hi: int) -> None:
        real = self.verticalScrollBar()
        self._bar.setRange(lo, hi)
        self._bar.setPageStep(real.pageStep())
        self._bar.setSingleStep(real.singleStep())
        self._bar.setVisible(hi > lo)
        self._bar.raise_()

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._bar.setGeometry(self.width() - 12, 0, 12, self.height())
        real = self.verticalScrollBar()
        self._bar.setPageStep(real.pageStep())
        self._bar.raise_()


# ---------------------------------------------------------------- avisos


class Strip(QFrame):
    """Faixa de aviso: ``kind`` "error" (borda danger) ou "warn" (borda warning)."""

    def __init__(
        self,
        title: str,
        message: str | None = None,
        fix: str | None = None,
        kind: str = "error",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.t = current_tokens()
        self.setObjectName("Strip")
        self.setProperty("kind", kind)
        self.kind = kind
        self.title = title
        self.message = message
        self.fix = fix
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        row = QHBoxLayout(self)
        row.setContentsMargins(13, 12, 16, 12)
        row.setSpacing(12)
        self._ico = QLabel()
        self._ico.setFixedSize(18, 18)
        ico_col = QVBoxLayout()
        ico_col.setContentsMargins(0, 2, 0, 0)
        ico_col.addWidget(self._ico)
        ico_col.addStretch(1)
        row.addLayout(ico_col)
        body = QVBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self._title = TLabel(title, 14, 600, "ink", 21, wrap=True)
        self._title.setFixedHeight(16777215)
        body.addWidget(self._title)
        self._msg = None
        self._fix = None
        if message:
            self._msg = TLabel(message, 13, 400, "ink2", 20, wrap=True)
            body.addWidget(self._msg)
        if fix:
            self._fix = TLabel(fix, 13, 400, "ink", 20, wrap=True)
            body.addWidget(self._fix)
        row.addLayout(body, 1)
        self._paint_icon()

    def _paint_icon(self) -> None:
        role = "danger" if self.kind == "error" else "warning"
        name = "circle-alert" if self.kind == "error" else "triangle-alert"
        self._ico.setPixmap(pixmap(name, self.t[role], 18, _dpr(self)))

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        for w in (self._title, self._msg, self._fix):
            if w is not None:
                w.apply_tokens(t)
        self._paint_icon()


# ---------------------------------------------------------------- zona de soltar e arquivos


class DropZone(QFrame):
    """Zona tracejada de soltar arquivos (borda ink-2; ``over`` usa accent-subtle/accent)."""

    files_dropped = Signal(list)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.t = current_tokens()
        self.setObjectName("Drop")
        self.setAcceptDrops(True)
        self.setMinimumHeight(120)
        self._over = False
        self.enabled_drop = True

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self.update()

    def is_over(self) -> bool:
        return self._over

    def _set_over(self, over: bool) -> None:
        if over != self._over:
            self._over = over
            self.update()

    @staticmethod
    def _paths(mime: QMimeData) -> list[str]:
        out = []
        for url in mime.urls():
            if url.isLocalFile():
                out.append(url.toLocalFile())
        return out

    def dragEnterEvent(self, ev) -> None:
        if self.enabled_drop and ev.mimeData().hasUrls():
            ev.acceptProposedAction()
            self._set_over(True)
        else:
            ev.ignore()

    def dragMoveEvent(self, ev) -> None:
        if self.enabled_drop and ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dragLeaveEvent(self, ev) -> None:
        self._set_over(False)

    def dropEvent(self, ev) -> None:
        self._set_over(False)
        if not self.enabled_drop:
            ev.ignore()
            return
        paths = self._paths(ev.mimeData())
        if paths:
            ev.acceptProposedAction()
            self.files_dropped.emit(paths)

    def paintEvent(self, ev) -> None:
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = t["accent_subtle"] if self._over else t["canvas"]
        edge = t["accent"] if self._over else t["ink2"]
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(bg))
        p.drawRoundedRect(r, 6, 6)
        pen = QPen(QColor(edge), 1)
        pen.setDashPattern([3, 3])
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 6, 6)
        p.end()


MIME_ROW = "application/x-livreconvert-row"


class FileRow(QWidget):
    """Linha da lista de arquivos (``.file``): alça, índice, nome, tamanho e botões."""

    def __init__(
        self,
        index: int,
        name: str,
        size: int,
        multiple: bool,
        count: int,
        busy: bool,
        on_up: Callable[[], None],
        on_down: Callable[[], None],
        on_remove: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.t = current_tokens()
        self.index = index
        self.mark: str | None = None
        self.dragging = False
        self._press: QPoint | None = None
        self.draggable = multiple and count > 1 and not busy
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(40)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 4, 5)
        lay.setSpacing(8)
        self.grip = None
        if multiple and count > 1:
            self.grip = QLabel()
            self.grip.setFixedSize(16, 16)
            self.grip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay.addWidget(self.grip)
        self.idx = None
        if multiple:
            self.idx = TLabel(f"{index + 1}.", 14, 400, "ink2", 21)
            self.idx.setMinimumWidth(24)
            self.idx.setFixedWidth(24)
            lay.addWidget(self.idx)
        self.name_lbl = ElidedLabel(name, 14, 500, "ink", 21)
        self.name_lbl.setToolTip(name)
        lay.addWidget(self.name_lbl, 1)
        self.size_lbl = TLabel(fmt_size(size), 13, 400, "ink2", 20)
        lay.addWidget(self.size_lbl)
        btns = QHBoxLayout()
        btns.setSpacing(2)
        btns.setContentsMargins(0, 0, 0, 0)
        self.up = self.down = None
        if multiple and count > 1:
            self.up = IconButton("chevron-up", "mini", "Mover para cima")
            self.up.setAccessibleName(f"Mover {name} para cima")
            self.up.setEnabled(index > 0 and not busy)
            self.up.clicked.connect(lambda: on_up())
            self.down = IconButton("chevron-down", "mini", "Mover para baixo")
            self.down.setAccessibleName(f"Mover {name} para baixo")
            self.down.setEnabled(index < count - 1 and not busy)
            self.down.clicked.connect(lambda: on_down())
            btns.addWidget(self.up)
            btns.addWidget(self.down)
        self.remove = IconButton("x", "mini", "Remover")
        self.remove.setAccessibleName(f"Remover {name}")
        self.remove.setEnabled(not busy)
        self.remove.clicked.connect(lambda: on_remove())
        btns.addWidget(self.remove)
        lay.addLayout(btns)
        if self.draggable:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._paint_grip()

    def _paint_grip(self) -> None:
        if self.grip is not None:
            self.grip.setPixmap(pixmap("grip-vertical", self.t["ink2"], 16, _dpr(self)))

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        for w in (self.idx, self.name_lbl, self.size_lbl):
            if w is not None:
                w.apply_tokens(t)
        self._paint_grip()
        self.update()

    def set_mark(self, mark: str | None) -> None:
        self.mark = mark
        self.update()

    def set_dragging(self, dragging: bool) -> None:
        self.dragging = dragging
        self.update()

    def mousePressEvent(self, ev) -> None:
        if self.draggable and ev.button() == Qt.MouseButton.LeftButton:
            self._press = ev.position().toPoint()
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev) -> None:
        if (
            self._press is not None
            and (ev.position().toPoint() - self._press).manhattanLength() >= 6
        ):
            self._press = None
            drag = QDrag(self)
            mime = QMimeData()
            mime.setData(MIME_ROW, str(self.index).encode())
            drag.setMimeData(mime)
            drag.setPixmap(self.grab())
            self.set_dragging(True)
            drag.exec(Qt.DropAction.MoveAction)
            self.set_dragging(False)
            return
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev) -> None:
        self._press = None
        super().mouseReleaseEvent(ev)

    def paintEvent(self, ev) -> None:
        t = self.t
        p = QPainter(self)
        if self.dragging:
            p.setOpacity(0.45)
        p.setPen(QPen(QColor(t["line"]), 1))
        p.drawLine(QPointF(0, self.height() - 0.5), QPointF(self.width(), self.height() - 0.5))
        if self.mark:
            p.setOpacity(1.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t["accent"]))
            y = 0 if self.mark == "before" else self.height() - 2
            p.drawRect(0, y, self.width(), 2)
        p.end()


class FileList(QWidget):
    """Lista de ``FileRow`` com reordenação por arrastar (emite ``reordered(origem, destino)``)."""

    reordered = Signal(int, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)
        self.rows: list[FileRow] = []
        self.setAcceptDrops(True)

    def set_rows(self, rows: list[FileRow]) -> None:
        for r in self.rows:
            self._lay.removeWidget(r)
            r.setParent(None)
            r.deleteLater()
        self.rows = rows
        for r in rows:
            self._lay.addWidget(r)

    def _target(self, pos: QPoint) -> tuple[int, str] | None:
        if not self.rows:
            return None
        for i, r in enumerate(self.rows):
            geo = r.geometry()
            if pos.y() < geo.bottom() + 1 or i == len(self.rows) - 1:
                after = pos.y() > geo.top() + geo.height() / 2
                return i, "after" if after else "before"
        return None

    def _clear_marks(self) -> None:
        for r in self.rows:
            r.set_mark(None)

    def dragEnterEvent(self, ev) -> None:
        if ev.mimeData().hasFormat(MIME_ROW):
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dragMoveEvent(self, ev) -> None:
        if not ev.mimeData().hasFormat(MIME_ROW):
            ev.ignore()
            return
        ev.acceptProposedAction()
        self._clear_marks()
        target = self._target(ev.position().toPoint())
        if target:
            self.rows[target[0]].set_mark(target[1])

    def dragLeaveEvent(self, ev) -> None:
        self._clear_marks()

    def dropEvent(self, ev) -> None:
        self._clear_marks()
        if not ev.mimeData().hasFormat(MIME_ROW):
            ev.ignore()
            return
        try:
            src = int(bytes(ev.mimeData().data(MIME_ROW)).decode())
        except ValueError:
            ev.ignore()
            return
        target = self._target(ev.position().toPoint())
        if target is None:
            return
        i, where = target
        to = i + (1 if where == "after" else 0)
        if src < to:
            to -= 1
        ev.acceptProposedAction()
        if to != src:
            self.reordered.emit(src, to)


# ---------------------------------------------------------------- resultado


class Ruler(QWidget):
    """Régua de tamanho: trilho de 12 px com o preenchimento (novo/original) animado em 120 ms."""

    def __init__(self, fraction: float, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.t = current_tokens()
        self.fraction = max(0.0, min(1.0, fraction))
        self._shown = 0.0
        self.setFixedHeight(12)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(120)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(self.fraction)
        self._anim.valueChanged.connect(self._on_value)
        QTimer.singleShot(0, self._anim.start)

    def _on_value(self, v) -> None:
        self._shown = float(v)
        self.update()

    def shown_fraction(self) -> float:
        return self._shown

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self.update()

    def paintEvent(self, ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.t["line"]))
        p.drawRoundedRect(r, 4, 4)
        w = max(2.0, r.width() * self._shown) if self._shown > 0 else 2.0
        p.setBrush(QColor(self.t["success"]))
        p.drawRoundedRect(QRectF(0, 0, min(w, r.width()), r.height()), 4, 4)
        p.end()


class ProgressBar(QWidget):
    """Barra de progresso de 4 px (único elemento em pílula, ver DESIGN.md)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.t = current_tokens()
        self._value = 0.0
        self.setFixedHeight(4)

    def set_value(self, v: float) -> None:
        self._value = max(0.0, min(1.0, v))
        self.update()

    def value(self) -> float:
        return self._value

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.t = t
        self.update()

    def paintEvent(self, ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.t["line"]))
        p.drawRoundedRect(r, 2, 2)
        p.setBrush(QColor(self.t["accent"]))
        p.drawRoundedRect(QRectF(0, 0, r.width() * self._value, r.height()), 2, 2)
        p.end()


class StatBlock(QWidget):
    """Um número da régua: legenda de 12 px e valor (16 px/600, ou 24 px em ``good``)."""

    def __init__(self, label: str, value: str, good: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.small = TLabel(label, 12, 400, "ink2", 18)
        self.big = TLabel(
            value,
            24 if good else 16,
            600,
            "success" if good else "ink",
            24,
        )
        lay.addWidget(self.small)
        lay.addWidget(self.big)

    def apply_tokens(self, t: dict[str, str]) -> None:
        self.small.apply_tokens(t)
        self.big.apply_tokens(t)


KEY_LABELS = {
    "pages": "Páginas",
    "encrypted": "Protegido por senha",
    "page_sizes": "Tamanho das páginas (pt)",
    "metadata": "Metadados",
}


def _scalar_text(v: object) -> str:
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "Sim" if v else "Não"
    if isinstance(v, float):
        return _num_text(v) if abs(v) < 1e15 else str(v)
    return str(v)


def render_value(v: object, depth: int = 0) -> QWidget:
    """Valor de InfoResult como widget (port de renderValue de app.js)."""
    if v is None or not isinstance(v, (dict, list, tuple)):
        return TLabel(_scalar_text(v), 13, 400, "ink", 20, wrap=True)
    if isinstance(v, (list, tuple)):
        if all(x is None or not isinstance(x, (dict, list, tuple)) for x in v):
            return TLabel(
                ", ".join(_scalar_text(x) for x in v) or "-", 13, 400, "ink", 20, wrap=True
            )
        if all(
            isinstance(x, (list, tuple)) and not any(isinstance(y, (dict, list, tuple)) for y in x)
            for x in v
        ):
            shown = [
                " × ".join(
                    _num_text(round(n * 10) / 10)
                    if isinstance(n, (int, float)) and not isinstance(n, bool)
                    else str(n)
                    for n in x
                )
                for x in v[:50]
            ]
            more = f" … (+{len(v) - 50})" if len(v) > 50 else ""
            return TLabel(", ".join(shown) + more, 13, 400, "ink", 20, wrap=True)
        return KvTable([(str(i + 1), x) for i, x in enumerate(v)], depth)
    if not v:
        return TLabel("-", 13, 400, "ink", 20)
    return KvTable([(KEY_LABELS.get(k, k), val) for k, val in v.items()], depth)


class KvTable(QWidget):
    """Tabela chave/valor (.kv) com divisórias de 1 px entre as linhas."""

    def __init__(
        self, rows: list[tuple[str, object]], depth: int = 0, parent: QWidget | None = None
    ):
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(0)
        grid.setVerticalSpacing(0)
        grid.setColumnStretch(1, 1)
        self.keys: list[str] = []
        for i, (key, val) in enumerate(rows):
            self.keys.append(key)
            th = TLabel(key, 13, 500, "ink2", 20)
            th_box = QWidget()
            tl = QHBoxLayout(th_box)
            tl.setContentsMargins(0, 6, 12, 6)
            tl.addWidget(th, 0, Qt.AlignmentFlag.AlignTop)
            td_box = QWidget()
            dl = QVBoxLayout(td_box)
            dl.setContentsMargins(0, 6, 0, 6)
            if depth > 4:
                inner: QWidget = TLabel(_json_dump(val), 13, 400, "ink", 20, wrap=True)
            else:
                inner = render_value(val, depth + 1)
            dl.addWidget(inner, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(th_box, i * 2, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(td_box, i * 2, 1)
            grid.addWidget(Divider(), i * 2 + 1, 0, 1, 2)

    def apply_tokens(self, t: dict[str, str]) -> None:
        for w in self.findChildren(TLabel):
            w.apply_tokens(t)


def _json_dump(v: object) -> str:
    import json

    try:
        return json.dumps(v, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(v)


def collect_themed(root: QWidget) -> list[QWidget]:
    """Todos os widgets sob ``root`` (inclusive) que sabem trocar de tema."""
    found = [root] if hasattr(root, "apply_tokens") else []
    found += [w for w in root.findChildren(QWidget) if hasattr(w, "apply_tokens")]
    return found
