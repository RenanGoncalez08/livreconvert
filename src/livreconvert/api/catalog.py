"""Catálogo de ferramentas servido em ``GET /api/tools`` (o frontend monta as telas a partir dele)."""

from __future__ import annotations

from typing import Any

PDF = [".pdf"]
IMAGES = [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tiff", ".tif"]
OFFICE = [
    ".doc", ".docx", ".odt", ".rtf", ".txt",
    ".xls", ".xlsx", ".ods", ".csv",
    ".ppt", ".pptx", ".odp",
]  # fmt: skip


def _choices(*pairs: tuple[str, str]) -> list[dict[str, str]]:
    return [{"value": v, "label": label} for v, label in pairs]


def _select(name: str, label: str, default: str, *pairs: tuple[str, str], **extra: Any) -> dict:
    return {
        "name": name,
        "type": "select",
        "label": label,
        "default": default,
        "choices": _choices(*pairs),
        **extra,
    }


def _text(name: str, label: str, default: str = "", **extra: Any) -> dict:
    return {"name": name, "type": "text", "label": label, "default": default, **extra}


def _number(name: str, label: str, default: Any, **extra: Any) -> dict:
    return {"name": name, "type": "number", "label": label, "default": default, **extra}


def _tool(
    id_: str,
    group: str,
    name: str,
    description: str,
    icon: str,
    endpoint: str,
    accept: list[str],
    *,
    multiple: bool = False,
    min_files: int = 1,
    options: list[dict] | None = None,
    requires: str | None = None,
) -> dict:
    return {
        "id": id_,
        "group": group,
        "name": name,
        "description": description,
        "icon": icon,
        "endpoint": endpoint,
        "accept": accept,
        "file_field": "files" if multiple else "file",
        "multiple": multiple,
        "min_files": min_files,
        "requires": requires,
        "options": options or [],
    }


_PAGES_HELP = "Ex.: 1-3,5 ou 2-last"
_POSITIONS = (
    ("bottom-center", "Rodapé, centro"),
    ("bottom-right", "Rodapé, direita"),
    ("bottom-left", "Rodapé, esquerda"),
    ("top-center", "Topo, centro"),
    ("top-right", "Topo, direita"),
    ("top-left", "Topo, esquerda"),
)


def build_catalog() -> list[dict]:
    return [
        _tool(
            "pdf-merge",
            "pdf",
            "Juntar PDF",
            "Combina vários PDFs em um único arquivo, na ordem que você escolher.",
            "merge",
            "/api/pdf/merge",
            PDF,
            multiple=True,
            min_files=2,
        ),
        _tool(
            "pdf-split",
            "pdf",
            "Dividir PDF",
            "Separa o PDF em uma página por arquivo ou em intervalos personalizados.",
            "split",
            "/api/pdf/split",
            PDF,
            options=[
                _select(
                    "mode",
                    "Modo",
                    "each",
                    ("each", "Uma página por arquivo"),
                    ("ranges", "Por intervalos"),
                ),
                _text(
                    "ranges",
                    "Intervalos",
                    placeholder="1-3,4-5",
                    help="Só no modo por intervalos: grupos separados por vírgula.",
                ),
            ],
        ),
        _tool(
            "pdf-extract",
            "pdf",
            "Extrair páginas",
            "Cria um novo PDF apenas com as páginas escolhidas.",
            "extract",
            "/api/pdf/extract",
            PDF,
            options=[
                _text("pages", "Páginas", placeholder="1-3,5", required=True, help=_PAGES_HELP)
            ],
        ),
        _tool(
            "pdf-delete",
            "pdf",
            "Apagar páginas",
            "Remove as páginas indesejadas do PDF.",
            "delete",
            "/api/pdf/delete",
            PDF,
            options=[
                _text(
                    "pages",
                    "Páginas a apagar",
                    placeholder="2,4-6",
                    required=True,
                    help=_PAGES_HELP,
                )
            ],
        ),
        _tool(
            "pdf-rotate",
            "pdf",
            "Girar PDF",
            "Gira todas as páginas, ou só as que você indicar.",
            "rotate",
            "/api/pdf/rotate",
            PDF,
            options=[
                _select(
                    "angle",
                    "Ângulo",
                    "90",
                    ("90", "90° à direita"),
                    ("180", "180°"),
                    ("270", "90° à esquerda"),
                ),
                _text("pages", "Páginas", placeholder="Todas", help=_PAGES_HELP),
            ],
        ),
        _tool(
            "pdf-reorder",
            "pdf",
            "Reorganizar páginas",
            "Define a nova ordem das páginas do PDF.",
            "reorder",
            "/api/pdf/reorder",
            PDF,
            options=[
                _text(
                    "order",
                    "Nova ordem",
                    placeholder="3,1,2",
                    required=True,
                    help="Cite cada página exatamente uma vez.",
                )
            ],
        ),
        _tool(
            "pdf-compress",
            "pdf",
            "Comprimir PDF",
            "Reduz o tamanho do PDF ajustando imagens ao tamanho em que aparecem, sem perda visível relevante.",
            "compress",
            "/api/pdf/compress",
            PDF,
            options=[
                _select(
                    "level",
                    "Nível",
                    "medium",
                    ("low", "Baixa compressão (máx. qualidade)"),
                    ("medium", "Recomendada"),
                    ("high", "Extrema (menor arquivo)"),
                ),
            ],
        ),
        _tool(
            "pdf-repair",
            "pdf",
            "Reparar PDF",
            "Tenta consertar PDFs danificados ou com estrutura inválida.",
            "repair",
            "/api/pdf/repair",
            PDF,
        ),
        _tool(
            "pdf-watermark",
            "pdf",
            "Marca d'água",
            "Aplica um texto em diagonal sobre as páginas.",
            "watermark",
            "/api/pdf/watermark",
            PDF,
            options=[
                _text("text", "Texto", required=True, placeholder="CONFIDENCIAL"),
                _number("font_size", "Tamanho da fonte", 48, min=6, max=300, step=1),
                _number("opacity", "Opacidade", 0.3, min=0.05, max=1, step=0.05),
                _number("angle", "Ângulo", 45, min=-180, max=180, step=5),
                {"name": "color", "type": "color", "label": "Cor", "default": "#888888"},
                _text("pages", "Páginas", placeholder="Todas", help=_PAGES_HELP),
            ],
        ),
        _tool(
            "pdf-page-numbers",
            "pdf",
            "Numerar páginas",
            "Adiciona o número de cada página no topo ou no rodapé.",
            "numbers",
            "/api/pdf/page-numbers",
            PDF,
            options=[
                _select("position", "Posição", "bottom-center", *_POSITIONS),
                _number("start", "Começar em", 1, min=0, step=1),
                _text(
                    "fmt", "Formato", "{n}", help="Use {n} para a página e {total} para o total."
                ),
                _number("font_size", "Tamanho da fonte", 12, min=4, max=72, step=1),
                _text("pages", "Páginas", placeholder="Todas", help=_PAGES_HELP),
            ],
        ),
        _tool(
            "pdf-protect",
            "security",
            "Proteger PDF",
            "Criptografa o PDF (AES-256) com uma senha de abertura.",
            "lock",
            "/api/pdf/protect",
            PDF,
            options=[
                {
                    "name": "password",
                    "type": "password",
                    "label": "Senha",
                    "default": "",
                    "required": True,
                },
                {
                    "name": "allow_print",
                    "type": "checkbox",
                    "label": "Permitir impressão",
                    "default": True,
                },
                {
                    "name": "allow_copy",
                    "type": "checkbox",
                    "label": "Permitir copiar conteúdo",
                    "default": False,
                },
            ],
        ),
        _tool(
            "pdf-unlock",
            "security",
            "Desbloquear PDF",
            "Remove a senha de um PDF protegido (você precisa conhecer a senha).",
            "unlock",
            "/api/pdf/unlock",
            PDF,
            options=[{"name": "password", "type": "password", "label": "Senha", "default": ""}],
        ),
        _tool(
            "pdf-info",
            "pdf",
            "Informações do PDF",
            "Mostra número de páginas, tamanhos e metadados do documento.",
            "info",
            "/api/pdf/info",
            PDF,
            options=[
                {
                    "name": "password",
                    "type": "password",
                    "label": "Senha (se houver)",
                    "default": "",
                }
            ],
        ),
        _tool(
            "pdf-to-images",
            "convert",
            "PDF para imagens",
            "Converte cada página do PDF em uma imagem PNG ou JPG.",
            "to-images",
            "/api/pdf/to-images",
            PDF,
            options=[
                _select("fmt", "Formato", "png", ("png", "PNG"), ("jpg", "JPG")),
                _number("dpi", "Resolução (DPI)", 150, min=36, max=600, step=1),
                _text("pages", "Páginas", placeholder="Todas", help=_PAGES_HELP),
            ],
        ),
        _tool(
            "pdf-to-text",
            "convert",
            "PDF para texto",
            "Extrai o texto do PDF para um arquivo .txt.",
            "text",
            "/api/pdf/to-text",
            PDF,
        ),
        _tool(
            "pdf-to-docx",
            "convert",
            "PDF para Word",
            "Converte o PDF em documento Word editável (qualidade básica).",
            "word",
            "/api/pdf/to-docx",
            PDF,
            requires="libreoffice",
        ),
        _tool(
            "images-to-pdf",
            "convert",
            "Imagens para PDF",
            "Junta uma ou mais imagens em um PDF, uma por página.",
            "images-to-pdf",
            "/api/images/to-pdf",
            IMAGES,
            multiple=True,
            options=[
                _select(
                    "page_size",
                    "Tamanho da página",
                    "fit",
                    ("fit", "Ajustar à imagem"),
                    ("A4", "A4"),
                    ("letter", "Carta"),
                ),
                _number("margin", "Margem (pt)", 0, min=0, max=200, step=1),
            ],
        ),
        _tool(
            "office-to-pdf",
            "convert",
            "Office para PDF",
            "Converte documentos Word, Excel, PowerPoint e similares em PDF.",
            "office",
            "/api/office/to-pdf",
            OFFICE,
            multiple=True,
            requires="libreoffice",
        ),
        _tool(
            "image-convert",
            "image",
            "Converter imagem",
            "Troca o formato das imagens (PNG, JPG, WebP, BMP, GIF, TIFF).",
            "convert",
            "/api/image/convert",
            IMAGES,
            multiple=True,
            options=[
                _select(
                    "target_fmt",
                    "Converter para",
                    "png",
                    ("png", "PNG"),
                    ("jpg", "JPG"),
                    ("webp", "WebP"),
                    ("bmp", "BMP"),
                    ("gif", "GIF"),
                    ("tiff", "TIFF"),
                ),
                _number("quality", "Qualidade", 90, min=1, max=95, step=1),
            ],
        ),
        _tool(
            "image-resize",
            "image",
            "Redimensionar imagem",
            "Altera as dimensões por pixels ou por porcentagem.",
            "resize",
            "/api/image/resize",
            IMAGES,
            multiple=True,
            options=[
                _number("width", "Largura (px)", "", min=1, step=1),
                _number("height", "Altura (px)", "", min=1, step=1),
                _number(
                    "percent",
                    "Porcentagem",
                    "",
                    min=1,
                    max=1000,
                    step=1,
                    help="Se informada, vale no lugar de largura e altura.",
                ),
                {
                    "name": "keep_aspect",
                    "type": "checkbox",
                    "label": "Manter proporção",
                    "default": True,
                },
            ],
        ),
        _tool(
            "image-compress",
            "image",
            "Comprimir imagem",
            "Reduz o tamanho do arquivo da imagem.",
            "compress",
            "/api/image/compress",
            IMAGES,
            multiple=True,
            options=[_number("quality", "Qualidade", 70, min=1, max=95, step=1)],
        ),
        _tool(
            "image-rotate",
            "image",
            "Girar imagem",
            "Gira as imagens no sentido horário.",
            "rotate",
            "/api/image/rotate",
            IMAGES,
            multiple=True,
            options=[
                _select(
                    "angle",
                    "Ângulo",
                    "90",
                    ("90", "90° à direita"),
                    ("180", "180°"),
                    ("270", "90° à esquerda"),
                ),
            ],
        ),
    ]
