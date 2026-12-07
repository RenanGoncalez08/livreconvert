"""Edição visual de PDFs: marca d'água e numeração de páginas."""

from __future__ import annotations

import io
import math
import re
from string import Formatter

import pikepdf
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from livreconvert.core.errors import InvalidInputError
from livreconvert.core.locks import with_qpdf_lock
from livreconvert.core.pages import parse_page_spec
from livreconvert.core.pdfio import open_pdf, save_pdf

_FONT = "Helvetica"
_MARGIN = 28.0
_POSITIONS = {
    f"{v}-{h}" for v in ("top", "bottom") for h in ("left", "center", "right")
}
_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _check_text(text: str, what: str) -> str:
    """Normaliza o texto e garante que a fonte padrão (WinAnsi) consegue desenhá-lo."""
    if not isinstance(text, str):
        raise InvalidInputError(f"{what} inválido.")
    clean = " ".join(text.split())
    if not clean:
        raise InvalidInputError(f"{what} não pode ser vazio.")
    try:
        clean.encode("cp1252")
    except UnicodeEncodeError as exc:
        raise InvalidInputError(
            f"{what} contém caracteres não suportados (use letras latinas, números e acentos)."
        ) from exc
    return clean


def _check_number(value: float, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidInputError(f"{name} inválido.")
    if not math.isfinite(value) or not low <= value <= high:
        raise InvalidInputError(f"{name} deve estar entre {low:g} e {high:g}.")
    return float(value)


def _parse_color(color: str) -> tuple[float, float, float]:
    if not isinstance(color, str) or not _COLOR_RE.match(color):
        raise InvalidInputError("Cor inválida; use o formato #RRGGBB.")
    return tuple(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))  # type: ignore[return-value]


def _page_rotation(page: pikepdf.Page) -> int:
    """Rotação efetiva (herdada) da página, normalizada em {0, 90, 180, 270}."""
    node = page.obj
    for _ in range(64):
        if "/Rotate" in node:
            try:
                return int(node.Rotate) % 360 // 90 * 90
            except (TypeError, ValueError):
                return 0
        if "/Parent" not in node:
            break
        node = node.Parent
    return 0


def _page_geometry(page: pikepdf.Page) -> tuple[pikepdf.Rectangle, float, float, int, float, float]:
    """Retorna (cropbox, w_raw, h_raw, rotação, w_visível, h_visível)."""
    llx, lly, urx, ury = (float(v) for v in page.cropbox)
    box = pikepdf.Rectangle(llx, lly, urx, ury)
    w, h = urx - llx, ury - lly
    if w <= 0 or h <= 0:
        raise InvalidInputError("Página com dimensões inválidas.")
    rot = _page_rotation(page)
    vw, vh = (h, w) if rot in (90, 270) else (w, h)
    return box, w, h, rot, vw, vh


def _to_raw_matrix(rot: int, w: float, h: float) -> tuple[float, ...]:
    """Matriz que leva coordenadas como o usuário vê a página às coordenadas internas."""
    return {
        0: (1, 0, 0, 1, 0, 0),
        90: (0, 1, -1, 0, w, 0),
        180: (-1, 0, 0, -1, w, h),
        270: (0, -1, 1, 0, 0, h),
    }[rot]


def _overlay_page(w: float, h: float, rot: int, draw) -> pikepdf.Pdf:
    """Cria um PDF de 1 página (tamanho cru w x h); `draw(c, vw, vh)` desenha no espaço visível."""
    vw, vh = (h, w) if rot in (90, 270) else (w, h)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(w, h))
    c.transform(*_to_raw_matrix(rot, w, h))
    draw(c, vw, vh)
    c.showPage()
    c.save()
    return pikepdf.open(io.BytesIO(buf.getvalue()))


def _apply(pdf: pikepdf.Pdf, index: int, draw) -> None:
    page = pdf.pages[index]
    box, w, h, rot, _, _ = _page_geometry(page)
    overlay = _overlay_page(w, h, rot, draw)
    # Não usamos Page.add_overlay: ele compensa /Rotate por conta própria e desalinharia a
    # camada, que já foi desenhada no espaço visível (ver _to_raw_matrix).
    form = pdf.copy_foreign(overlay.pages[0].as_form_xobject())
    name = page.add_resource(form, pikepdf.Name.XObject, pikepdf.Name.LivreOverlay)
    page.contents_add(pikepdf.Stream(pdf, b"q"), prepend=True)
    placement = f"Q q 1 0 0 1 {box.llx} {box.lly} cm {name} Do Q".encode()
    page.contents_add(pikepdf.Stream(pdf, placement), prepend=False)


@with_qpdf_lock
def add_watermark(
    data: bytes,
    text: str,
    font_size: float = 48,
    opacity: float = 0.3,
    angle: float = 45,
    color: str = "#888888",
    spec: str | None = None,
) -> bytes:
    """Aplica uma marca d'água de texto centralizada nas páginas escolhidas.

    O texto aceita acentos (Latin-1). ``angle`` é em graus, anti-horário, relativo à página
    como o usuário a vê (respeita /Rotate). ``spec`` usa a sintaxe de ``parse_page_spec``.
    """
    text = _check_text(text, "Texto da marca d'água")
    font_size = _check_number(font_size, "Tamanho da fonte", 4, 400)
    opacity = _check_number(opacity, "Opacidade", 0, 1)
    angle = _check_number(angle, "Ângulo", -360, 360)
    rgb = _parse_color(color)

    pdf = open_pdf(data)
    indices = parse_page_spec(spec, len(pdf.pages))

    def draw(c: canvas.Canvas, vw: float, vh: float) -> None:
        c.setFillColorRGB(*rgb)
        c.setFillAlpha(opacity)
        c.setFont(_FONT, font_size)
        c.translate(vw / 2, vh / 2)
        c.rotate(angle)
        c.drawCentredString(0, -font_size * 0.35, text)

    for i in indices:
        _apply(pdf, i, draw)
    return save_pdf(pdf)


def _check_format(fmt: str) -> str:
    """Aceita apenas os campos {n} e {total}, sem especificações de formato."""
    if not isinstance(fmt, str) or not fmt:
        raise InvalidInputError("Formato de numeração inválido.")
    try:
        parsed = list(Formatter().parse(fmt))
    except ValueError as exc:
        raise InvalidInputError("Formato inválido (chaves desbalanceadas).") from exc
    for _, field, spec, conv in parsed:
        if field is None:
            continue
        if field not in ("n", "total") or spec or conv:
            raise InvalidInputError("Formato de numeração só aceita {n} e {total}.")
    _check_text(fmt.replace("{", "").replace("}", "") or "x", "Formato de numeração")
    return fmt


@with_qpdf_lock
def add_page_numbers(
    data: bytes,
    position: str = "bottom-center",
    start: int = 1,
    fmt: str = "{n}",
    font_size: float = 12,
    spec: str | None = None,
) -> bytes:
    """Escreve o número em cada página escolhida.

    ``position`` ∈ {top,bottom}-{left,center,right}. ``fmt`` aceita ``{n}`` e ``{total}``.
    O número da página de índice ``i`` (0-based, no documento todo) é ``start + i``; mesmo
    com ``spec``, a contagem segue a posição real no documento. ``{total}`` é o último
    número do documento (``start + páginas - 1``, ou seja, a contagem de páginas se
    ``start=1``).
    """
    if position not in _POSITIONS:
        raise InvalidInputError(
            "Posição inválida; use top|bottom-left|center|right (ex.: bottom-center)."
        )
    if isinstance(start, bool) or not isinstance(start, int) or not -100000 <= start <= 1000000:
        raise InvalidInputError("Número inicial inválido.")
    font_size = _check_number(font_size, "Tamanho da fonte", 4, 400)
    fmt = _check_format(fmt)

    pdf = open_pdf(data)
    count = len(pdf.pages)
    indices = parse_page_spec(spec, count)
    total = start + count - 1
    vert, horiz = position.split("-")

    for i in indices:
        label = fmt.format(n=start + i, total=total)

        def draw(c: canvas.Canvas, vw: float, vh: float, label: str = label) -> None:
            c.setFillColorRGB(0, 0, 0)
            c.setFont(_FONT, font_size)
            width = stringWidth(label, _FONT, font_size)
            if horiz == "left":
                x = _MARGIN
            elif horiz == "right":
                x = vw - _MARGIN - width
            else:
                x = (vw - width) / 2
            y = _MARGIN if vert == "bottom" else vh - _MARGIN - font_size * 0.75
            c.drawString(x, y, label)

        _check_text(label, "Número")
        _apply(pdf, i, draw)
    return save_pdf(pdf)
