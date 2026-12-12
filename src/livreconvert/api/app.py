"""API HTTP do LivreConvert (FastAPI). Nada é gravado em disco; tudo é processado em memória."""

# ruff: noqa: B008  (File()/Form() como padrão é o idioma do FastAPI)

from __future__ import annotations

import logging
import os
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import __version__
from ..core.errors import DependencyMissingError, InvalidInputError, LivreConvertError
from ..service import (  # noqa: F401  (re-exportados: testes e outros módulos importam daqui)
    DOCX_MIME,
    PDF_MIME,
    ZIP_MIME,
    FileResult,
    InfoResult,
    PayloadTooLargeError,
    _blank,
    _ext,
    _image_ext,
    make_zip,
    max_bytes,
    max_files,
    mime_for,
    p_bool,
    p_float,
    p_int,
    p_str,
    run_tool,
    safe_stem,
    too_large_msg,
)
from ..tools import image_tools, pdf_convert, pdf_edit, pdf_optimize, pdf_organize, pdf_security  # noqa: F401
from ..tools.office import libreoffice_available, office_to_pdf, pdf_to_docx  # noqa: F401
from .catalog import build_catalog

log = logging.getLogger("livreconvert")

STATIC_DIR = Path(__file__).resolve().parent / "static"
_SLACK = 1024 * 1024  # sobra para o overhead do multipart no teste de Content-Length

CSP = (
    "default-src 'self'; img-src 'self' blob: data:; style-src 'self'; script-src 'self'; "
    "connect-src 'self'; object-src 'none'; frame-ancestors 'none'"
)
_too_large_msg = too_large_msg
_mime_for = mime_for


def _require_libreoffice() -> None:
    # checagem na camada HTTP (antes de ler o upload); run_tool repete a checagem
    if not libreoffice_available():
        raise DependencyMissingError(
            "Esta conversão precisa do LibreOffice, que não está instalado no servidor."
        )


# ---------- helpers de nomes e respostas ----------


def content_disposition(filename: str) -> str:
    base, ext = os.path.splitext(filename)
    ascii_base = _ascii(base)
    if not re.search(r"[A-Za-z0-9]", ascii_base):  # nome 100% não-ASCII: fallback legível
        ascii_base = "arquivo"
    ascii_name = ascii_base + _ascii(ext)
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename, safe='')}"


def _ascii(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9._-]", "_", text)


def file_response(data: bytes, filename: str, media_type: str) -> Response:
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": content_disposition(filename)},
    )


def _respond(result: FileResult | InfoResult) -> Response:
    if isinstance(result, InfoResult):
        return JSONResponse(result.info)
    return file_response(result.data, result.filename, result.media_type)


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


def _run(tool_id: str, files: list[UploadFile], needs_office: bool = False, **params) -> Response:
    if needs_office:
        _require_libreoffice()
    return _respond(run_tool(tool_id, read_uploads(files), params))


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
        return _run("pdf-merge", files)

    @app.post("/api/pdf/split")
    def pdf_split(
        file: UploadFile = File(...),
        mode: str | None = Form(None),
        ranges: str | None = Form(None),
    ):
        return _run("pdf-split", [file], mode=mode, ranges=ranges)

    @app.post("/api/pdf/extract")
    def pdf_extract(file: UploadFile = File(...), pages: str | None = Form(None)):
        return _run("pdf-extract", [file], pages=pages)

    @app.post("/api/pdf/delete")
    def pdf_delete(file: UploadFile = File(...), pages: str | None = Form(None)):
        return _run("pdf-delete", [file], pages=pages)

    @app.post("/api/pdf/rotate")
    def pdf_rotate(
        file: UploadFile = File(...),
        angle: str | None = Form(None),
        pages: str | None = Form(None),
    ):
        return _run("pdf-rotate", [file], angle=angle, pages=pages)

    @app.post("/api/pdf/reorder")
    def pdf_reorder(file: UploadFile = File(...), order: str | None = Form(None)):
        return _run("pdf-reorder", [file], order=order)

    @app.post("/api/pdf/compress")
    def pdf_compress(file: UploadFile = File(...), level: str | None = Form(None)):
        return _run("pdf-compress", [file], level=level)

    @app.post("/api/pdf/repair")
    def pdf_repair(file: UploadFile = File(...)):
        return _run("pdf-repair", [file])

    @app.post("/api/pdf/protect")
    def pdf_protect(
        file: UploadFile = File(...),
        password: str | None = Form(None),
        allow_print: str | None = Form(None),
        allow_copy: str | None = Form(None),
    ):
        return _run(
            "pdf-protect", [file], password=password, allow_print=allow_print, allow_copy=allow_copy
        )

    @app.post("/api/pdf/unlock")
    def pdf_unlock(file: UploadFile = File(...), password: str | None = Form(None)):
        return _run("pdf-unlock", [file], password=password)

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
        return _run(
            "pdf-watermark", [file], text=text, font_size=font_size, opacity=opacity,
            angle=angle, color=color, pages=pages,
        )  # fmt: skip

    @app.post("/api/pdf/page-numbers")
    def pdf_page_numbers(
        file: UploadFile = File(...),
        position: str | None = Form(None),
        start: str | None = Form(None),
        fmt: str | None = Form(None),
        font_size: str | None = Form(None),
        pages: str | None = Form(None),
    ):
        return _run(
            "pdf-page-numbers", [file], position=position, start=start, fmt=fmt,
            font_size=font_size, pages=pages,
        )  # fmt: skip

    @app.post("/api/pdf/to-images")
    def pdf_to_images(
        file: UploadFile = File(...),
        fmt: str | None = Form(None),
        dpi: str | None = Form(None),
        pages: str | None = Form(None),
        password: str | None = Form(None),
    ):
        return _run("pdf-to-images", [file], fmt=fmt, dpi=dpi, pages=pages, password=password)

    @app.post("/api/pdf/to-text")
    def pdf_to_text(file: UploadFile = File(...), password: str | None = Form(None)):
        return _run("pdf-to-text", [file], password=password)

    @app.post("/api/pdf/to-docx")
    def pdf_to_docx_ep(file: UploadFile = File(...)):
        return _run("pdf-to-docx", [file], needs_office=True)

    @app.post("/api/pdf/info")
    def pdf_info(file: UploadFile = File(...), password: str | None = Form(None)):
        return _run("pdf-info", [file], password=password)

    # ----- imagens / office -----

    @app.post("/api/images/to-pdf")
    def images_to_pdf(
        files: list[UploadFile] = File(...),
        page_size: str | None = Form(None),
        margin: str | None = Form(None),
    ):
        return _run("images-to-pdf", files, page_size=page_size, margin=margin)

    @app.post("/api/image/convert")
    def image_convert(
        files: list[UploadFile] = File(...),
        target_fmt: str | None = Form(None),
        quality: str | None = Form(None),
    ):
        return _run("image-convert", files, target_fmt=target_fmt, quality=quality)

    @app.post("/api/image/resize")
    def image_resize(
        files: list[UploadFile] = File(...),
        width: str | None = Form(None),
        height: str | None = Form(None),
        percent: str | None = Form(None),
        keep_aspect: str | None = Form(None),
    ):
        return _run(
            "image-resize", files, width=width, height=height, percent=percent,
            keep_aspect=keep_aspect,
        )  # fmt: skip

    @app.post("/api/image/compress")
    def image_compress(files: list[UploadFile] = File(...), quality: str | None = Form(None)):
        return _run("image-compress", files, quality=quality)

    @app.post("/api/image/rotate")
    def image_rotate(files: list[UploadFile] = File(...), angle: str | None = Form(None)):
        return _run("image-rotate", files, angle=angle)

    @app.post("/api/office/to-pdf")
    def office_to_pdf_ep(files: list[UploadFile] = File(...)):
        return _run("office-to-pdf", files, needs_office=True)

    # estático por último (mount em "/" não pode sombrear as rotas da API)
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


app = create_app()
