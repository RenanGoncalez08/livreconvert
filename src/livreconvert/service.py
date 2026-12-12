"""Camada de execução compartilhada (sem Qt, sem HTTP).

``run_tool(tool_id, files, params)`` executa qualquer ferramenta do catálogo
(``api/catalog.py``) com os mesmos nomes de saída, padrões, limites e mensagens de erro da
API HTTP. É usada tanto pelas rotas FastAPI quanto pelo app de desktop.
"""

from __future__ import annotations

import io
import logging
import os
import zipfile
from collections.abc import Callable
from dataclasses import dataclass

from .core.errors import DependencyMissingError, InvalidInputError, LivreConvertError
from .tools import image_tools, pdf_convert, pdf_edit, pdf_optimize, pdf_organize, pdf_security
from .tools.office import libreoffice_available, office_to_pdf, pdf_to_docx

log = logging.getLogger("livreconvert")

PDF_MIME = "application/pdf"
ZIP_MIME = "application/zip"
TEXT_MIME = "text/plain; charset=utf-8"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_IMAGE_MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "bmp": "image/bmp",
    "gif": "image/gif",
    "tiff": "image/tiff",
}
_MAX_STEM = 100  # limite do nome-base dos downloads (cabeçalho e caminhos do SO)

Param = str | bool | int | float | None


@dataclass(frozen=True)
class FileResult:
    filename: str  # nome sugerido para salvar (já seguro)
    data: bytes
    media_type: str


@dataclass(frozen=True)
class InfoResult:
    info: dict  # o mesmo JSON que /api/pdf/info devolve


class PayloadTooLargeError(LivreConvertError):
    http_status = 413


class InternalToolError(LivreConvertError):
    """Falha inesperada de uma biblioteca, já com mensagem segura para o usuário."""

    http_status = 500


# ---------- configuração ----------


def _env_number(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, ""))
    except ValueError:
        return default
    return value if value > 0 else default


def max_bytes() -> int:
    return int(_env_number("LIVRECONVERT_MAX_MB", 100) * 1024 * 1024)


def max_files() -> int:
    return int(_env_number("LIVRECONVERT_MAX_FILES", 50))


def too_large_msg() -> str:
    mb = max_bytes() / (1024 * 1024)
    return f"Os arquivos enviados excedem o limite de {mb:g} MB."


def require_libreoffice() -> None:
    if not libreoffice_available():
        raise DependencyMissingError(
            "Esta conversão precisa do LibreOffice, que não está instalado no servidor."
        )


# ---------- nomes e zip ----------


def safe_stem(filename: str | None, fallback: str = "arquivo") -> str:
    """Nome-base sem diretórios, extensão nem caracteres de controle."""
    name = (filename or "").replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"|?*')
    stem = os.path.splitext(name)[0].strip(" .")[:_MAX_STEM].strip(" .")
    return stem or fallback


def _ext(filename: str | None) -> str:
    return (
        os.path.splitext((filename or "").replace("\\", "/").split("/")[-1])[1].lower().lstrip(".")
    )


def unique_name(name: str, used: set[str]) -> str:
    base, ext = os.path.splitext(name)
    candidate, n = name, 1
    while candidate.lower() in used:
        n += 1
        candidate = f"{base}_{n}{ext}"
    used.add(candidate.lower())
    return candidate


def make_zip(entries: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    used: set[str] = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            zf.writestr(unique_name(name, used), data)
    return buf.getvalue()


def mime_for(filename: str) -> str:
    ext = _ext(filename)
    if ext == "pdf":
        return PDF_MIME
    return _IMAGE_MIME.get(ext, "application/octet-stream")


def _outputs(outputs: list[tuple[str, bytes]], zip_name: str) -> FileResult:
    """1 saída -> o arquivo; várias -> zip."""
    if len(outputs) == 1:
        name, data = outputs[0]
        return FileResult(name, data, mime_for(name))
    return FileResult(zip_name, make_zip(outputs), ZIP_MIME)


def _image_ext(name: str, data: bytes) -> str:
    """Extensão do formato real da imagem (cai para a do nome)."""
    try:
        from PIL import Image

        fmt = (Image.open(io.BytesIO(data)).format or "").lower()
    except Exception:  # noqa: BLE001 - só adivinhando a extensão; a ferramenta valida depois
        fmt = ""
    if fmt:
        return "jpg" if fmt == "jpeg" else fmt
    ext = _ext(name)
    return "jpg" if ext == "jpeg" else (ext or "png")


# ---------- parâmetros ----------


def _blank(v: object) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def raw_str(v: object) -> str:
    """Texto sem tratar espaços como vazio (equivale ao ``valor or ""`` das rotas)."""
    if v is None:
        return ""
    return v if isinstance(v, str) else str(v)


def p_str(v: object, default: str | None = "") -> str | None:
    if _blank(v):
        return default
    return v if isinstance(v, str) else str(v)


def p_int(v: object, default: int | None, label: str) -> int | None:
    if _blank(v):
        return default
    try:
        return int(float(v))  # type: ignore[arg-type]
    except (ValueError, OverflowError, TypeError):  # "abc"/"nan"; "inf"/"1e999"
        raise InvalidInputError(f"Valor inválido para {label}: {v!r}.") from None


def p_float(v: object, default: float | None, label: str) -> float | None:
    if _blank(v):
        return default
    try:
        return float(v)  # type: ignore[arg-type]
    except (ValueError, TypeError):
        raise InvalidInputError(f"Valor inválido para {label}: {v!r}.") from None


def p_bool(v: object, default: bool) -> bool:
    if isinstance(v, bool):
        return v
    if _blank(v):
        return default
    if isinstance(v, int | float):
        return bool(v)
    s = str(v).strip().lower()
    if s in ("true", "1", "on", "yes", "sim"):
        return True
    if s in ("false", "0", "off", "no", "não", "nao"):
        return False
    raise InvalidInputError(f"Valor inválido (esperado verdadeiro/falso): {v!r}.")


# ---------- validação de arquivos ----------

Files = list[tuple[str, bytes]]


def validate_files(files: Files) -> None:
    """Mesmas regras de upload da API: vazio, quantidade, tamanho total e arquivo vazio."""
    if not files:
        raise InvalidInputError("Nenhum arquivo enviado.")
    if len(files) > max_files():
        raise PayloadTooLargeError(f"Máximo de {max_files()} arquivos por envio.")
    limit = max_bytes()
    total = 0
    for name, data in files:
        total += len(data)
        if total > limit:
            raise PayloadTooLargeError(too_large_msg())
        if not data:
            raise InvalidInputError(f"O arquivo '{safe_stem(name)}' está vazio.")


# ---------- ferramentas ----------

Params = dict[str, object]
Handler = Callable[[Files, Params], "FileResult | InfoResult"]


def _single_pdf(name: str, suffix: str, data: bytes) -> FileResult:
    return FileResult(f"{safe_stem(name)}_{suffix}.pdf", data, PDF_MIME)


def _pdf_merge(files: Files, p: Params):
    return FileResult("merged.pdf", pdf_organize.merge_pdfs([d for _, d in files]), PDF_MIME)


def _pdf_split(files: Files, p: Params):
    name, data = files[0]
    stem = safe_stem(name)
    mode = p_str(p.get("mode"), "each")
    parts = pdf_organize.split_pdf(data, mode, p_str(p.get("ranges"), None))
    return FileResult(
        f"{stem}_paginas.zip", make_zip([(f"{stem}_{n}", d) for n, d in parts]), ZIP_MIME
    )


def _pdf_extract(files: Files, p: Params):
    name, data = files[0]
    return _single_pdf(name, "extraido", pdf_organize.extract_pages(data, raw_str(p.get("pages"))))


def _pdf_delete(files: Files, p: Params):
    name, data = files[0]
    out = pdf_organize.delete_pages(data, raw_str(p.get("pages")))
    return _single_pdf(name, "sem_paginas", out)


def _pdf_rotate(files: Files, p: Params):
    name, data = files[0]
    ang = p_int(p.get("angle"), 90, "ângulo")
    return _single_pdf(
        name, "girado", pdf_organize.rotate_pdf(data, ang, p_str(p.get("pages"), None))
    )


def _pdf_reorder(files: Files, p: Params):
    name, data = files[0]
    return _single_pdf(
        name, "reordenado", pdf_organize.reorder_pages(data, raw_str(p.get("order")))
    )


def _pdf_compress(files: Files, p: Params):
    name, data = files[0]
    return _single_pdf(
        name, "comprimido", pdf_optimize.compress_pdf(data, p_str(p.get("level"), "medium"))
    )


def _pdf_repair(files: Files, p: Params):
    name, data = files[0]
    return _single_pdf(name, "reparado", pdf_optimize.repair_pdf(data))


def _pdf_protect(files: Files, p: Params):
    name, data = files[0]
    password = p.get("password")
    if _blank(password):
        raise InvalidInputError("Informe uma senha para proteger o PDF.")
    out = pdf_security.protect_pdf(
        data,
        raw_str(password),
        allow_print=p_bool(p.get("allow_print"), True),
        allow_copy=p_bool(p.get("allow_copy"), False),
    )
    return _single_pdf(name, "protegido", out)


def _pdf_unlock(files: Files, p: Params):
    name, data = files[0]
    return _single_pdf(
        name, "desbloqueado", pdf_security.unlock_pdf(data, raw_str(p.get("password")))
    )


def _pdf_watermark(files: Files, p: Params):
    name, data = files[0]
    text = p.get("text")
    if _blank(text):
        raise InvalidInputError("Informe o texto da marca d'água.")
    out = pdf_edit.add_watermark(
        data,
        raw_str(text),
        font_size=p_float(p.get("font_size"), 48, "tamanho da fonte"),
        opacity=p_float(p.get("opacity"), 0.3, "opacidade"),
        angle=p_float(p.get("angle"), 45, "ângulo"),
        color=p_str(p.get("color"), "#888888"),
        spec=p_str(p.get("pages"), None),
    )
    return _single_pdf(name, "marca_dagua", out)


def _pdf_page_numbers(files: Files, p: Params):
    name, data = files[0]
    out = pdf_edit.add_page_numbers(
        data,
        position=p_str(p.get("position"), "bottom-center"),
        start=p_int(p.get("start"), 1, "início"),
        fmt=p_str(p.get("fmt"), "{n}"),
        font_size=p_float(p.get("font_size"), 12, "tamanho da fonte"),
        spec=p_str(p.get("pages"), None),
    )
    return _single_pdf(name, "numerado", out)


def _pdf_to_images(files: Files, p: Params):
    name, data = files[0]
    stem = safe_stem(name)
    imgs = pdf_convert.pdf_to_images(
        data,
        fmt=p_str(p.get("fmt"), "png"),
        dpi=p_int(p.get("dpi"), 150, "DPI"),
        spec=p_str(p.get("pages"), None),
        password=raw_str(p.get("password")),
    )
    return _outputs([(f"{stem}_{n}", d) for n, d in imgs], f"{stem}_imagens.zip")


def _pdf_to_text(files: Files, p: Params):
    name, data = files[0]
    text = pdf_convert.pdf_to_text(data, raw_str(p.get("password")))
    return FileResult(f"{safe_stem(name)}.txt", text.encode("utf-8"), TEXT_MIME)


def _pdf_to_docx(files: Files, p: Params):
    name, data = files[0]
    return FileResult(f"{safe_stem(name)}.docx", pdf_to_docx(data), DOCX_MIME)


def _pdf_info(files: Files, p: Params):
    return InfoResult(pdf_organize.get_info(files[0][1], raw_str(p.get("password"))))


def _images_to_pdf(files: Files, p: Params):
    out = pdf_convert.images_to_pdf(
        [d for _, d in files],
        page_size=p_str(p.get("page_size"), "fit"),
        margin=p_int(p.get("margin"), 0, "margem"),
    )
    stem = safe_stem(files[0][0]) if len(files) == 1 else "imagens"
    return FileResult(f"{stem}.pdf", out, PDF_MIME)


def _image_batch(files: Files, zip_name: str, suffix: str, ext_fn, op) -> FileResult:
    outs = []
    used: set[str] = set()
    for name, data in files:
        result = op(data)
        fname = unique_name(f"{safe_stem(name)}{suffix}.{ext_fn(name, data)}", used)
        outs.append((fname, result))
    return _outputs(outs, zip_name)


def _image_convert(files: Files, p: Params):
    fmt = (p_str(p.get("target_fmt"), "png") or "png").lower().lstrip(".")
    q = p_int(p.get("quality"), 90, "qualidade")
    ext = "jpg" if fmt == "jpeg" else fmt
    return _image_batch(
        files, "imagens_convertidas.zip", "", lambda n, d: ext,
        lambda d: image_tools.convert_image(d, fmt, q),
    )  # fmt: skip


def _image_resize(files: Files, p: Params):
    w, h = p_int(p.get("width"), None, "largura"), p_int(p.get("height"), None, "altura")
    pct = p_float(p.get("percent"), None, "porcentagem")
    keep = p_bool(p.get("keep_aspect"), True)
    return _image_batch(
        files, "imagens_redimensionadas.zip", "_redimensionado", _image_ext,
        lambda d: image_tools.resize_image(d, w, h, pct, keep),
    )  # fmt: skip


def _image_compress(files: Files, p: Params):
    q = p_int(p.get("quality"), 70, "qualidade")
    return _image_batch(
        files, "imagens_comprimidas.zip", "_comprimido", _image_ext,
        lambda d: image_tools.compress_image(d, q),
    )  # fmt: skip


def _image_rotate(files: Files, p: Params):
    ang = p_float(p.get("angle"), 90, "ângulo")
    return _image_batch(
        files, "imagens_giradas.zip", "_girado", _image_ext,
        lambda d: image_tools.rotate_image(d, ang),
    )  # fmt: skip


def _office_to_pdf(files: Files, p: Params):
    outs = []
    used: set[str] = set()
    for name, data in files:
        outs.append((unique_name(f"{safe_stem(name)}.pdf", used), office_to_pdf(data, name)))
    return _outputs(outs, "documentos_pdf.zip")


# id -> (handler, aceita vários arquivos, precisa de LibreOffice)
_TOOLS: dict[str, tuple[Handler, bool, bool]] = {
    "pdf-merge": (_pdf_merge, True, False),
    "pdf-split": (_pdf_split, False, False),
    "pdf-extract": (_pdf_extract, False, False),
    "pdf-delete": (_pdf_delete, False, False),
    "pdf-rotate": (_pdf_rotate, False, False),
    "pdf-reorder": (_pdf_reorder, False, False),
    "pdf-compress": (_pdf_compress, False, False),
    "pdf-repair": (_pdf_repair, False, False),
    "pdf-watermark": (_pdf_watermark, False, False),
    "pdf-page-numbers": (_pdf_page_numbers, False, False),
    "pdf-protect": (_pdf_protect, False, False),
    "pdf-unlock": (_pdf_unlock, False, False),
    "pdf-info": (_pdf_info, False, False),
    "pdf-to-images": (_pdf_to_images, False, False),
    "pdf-to-text": (_pdf_to_text, False, False),
    "pdf-to-docx": (_pdf_to_docx, False, True),
    "images-to-pdf": (_images_to_pdf, True, False),
    "office-to-pdf": (_office_to_pdf, True, True),
    "image-convert": (_image_convert, True, False),
    "image-resize": (_image_resize, True, False),
    "image-compress": (_image_compress, True, False),
    "image-rotate": (_image_rotate, True, False),
}


def tool_ids() -> list[str]:
    return list(_TOOLS)


def run_tool(
    tool_id: str, files: Files, params: dict[str, object] | None = None
) -> FileResult | InfoResult:
    """Executa a ferramenta ``tool_id`` do catálogo. Só levanta ``LivreConvertError``."""
    entry = _TOOLS.get(tool_id)
    if entry is None:
        raise InvalidInputError(f"Ferramenta desconhecida: {tool_id!r}.")
    handler, multiple, needs_office = entry
    if needs_office:
        require_libreoffice()
    files = list(files or [])
    validate_files(files)
    if not multiple and len(files) > 1:
        raise InvalidInputError("Esta ferramenta aceita um arquivo por vez.")
    try:
        return handler(files, dict(params or {}))
    except LivreConvertError:
        raise
    except Exception as exc:
        log.exception("Erro não tratado em %s", tool_id)
        raise InternalToolError("Erro interno ao processar o arquivo.") from exc
