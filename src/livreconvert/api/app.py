"""API HTTP do LivreConvert (FastAPI). Nada é gravado em disco; tudo é processado em memória."""

# ruff: noqa: B008  (File()/Form() como padrão é o idioma do FastAPI)

from __future__ import annotations

import io
import logging
import os
import re
import unicodedata
import zipfile
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import __version__
from ..core.errors import DependencyMissingError, InvalidInputError, LivreConvertError
from ..tools import image_tools, pdf_convert, pdf_edit, pdf_optimize, pdf_organize, pdf_security
from ..tools.office import libreoffice_available, office_to_pdf, pdf_to_docx
from .catalog import build_catalog

log = logging.getLogger("livreconvert")

STATIC_DIR = Path(__file__).resolve().parent / "static"
_SLACK = 1024 * 1024  # sobra para o overhead do multipart no teste de Content-Length
_MAX_STEM = 100  # limite do nome-base dos downloads (cabeçalho e caminhos do SO)

CSP = (
    "default-src 'self'; img-src 'self' blob: data:; style-src 'self'; script-src 'self'; "
    "connect-src 'self'; object-src 'none'; frame-ancestors 'none'"
)
PDF_MIME = "application/pdf"
ZIP_MIME = "application/zip"
_IMAGE_MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "bmp": "image/bmp",
    "gif": "image/gif",
    "tiff": "image/tiff",
}
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _require_libreoffice() -> None:
    if not libreoffice_available():
        raise DependencyMissingError(
            "Esta conversão precisa do LibreOffice, que não está instalado no servidor."
        )


class PayloadTooLargeError(LivreConvertError):
    http_status = 413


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


def _too_large_msg() -> str:
    mb = max_bytes() / (1024 * 1024)
    return f"Os arquivos enviados excedem o limite de {mb:g} MB."


# ---------- helpers de nomes e respostas ----------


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


def _ascii(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9._-]", "_", text)


def content_disposition(filename: str) -> str:
    base, ext = os.path.splitext(filename)
    ascii_base = _ascii(base)
    if not re.search(r"[A-Za-z0-9]", ascii_base):  # nome 100% não-ASCII: fallback legível
        ascii_base = "arquivo"
    ascii_name = ascii_base + _ascii(ext)
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename, safe='')}"


def file_response(data: bytes, filename: str, media_type: str) -> Response:
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": content_disposition(filename)},
    )


def _unique(name: str, used: set[str]) -> str:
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
            zf.writestr(_unique(name, used), data)
    return buf.getvalue()


def _mime_for(filename: str) -> str:
    ext = _ext(filename)
    if ext == "pdf":
        return PDF_MIME
    return _IMAGE_MIME.get(ext, "application/octet-stream")


def outputs_response(outputs: list[tuple[str, bytes]], zip_name: str) -> Response:
    """1 saída -> o arquivo; várias -> zip."""
    if len(outputs) == 1:
        name, data = outputs[0]
        return file_response(data, name, _mime_for(name))
    return file_response(make_zip(outputs), zip_name, ZIP_MIME)


# ---------- leitura de uploads e parâmetros ----------


def read_uploads(files: list[UploadFile]) -> list[tuple[str, bytes]]:
    if not files:
        raise InvalidInputError("Nenhum arquivo enviado.")
    if len(files) > max_files():
        raise PayloadTooLargeError(f"Máximo de {max_files()} arquivos por envio.")
    limit = max_bytes()
    total = 0
    out: list[tuple[str, bytes]] = []
    for f in files:
        chunk = f.file.read(limit - total + 1)
        total += len(chunk)
        if total > limit:
            raise PayloadTooLargeError(_too_large_msg())
        if not chunk:
            raise InvalidInputError(f"O arquivo '{safe_stem(f.filename)}' está vazio.")
        out.append((f.filename or "arquivo", chunk))
    return out


def read_one(file: UploadFile) -> tuple[str, bytes]:
    return read_uploads([file])[0]


def _blank(v: str | None) -> bool:
    return v is None or v.strip() == ""


def p_str(v: str | None, default: str | None = "") -> str | None:
    return default if _blank(v) else v


def p_int(v: str | None, default: int | None, label: str) -> int | None:
    if _blank(v):
        return default
    try:
        return int(float(v))  # type: ignore[arg-type]
    except (ValueError, OverflowError):  # "abc"/"nan"; "inf"/"1e999"
        raise InvalidInputError(f"Valor inválido para {label}: {v!r}.") from None


def p_float(v: str | None, default: float | None, label: str) -> float | None:
    if _blank(v):
        return default
    try:
        return float(v)  # type: ignore[arg-type]
    except ValueError:
        raise InvalidInputError(f"Valor inválido para {label}: {v!r}.") from None


def p_bool(v: str | None, default: bool) -> bool:
    if _blank(v):
        return default
    s = v.strip().lower()  # type: ignore[union-attr]
    if s in ("true", "1", "on", "yes", "sim"):
        return True
    if s in ("false", "0", "off", "no", "não", "nao"):
        return False
    raise InvalidInputError(f"Valor inválido (esperado verdadeiro/falso): {v!r}.")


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


# ---------- app ----------


def create_app() -> FastAPI:
    app = FastAPI(title="LivreConvert", version=__version__, docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        response: Response
        cl = request.headers.get("content-length")
        if request.method == "POST" and cl and cl.isdigit() and int(cl) > max_bytes() + _SLACK:
            response = JSONResponse({"error": _too_large_msg()}, status_code=413)
        else:
            try:
                response = await call_next(request)
            except Exception:
                log.exception("Erro não tratado em %s", request.url.path)
                response = JSONResponse(
                    {"error": "Erro interno ao processar o arquivo."}, status_code=500
                )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = CSP
        return response

    @app.exception_handler(LivreConvertError)
    async def _lc_error(_: Request, exc: LivreConvertError):
        return JSONResponse({"error": str(exc)}, status_code=exc.http_status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        locs = {str(p) for e in exc.errors() for p in e.get("loc", ())}
        if locs & {"file", "files"}:
            msg = "Nenhum arquivo enviado. Selecione o arquivo e tente novamente."
        else:
            msg = "Requisição inválida: verifique os campos enviados."
        return JSONResponse({"error": msg}, status_code=400)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        msgs = {404: "Recurso não encontrado.", 405: "Método não permitido."}
        return JSONResponse(
            {"error": msgs.get(exc.status_code, str(exc.detail))}, status_code=exc.status_code
        )

    # ----- meta -----

    @app.get("/api/health")
    def health():
        return {"status": "ok", "version": __version__, "libreoffice": libreoffice_available()}

    @app.get("/api/tools")
    def tools():
        return build_catalog()

    # ----- PDF -----

    @app.post("/api/pdf/merge")
    def pdf_merge(files: list[UploadFile] = File(...)):
        data = [d for _, d in read_uploads(files)]
        return file_response(pdf_organize.merge_pdfs(data), "merged.pdf", PDF_MIME)

    @app.post("/api/pdf/split")
    def pdf_split(
        file: UploadFile = File(...),
        mode: str | None = Form(None),
        ranges: str | None = Form(None),
    ):
        name, data = read_one(file)
        stem = safe_stem(name)
        mode = p_str(mode, "each")
        parts = pdf_organize.split_pdf(data, mode, p_str(ranges, None))
        outs = [(f"{stem}_{n}", d) for n, d in parts]
        return file_response(make_zip(outs), f"{stem}_paginas.zip", ZIP_MIME)

    def _single_pdf(name: str, suffix: str, data: bytes) -> Response:
        return file_response(data, f"{safe_stem(name)}_{suffix}.pdf", PDF_MIME)

    @app.post("/api/pdf/extract")
    def pdf_extract(file: UploadFile = File(...), pages: str | None = Form(None)):
        name, data = read_one(file)
        return _single_pdf(name, "extraido", pdf_organize.extract_pages(data, pages or ""))

    @app.post("/api/pdf/delete")
    def pdf_delete(file: UploadFile = File(...), pages: str | None = Form(None)):
        name, data = read_one(file)
        return _single_pdf(name, "sem_paginas", pdf_organize.delete_pages(data, pages or ""))

    @app.post("/api/pdf/rotate")
    def pdf_rotate(
        file: UploadFile = File(...),
        angle: str | None = Form(None),
        pages: str | None = Form(None),
    ):
        name, data = read_one(file)
        ang = p_int(angle, 90, "ângulo")
        return _single_pdf(name, "girado", pdf_organize.rotate_pdf(data, ang, p_str(pages, None)))

    @app.post("/api/pdf/reorder")
    def pdf_reorder(file: UploadFile = File(...), order: str | None = Form(None)):
        name, data = read_one(file)
        return _single_pdf(name, "reordenado", pdf_organize.reorder_pages(data, order or ""))

    @app.post("/api/pdf/compress")
    def pdf_compress(file: UploadFile = File(...), level: str | None = Form(None)):
        name, data = read_one(file)
        out = pdf_optimize.compress_pdf(data, p_str(level, "medium"))
        return _single_pdf(name, "comprimido", out)

    @app.post("/api/pdf/repair")
    def pdf_repair(file: UploadFile = File(...)):
        name, data = read_one(file)
        return _single_pdf(name, "reparado", pdf_optimize.repair_pdf(data))

    @app.post("/api/pdf/protect")
    def pdf_protect(
        file: UploadFile = File(...),
        password: str | None = Form(None),
        allow_print: str | None = Form(None),
        allow_copy: str | None = Form(None),
    ):
        name, data = read_one(file)
        if _blank(password):
            raise InvalidInputError("Informe uma senha para proteger o PDF.")
        out = pdf_security.protect_pdf(
            data,
            password,  # type: ignore[arg-type]
            allow_print=p_bool(allow_print, True),
            allow_copy=p_bool(allow_copy, False),
        )
        return _single_pdf(name, "protegido", out)

    @app.post("/api/pdf/unlock")
    def pdf_unlock(file: UploadFile = File(...), password: str | None = Form(None)):
        name, data = read_one(file)
        return _single_pdf(name, "desbloqueado", pdf_security.unlock_pdf(data, password or ""))

    @app.post("/api/pdf/watermark")
    def pdf_watermark(
        file: UploadFile = File(...),
        text: str | None = Form(None),
        font_size: str | None = Form(None),
        opacity: str | None = Form(None),
        angle: str | None = Form(None),
        color: str | None = Form(None),
        pages: str | None = Form(None),
    ):
        name, data = read_one(file)
        if _blank(text):
            raise InvalidInputError("Informe o texto da marca d'água.")
        out = pdf_edit.add_watermark(
            data,
            text,  # type: ignore[arg-type]
            font_size=p_float(font_size, 48, "tamanho da fonte"),
            opacity=p_float(opacity, 0.3, "opacidade"),
            angle=p_float(angle, 45, "ângulo"),
            color=p_str(color, "#888888"),
            spec=p_str(pages, None),
        )
        return _single_pdf(name, "marca_dagua", out)

    @app.post("/api/pdf/page-numbers")
    def pdf_page_numbers(
        file: UploadFile = File(...),
        position: str | None = Form(None),
        start: str | None = Form(None),
        fmt: str | None = Form(None),
        font_size: str | None = Form(None),
        pages: str | None = Form(None),
    ):
        name, data = read_one(file)
        out = pdf_edit.add_page_numbers(
            data,
            position=p_str(position, "bottom-center"),
            start=p_int(start, 1, "início"),
            fmt=p_str(fmt, "{n}"),
            font_size=p_float(font_size, 12, "tamanho da fonte"),
            spec=p_str(pages, None),
        )
        return _single_pdf(name, "numerado", out)

    @app.post("/api/pdf/to-images")
    def pdf_to_images(
        file: UploadFile = File(...),
        fmt: str | None = Form(None),
        dpi: str | None = Form(None),
        pages: str | None = Form(None),
        password: str | None = Form(None),
    ):
        name, data = read_one(file)
        stem = safe_stem(name)
        imgs = pdf_convert.pdf_to_images(
            data,
            fmt=p_str(fmt, "png"),
            dpi=p_int(dpi, 150, "DPI"),
            spec=p_str(pages, None),
            password=password or "",
        )
        return outputs_response([(f"{stem}_{n}", d) for n, d in imgs], f"{stem}_imagens.zip")

    @app.post("/api/pdf/to-text")
    def pdf_to_text(file: UploadFile = File(...), password: str | None = Form(None)):
        name, data = read_one(file)
        text = pdf_convert.pdf_to_text(data, password or "")
        return file_response(
            text.encode("utf-8"), f"{safe_stem(name)}.txt", "text/plain; charset=utf-8"
        )

    @app.post("/api/pdf/to-docx")
    def pdf_to_docx_ep(file: UploadFile = File(...)):
        _require_libreoffice()
        name, data = read_one(file)
        return file_response(pdf_to_docx(data), f"{safe_stem(name)}.docx", DOCX_MIME)

    @app.post("/api/pdf/info")
    def pdf_info(file: UploadFile = File(...), password: str | None = Form(None)):
        _, data = read_one(file)
        return JSONResponse(pdf_organize.get_info(data, password or ""))

    # ----- imagens / office -----

    @app.post("/api/images/to-pdf")
    def images_to_pdf(
        files: list[UploadFile] = File(...),
        page_size: str | None = Form(None),
        margin: str | None = Form(None),
    ):
        ups = read_uploads(files)
        out = pdf_convert.images_to_pdf(
            [d for _, d in ups],
            page_size=p_str(page_size, "fit"),
            margin=p_int(margin, 0, "margem"),
        )
        stem = safe_stem(ups[0][0]) if len(ups) == 1 else "imagens"
        return file_response(out, f"{stem}.pdf", PDF_MIME)

    def _image_batch(files, zip_name, suffix, ext_fn, op) -> Response:
        outs = []
        used: set[str] = set()
        for name, data in read_uploads(files):
            result = op(data)
            fname = _unique(f"{safe_stem(name)}{suffix}.{ext_fn(name, data)}", used)
            outs.append((fname, result))
        return outputs_response(outs, zip_name)

    @app.post("/api/image/convert")
    def image_convert(
        files: list[UploadFile] = File(...),
        target_fmt: str | None = Form(None),
        quality: str | None = Form(None),
    ):
        fmt = (p_str(target_fmt, "png") or "png").lower().lstrip(".")
        q = p_int(quality, 90, "qualidade")
        ext = "jpg" if fmt == "jpeg" else fmt
        return _image_batch(
            files, "imagens_convertidas.zip", "", lambda n, d: ext,
            lambda d: image_tools.convert_image(d, fmt, q),
        )  # fmt: skip

    @app.post("/api/image/resize")
    def image_resize(
        files: list[UploadFile] = File(...),
        width: str | None = Form(None),
        height: str | None = Form(None),
        percent: str | None = Form(None),
        keep_aspect: str | None = Form(None),
    ):
        w, h = p_int(width, None, "largura"), p_int(height, None, "altura")
        pct, keep = p_float(percent, None, "porcentagem"), p_bool(keep_aspect, True)
        return _image_batch(
            files, "imagens_redimensionadas.zip", "_redimensionado", _image_ext,
            lambda d: image_tools.resize_image(d, w, h, pct, keep),
        )  # fmt: skip

    @app.post("/api/image/compress")
    def image_compress(files: list[UploadFile] = File(...), quality: str | None = Form(None)):
        q = p_int(quality, 70, "qualidade")
        return _image_batch(
            files, "imagens_comprimidas.zip", "_comprimido", _image_ext,
            lambda d: image_tools.compress_image(d, q),
        )  # fmt: skip

    @app.post("/api/image/rotate")
    def image_rotate(files: list[UploadFile] = File(...), angle: str | None = Form(None)):
        ang = p_float(angle, 90, "ângulo")
        return _image_batch(
            files, "imagens_giradas.zip", "_girado", _image_ext,
            lambda d: image_tools.rotate_image(d, ang),
        )  # fmt: skip

    @app.post("/api/office/to-pdf")
    def office_to_pdf_ep(files: list[UploadFile] = File(...)):
        _require_libreoffice()
        outs = []
        used: set[str] = set()
        for name, data in read_uploads(files):
            pdf = office_to_pdf(data, name)
            outs.append((_unique(f"{safe_stem(name)}.pdf", used), pdf))
        return outputs_response(outs, "documentos_pdf.zip")

    # estático por último (mount em "/" não pode sombrear as rotas da API)
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


app = create_app()
