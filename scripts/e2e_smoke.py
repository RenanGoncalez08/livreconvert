#!/usr/bin/env python
"""Teste E2E "de fumaça" do LivreConvert contra arquivos reais.

Roda TODOS os endpoints aplicáveis (via HTTP) para cada PDF/imagem informado, valida as saídas
(abre os arquivos gerados, confere páginas/dimensões/formato) e gera um relatório.

Uso:
    python scripts/e2e_smoke.py --spawn --list arquivos.txt
    python scripts/e2e_smoke.py --url http://127.0.0.1:PORT --dir ~/Documentos --out relatorio

PRIVACIDADE: os arquivos de entrada são só lidos (nunca copiados/alterados). Os relatórios citam
nomes de arquivo; por isso `--out` fica fora do git (`e2e-report/` está no .gitignore). Use
`--anonymize` para trocar os nomes por índices nos relatórios. O console só mostra índices.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import io
import json
import logging
import re
import socket
import statistics
import sys
import threading
import time
import warnings
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

logging.getLogger("pypdf").setLevel(logging.CRITICAL)  # avisos de PDFs reais poluem o console

PASS, EXPECTED, FAIL = "PASS", "EXPECTED_ERROR", "FAIL"
PDF_EXT = {".pdf"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
REQUEST_TIMEOUT = 120.0
PASSWORD = "teste123"
FORMATS = {"png": "PNG", "jpg": "JPEG", "webp": "WEBP", "bmp": "BMP", "gif": "GIF", "tiff": "TIFF"}
MAX_PIXELS = 50_000_000  # limite das ferramentas (bugs 002/003/005)

# ---------------------------------------------------------------- helpers puros (testados)

_LEAK = re.compile(
    r"0x[0-9a-f]{6,}|Traceback|pikepdf|pypdf|pypdfium|PIL\.|<_io|<class|\bNoneType\b|\bValueError\b",
    re.IGNORECASE,
)
_PT = re.compile(
    r"\b(não|nao|arquivo|pdf|página|paginas|páginas|senha|imagem|inválid\w*|invalid\w*|limite|"
    r"formato|corrompid\w*|protegid\w*|precisa|informe|envie|erro|documento|intervalo|ângulo|"
    r"valor|libreoffice|excedem|vazio|apagar|ordem|grande|suportad\w*)\b",
    re.IGNORECASE,
)
_LIMIT = re.compile(r"mpx|limite|grande|excede|muito", re.IGNORECASE)


def kind_of(path: str) -> str | None:
    ext = Path(path).suffix.lower()
    if ext in PDF_EXT:
        return "pdf"
    if ext in IMG_EXT:
        return "image"
    return None


def load_paths(list_file: str | None, dirs: list[str] | None) -> list[str]:
    """Lê o arquivo de lista (um caminho por linha, UTF-8 com/sem BOM) e/ou varre pastas."""
    out: list[str] = []
    if list_file:
        for line in Path(list_file).read_text(encoding="utf-8-sig").splitlines():
            line = line.strip().strip('"')
            if line:
                out.append(line)
    for d in dirs or []:
        for p in sorted(Path(d).rglob("*")):
            if p.is_file() and kind_of(str(p)):
                out.append(str(p))
    seen: set[str] = set()
    uniq = []
    for p in out:
        if p.lower() not in seen and kind_of(p):
            seen.add(p.lower())
            uniq.append(p)
    return uniq


def percentile_p50(values: list[float]) -> float:
    return statistics.median(values) if values else 0.0


def looks_leaky(msg: str) -> bool:
    """A mensagem de erro vaza detalhes internos de biblioteca?"""
    return bool(_LEAK.search(msg or ""))


def looks_portuguese(msg: str) -> bool:
    return bool(msg) and bool(_PT.search(msg)) and not looks_leaky(msg)


def classify_error(
    status: int, msg: str, *, locked=False, broken=False, huge=False
) -> tuple[str, str]:
    """Classifica uma resposta 4xx/5xx. Devolve (PASS|EXPECTED_ERROR|FAIL, observação)."""
    if status >= 500:
        return FAIL, f"HTTP {status}: {msg[:120]}"
    if looks_leaky(msg):
        return FAIL, f"mensagem vaza detalhe interno: {msg[:120]}"
    if not looks_portuguese(msg):
        return FAIL, f"mensagem sem sentido em pt-BR: {msg[:120]}"
    if locked and status == 401:
        return EXPECTED, "PDF protegido"
    if broken and status in (400, 401):
        return EXPECTED, "arquivo inválido/corrompido"
    if status in (400, 413) and (huge or _LIMIT.search(msg)):
        return EXPECTED, "acima do limite suportado"
    return FAIL, f"HTTP {status} em arquivo válido: {msg[:120]}"


def dims_candidates(w: int, h: int, orientation: int = 1) -> set[tuple[int, int]]:
    """Tamanhos aceitáveis (com ou sem aplicar a orientação EXIF 5-8, que troca w/h)."""
    base = {(w, h)}
    if orientation in (5, 6, 7, 8):
        base.add((h, w))
    return base


def close_to(a: float, b: float, tol: float = 2.0) -> bool:
    return abs(a - b) <= tol


def summarize(results: list[dict]) -> list[dict]:
    by: dict[str, list[dict]] = {}
    for r in results:
        by.setdefault(r["endpoint"], []).append(r)
    rows = []
    for ep in sorted(by):
        rs = by[ep]
        times = [r["secs"] for r in rs]
        rows.append(
            {
                "endpoint": ep,
                "total": len(rs),
                "pass": sum(r["status"] == PASS for r in rs),
                "expected": sum(r["status"] == EXPECTED for r in rs),
                "fail": sum(r["status"] == FAIL for r in rs),
                "p50": round(percentile_p50(times), 3),
                "max": round(max(times), 3) if times else 0.0,
            }
        )
    return rows


def format_table(rows: list[dict]) -> str:
    head = f"{'endpoint':<34}{'total':>6}{'pass':>6}{'exp':>5}{'fail':>6}{'p50(s)':>9}{'max(s)':>9}"
    lines = [head, "-" * len(head)]
    for r in rows:
        lines.append(
            f"{r['endpoint']:<34}{r['total']:>6}{r['pass']:>6}{r['expected']:>5}{r['fail']:>6}"
            f"{r['p50']:>9.2f}{r['max']:>9.2f}"
        )
    return "\n".join(lines)


def markdown_report(results: list[dict], rows: list[dict], meta: dict, anonymize: bool) -> str:
    L = ["# Relatório E2E LivreConvert", ""]
    for k, v in meta.items():
        L.append(f"- **{k}**: {v}")
    L += [
        "",
        "## Resumo por endpoint",
        "",
        "| endpoint | total | pass | expected | fail | p50 s | max s |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        L.append(
            f"| {r['endpoint']} | {r['total']} | {r['pass']} | {r['expected']} | {r['fail']} "
            f"| {r['p50']} | {r['max']} |"
        )

    def who(r):
        return f"#{r['file_index']}" if anonymize else f"#{r['file_index']} {r['file']}"

    fails = [r for r in results if r["status"] == FAIL]
    L += ["", f"## FAIL ({len(fails)})", ""]
    for r in fails:
        L.append(f"- `{r['endpoint']}` {who(r)} — HTTP {r['http']} — {r['note']}")
    slow = sorted(results, key=lambda r: -r["secs"])[:15]
    L += ["", "## Mais lentos", ""]
    for r in slow:
        L.append(
            f"- `{r['endpoint']}` {who(r)} — {r['secs']:.2f}s — in {r['in_bytes']} B → out {r['out_bytes']} B"
        )
    exp = [r for r in results if r["status"] == EXPECTED]
    L += ["", f"## EXPECTED_ERROR ({len(exp)})", ""]
    for r in exp:
        L.append(f"- `{r['endpoint']}` {who(r)} — HTTP {r['http']} — {r['note']}")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- validação de saídas


# pikepdf.open concorrente (principalmente com senha) corre em condição de corrida (bug 012):
# o validador do cliente serializa TODAS as aberturas para não gerar falsos FAIL.
_PW_LOCK = threading.Lock()


def pdf_pages(data: bytes, password: str = "") -> int:
    import pikepdf

    with _PW_LOCK:
        pdf = pikepdf.open(io.BytesIO(data), password=password)
    with pdf:
        return len(pdf.pages)


def pdf_rotation(data: bytes, index: int = 0) -> int | None:
    try:
        from pypdf import PdfReader

        r = PdfReader(io.BytesIO(data))
        return int(r.pages[index].rotation) % 360
    except Exception:  # noqa: BLE001 - validação auxiliar, entrada pode ser exótica
        return None


def open_image(data: bytes):
    """Abre e decodifica a imagem; devolve (formato, (w,h), orientação EXIF)."""
    from PIL import Image

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with Image.open(io.BytesIO(data)) as im:
            fmt, size = im.format, im.size
            try:
                orient = int(im.getexif().get(0x0112, 1))
            except Exception:  # noqa: BLE001
                orient = 1
            im.load()
    return fmt, size, orient


def zip_entries(data: bytes) -> list[tuple[str, bytes]]:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        bad = zf.testzip()
        if bad:
            raise ValueError(f"zip corrompido em {bad}")
        return [(n, zf.read(n)) for n in zf.namelist()]


# ---------------------------------------------------------------- runner


@dataclass
class Result:
    endpoint: str
    file: str
    file_index: int
    status: str
    http: int
    secs: float
    in_bytes: int
    out_bytes: int
    note: str = ""


@dataclass
class Ctx:
    path: str
    index: int
    locked: bool = False
    broken: bool = False
    huge: bool = False
    pages: int = 0
    extra: dict = field(default_factory=dict)


class Runner:
    def __init__(self, sup: Server, lo_available: bool, sink: list, lock: threading.Lock):
        import httpx

        self.httpx = httpx
        self.sup = sup
        self.client = httpx.Client(base_url=sup.url, timeout=httpx.Timeout(REQUEST_TIMEOUT))
        self.lo = lo_available
        self.sink, self.lock = sink, lock

    def close(self):
        self.client.close()

    def record(self, ctx: Ctx, endpoint, status, http, secs, in_b, out_b, note=""):
        res = Result(
            endpoint,
            Path(ctx.path).name,
            ctx.index,
            status,
            http,
            round(secs, 3),
            in_b,
            out_b,
            note,
        )
        with self.lock:
            self.sink.append(asdict(res))

    def case(
        self,
        ctx: Ctx,
        endpoint: str,
        *,
        files,
        data=None,
        validate=None,
        expect_status=None,
        in_bytes=0,
        label=None,
    ):
        """Faz o POST, classifica e registra. Devolve a resposta (ou None se deu exceção)."""
        label = label or endpoint
        if self.sup.aborted:
            return None
        up = [(f, (n, b, "application/octet-stream")) for f, n, b in files]
        t0 = time.perf_counter()
        try:
            resp = self.client.post(endpoint, files=up, data=data or {})
        except self.httpx.TimeoutException:
            self.record(
                ctx, label, FAIL, 0, time.perf_counter() - t0, in_bytes, 0, "timeout > 120s"
            )
            return None
        except Exception as exc:  # noqa: BLE001
            self.record(
                ctx,
                label,
                FAIL,
                0,
                time.perf_counter() - t0,
                in_bytes,
                0,
                f"servidor caiu/recusou conexão ({type(exc).__name__})",
            )
            self.sup.recover()
            return None
        secs = time.perf_counter() - t0
        out_b = len(resp.content)
        if secs > REQUEST_TIMEOUT:
            self.record(ctx, label, FAIL, resp.status_code, secs, in_bytes, out_b, "demorou > 120s")
            return resp
        if expect_status is not None:
            ok = resp.status_code == expect_status
            self.record(
                ctx,
                label,
                PASS if ok else FAIL,
                resp.status_code,
                secs,
                in_bytes,
                out_b,
                "" if ok else f"esperado {expect_status}",
            )
            return resp
        if resp.status_code < 300:
            err = None
            if validate:
                try:
                    err = validate(resp)
                except Exception as exc:  # noqa: BLE001
                    err = f"saída inválida ({type(exc).__name__}: {str(exc)[:80]})"
            self.record(
                ctx,
                label,
                FAIL if err else PASS,
                resp.status_code,
                secs,
                in_bytes,
                out_b,
                err or "",
            )
            return resp
        try:
            msg = str(resp.json().get("error", ""))
        except Exception:  # noqa: BLE001
            msg = ""
        if (
            resp.status_code == 501
            and "libreoffice" in endpoint.lower() + msg.lower()
            and not self.lo
        ):
            self.record(ctx, label, EXPECTED, 501, secs, in_bytes, out_b, "LibreOffice ausente")
            return resp
        status, note = classify_error(
            resp.status_code, msg, locked=ctx.locked, broken=ctx.broken, huge=ctx.huge
        )
        self.record(ctx, label, status, resp.status_code, secs, in_bytes, out_b, note)
        return resp


# ---------------------------------------------------------------- PDFs


def run_pdf(r: Runner, ctx: Ctx, data: bytes, profiles: dict, plock: threading.Lock) -> None:
    name = Path(ctx.path).name
    n_in = len(data)
    F = [("file", name, data)]

    def post(ep, form=None, validate=None, label=None, expect_status=None, files=None):
        return r.case(
            ctx,
            ep,
            files=files or F,
            data=form,
            validate=validate,
            label=label,
            in_bytes=n_in,
            expect_status=expect_status,
        )

    # info -> descobre páginas / protegido / inválido
    def v_info(resp):
        j = resp.json()
        if not isinstance(j.get("pages"), int) or j["pages"] < 1:
            return "info sem número de páginas"
        ctx.pages = j["pages"]
        return None

    resp = post("/api/pdf/info", validate=v_info)
    if resp is not None and resp.status_code == 401:
        ctx.locked = True
    elif resp is not None and resp.status_code >= 400:
        ctx.broken = True
    with plock:
        profiles[ctx.path] = {
            "pages": ctx.pages,
            "locked": ctx.locked,
            "broken": ctx.broken,
            "data_len": n_in,
            "index": ctx.index,
        }

    if ctx.locked:
        post("/api/pdf/info", {"password": "senha-errada"}, label="/api/pdf/info [senha errada]")
        for ep, form in (
            ("/api/pdf/to-text", None),
            ("/api/pdf/extract", {"pages": "1"}),
            ("/api/pdf/compress", {"level": "medium"}),
            ("/api/pdf/rotate", {"angle": "90"}),
        ):
            post(ep, form)
        post(
            "/api/pdf/unlock",
            {"password": "senha-errada"},
            expect_status=401,
            label="/api/pdf/unlock [senha errada]",
        )
        return
    if ctx.broken or ctx.pages < 1:

        def v_open(resp):
            pdf_pages(resp.content)

        post("/api/pdf/repair", validate=v_open)
        return

    n = ctx.pages
    rot0 = pdf_rotation(data, 0)

    def pages_eq(expected):
        def v(resp):
            got = pdf_pages(resp.content)
            return None if got == expected else f"páginas {got} != esperado {expected}"

        return v

    # compress
    for level in ("low", "medium", "high"):

        def v_comp(resp, level=level):
            got = pdf_pages(resp.content)
            if got != n:
                return f"páginas {got} != {n}"
            if len(resp.content) > n_in:
                return f"saída maior que a entrada ({len(resp.content)} > {n_in})"

        post("/api/pdf/compress", {"level": level}, v_comp, label=f"/api/pdf/compress [{level}]")
    post("/api/pdf/repair", validate=pages_eq(n))

    # rotate
    def v_rot_all(resp):
        if pdf_pages(resp.content) != n:
            return "número de páginas mudou"
        got = pdf_rotation(resp.content, 0)
        if rot0 is not None and got is not None and got != (rot0 + 90) % 360:
            return f"/Rotate {got} != {(rot0 + 90) % 360}"

    post("/api/pdf/rotate", {"angle": "90"}, v_rot_all, label="/api/pdf/rotate [todas]")

    def v_rot_one(resp):
        if pdf_pages(resp.content) != n:
            return "número de páginas mudou"
        got = pdf_rotation(resp.content, 0)
        if rot0 is not None and got is not None and got != (rot0 + 90) % 360:
            return f"/Rotate {got} != {(rot0 + 90) % 360}"

    post(
        "/api/pdf/rotate", {"angle": "90", "pages": "1"}, v_rot_one, label="/api/pdf/rotate [pág 1]"
    )

    post("/api/pdf/extract", {"pages": "1"}, pages_eq(1))
    if n > 1:
        post("/api/pdf/delete", {"pages": "1"}, pages_eq(n - 1))
    post("/api/pdf/reorder", {"order": ",".join(str(i) for i in range(n, 0, -1))}, pages_eq(n))

    # split
    def v_split_each(resp):
        ents = zip_entries(resp.content)
        if len(ents) != n:
            return f"{len(ents)} arquivos != {n}"
        for nm, b in ents:
            if pdf_pages(b) != 1:
                return f"{nm}: não tem 1 página"

    if n <= 30:
        post("/api/pdf/split", {"mode": "each"}, v_split_each, label="/api/pdf/split [each]")
    if n >= 2:

        def v_split_rng(resp):
            ents = zip_entries(resp.content)
            counts = [pdf_pages(b) for _, b in sorted(ents)]
            if counts != [1, n - 1]:
                return f"contagens {counts} != [1, {n - 1}]"

        post(
            "/api/pdf/split",
            {"mode": "ranges", "ranges": "1-1,2-"},
            v_split_rng,
            label="/api/pdf/split [ranges]",
        )

    post("/api/pdf/watermark", {"text": "CONFIDENCIAL ção"}, pages_eq(n))
    post("/api/pdf/page-numbers", {"fmt": "{n}/{total}"}, pages_eq(n))

    # protect -> unlock (correta e errada)
    prot = {}

    def v_prot(resp):
        import pikepdf

        try:
            with _PW_LOCK:
                pikepdf.open(io.BytesIO(resp.content)).close()
            return "protegido abre sem senha"
        except pikepdf.PasswordError:
            pass
        got = pdf_pages(resp.content, PASSWORD)
        if got != n:
            return f"páginas {got} != {n}"
        prot["data"] = resp.content

    post("/api/pdf/protect", {"password": PASSWORD}, v_prot)
    if "data" in prot:
        pf = [("file", "protegido.pdf", prot["data"])]

        def v_unlock(resp):
            import pikepdf

            with _PW_LOCK:
                pdf = pikepdf.open(io.BytesIO(resp.content))
            with pdf:
                if pdf.is_encrypted:
                    return "continua criptografado"
                if len(pdf.pages) != n:
                    return "número de páginas mudou"

        r.case(
            ctx,
            "/api/pdf/unlock",
            files=pf,
            data={"password": PASSWORD},
            validate=v_unlock,
            in_bytes=len(prot["data"]),
            label="/api/pdf/unlock [senha certa]",
        )
        r.case(
            ctx,
            "/api/pdf/unlock",
            files=pf,
            data={"password": "errada"},
            expect_status=401,
            in_bytes=len(prot["data"]),
            label="/api/pdf/unlock [senha errada]",
        )

    # conversões
    def v_png(resp):
        fmt, _, _ = open_image(resp.content)
        return None if fmt == "PNG" else f"formato {fmt} != PNG"

    post(
        "/api/pdf/to-images",
        {"fmt": "png", "dpi": "72", "pages": "1"},
        v_png,
        label="/api/pdf/to-images [png 72dpi p1]",
    )

    def v_jpg_zip(resp):
        if "zip" in resp.headers.get("content-type", ""):
            ents = zip_entries(resp.content)
            if len(ents) != 2:
                return f"{len(ents)} imagens != 2"
            blobs = [b for _, b in ents]
        else:
            blobs = [resp.content]
            if n >= 2:
                return "esperava zip com 2 imagens"
        for b in blobs:
            fmt, _, _ = open_image(b)
            if fmt != "JPEG":
                return f"formato {fmt} != JPEG"

    post(
        "/api/pdf/to-images",
        {"fmt": "jpg", "pages": "1-2" if n >= 2 else "1"},
        v_jpg_zip,
        label="/api/pdf/to-images [jpg 1-2]",
    )

    def v_text(resp):
        if not resp.headers.get("content-type", "").startswith("text/plain"):
            return f"content-type {resp.headers.get('content-type')}"
        resp.content.decode("utf-8")

    post("/api/pdf/to-text", validate=v_text)

    def v_docx(resp):
        names = [nm for nm, _ in zip_entries(resp.content)]
        return None if "word/document.xml" in names else "docx sem word/document.xml"

    if r.lo:
        post("/api/pdf/to-docx", validate=v_docx)
    else:
        post("/api/pdf/to-docx")  # espera 501 -> EXPECTED_ERROR


def run_merge(r: Runner, a: tuple[Ctx, bytes, int], b: tuple[Ctx, bytes, int]) -> None:
    ctx = Ctx(path=a[0].path, index=a[0].index)
    expected = a[2] + b[2]

    def v(resp):
        got = pdf_pages(resp.content)
        return None if got == expected else f"páginas {got} != {expected}"

    r.case(
        ctx,
        "/api/pdf/merge",
        files=[("files", "a.pdf", a[1]), ("files", "b.pdf", b[1])],
        validate=v,
        in_bytes=len(a[1]) + len(b[1]),
    )


# ---------------------------------------------------------------- imagens


def run_image(r: Runner, ctx: Ctx, data: bytes) -> None:
    name = Path(ctx.path).name
    n_in = len(data)
    F = [("files", name, data)]
    try:
        fmt_in, (w, h), orient = open_image(data)
    except Exception:  # noqa: BLE001
        fmt_in, (w, h), orient = None, (0, 0), 1
        ctx.broken = True
    if w * h > MAX_PIXELS:
        ctx.huge = True
    cands = dims_candidates(w, h, orient)

    def post(ep, form=None, validate=None, label=None):
        return r.case(ctx, ep, files=F, data=form, validate=validate, label=label, in_bytes=n_in)

    def one(resp):
        if "zip" in resp.headers.get("content-type", ""):
            ents = zip_entries(resp.content)
            if len(ents) != 1:
                raise ValueError("zip com != 1 arquivo")
            return ents[0][1]
        return resp.content

    for tgt, pil in FORMATS.items():

        def v_conv(resp, pil=pil):
            f, size, _ = open_image(one(resp))
            if f != pil:
                return f"formato {f} != {pil}"
            if size not in cands:
                return f"dimensões {size} != {(w, h)}"

        post("/api/image/convert", {"target_fmt": tgt}, v_conv, label=f"/api/image/convert [{tgt}]")

    def v_pct(resp):
        _, (ow, oh), _ = open_image(one(resp))
        if not any(close_to(ow, cw * 0.5) and close_to(oh, ch * 0.5) for cw, ch in cands):
            return f"{(ow, oh)} não é ~50% de {(w, h)}"

    post("/api/image/resize", {"percent": "50"}, v_pct, label="/api/image/resize [50%]")

    def v_width(resp):
        _, (ow, oh), _ = open_image(one(resp))
        if not any(ow == 300 and close_to(oh, ch * 300 / cw) for cw, ch in cands):
            return f"{(ow, oh)} inesperado para largura 300 de {(w, h)}"

    post("/api/image/resize", {"width": "300"}, v_width, label="/api/image/resize [w300]")

    def v_comp(resp):
        out = one(resp)
        f, size, _ = open_image(out)
        if f != fmt_in:
            return f"formato {f} != {fmt_in}"
        if size not in cands:
            return f"dimensões {size} != {(w, h)}"
        if len(out) > n_in:
            return f"saída maior que a entrada ({len(out)} > {n_in})"

    post("/api/image/compress", {"quality": "60"}, v_comp, label="/api/image/compress [q60]")

    def v_rot(resp):
        _, size, _ = open_image(one(resp))
        if size not in {(b, a) for a, b in cands}:
            return f"{size} não é {(h, w)} girado"

    post("/api/image/rotate", {"angle": "90"}, v_rot, label="/api/image/rotate [90]")

    def v_pdf(resp):
        return None if pdf_pages(resp.content) >= 1 else "PDF sem páginas"

    for size in ("fit", "A4"):
        r.case(
            ctx,
            "/api/images/to-pdf",
            files=F,
            data={"page_size": size},
            validate=v_pdf,
            in_bytes=n_in,
            label=f"/api/images/to-pdf [{size}]",
        )


def run_image_batch(r: Runner, group: list[tuple[Ctx, bytes]]) -> None:
    ctx = Ctx(path=group[0][0].path, index=group[0][0].index)
    files = [("files", Path(c.path).name, d) for c, d in group]

    def v(resp):
        if "zip" not in resp.headers.get("content-type", ""):
            return "esperava zip"
        ents = zip_entries(resp.content)
        if len(ents) != len(group):
            return f"{len(ents)} arquivos != {len(group)}"
        for nm, b in ents:
            f, _, _ = open_image(b)
            if f != "PNG":
                return f"{nm}: formato {f}"

    r.case(
        ctx,
        "/api/image/convert",
        files=files,
        data={"target_fmt": "png"},
        validate=v,
        in_bytes=sum(len(d) for _, d in group),
        label="/api/image/convert [lote 5]",
    )


# ---------------------------------------------------------------- orquestração


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    """Servidor alvo. Com ``spawn`` roda a API num subprocesso (sobrevive a crash nativo, p.ex.
    pdfium, e é reiniciado); com ``--url`` só observa e aborta a corrida se ele não voltar."""

    def __init__(self, url: str | None = None, spawn: bool = False, log_path: Path | None = None):
        self.spawn, self.log_path = spawn, log_path
        self.port = free_port() if spawn else None
        self.url = f"http://127.0.0.1:{self.port}" if spawn else (url or "").rstrip("/")
        self.proc = None
        self.crashes = 0
        self.aborted = False
        self._lock = threading.Lock()

    def start(self) -> None:
        import os
        import subprocess

        env = dict(os.environ)
        src = str(Path(__file__).resolve().parents[1] / "src")
        env["PYTHONPATH"] = src + os.pathsep + env.get("PYTHONPATH", "")
        log = open(self.log_path, "ab") if self.log_path else subprocess.DEVNULL  # noqa: SIM115
        self.proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "livreconvert.api.app:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
                "--log-level",
                "warning",
            ],
            env=env,
            stdout=log,
            stderr=log,
        )

    def health(self, tries: int = 1, delay: float = 0.5) -> dict | None:
        import httpx

        for _ in range(tries):
            try:
                return httpx.get(self.url + "/api/health", timeout=3).json()
            except Exception:  # noqa: BLE001
                time.sleep(delay)
        return None

    def recover(self) -> bool:
        """Chamado após erro de transporte. Reinicia (spawn) ou espera; False => abortar."""
        with self._lock:
            if self.aborted:
                return False
            if self.health(tries=2) is not None:
                return True
            self.crashes += 1
            if self.spawn:
                if self.proc and self.proc.poll() is None:
                    self.proc.kill()
                self.start()
                if self.health(tries=100, delay=0.2) is not None:
                    return True
            elif self.health(tries=20, delay=1.0) is not None:
                return True
            self.aborted = True
            return False

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except Exception:  # noqa: BLE001
                self.proc.kill()


def run_all(
    sup: Server, paths: list[str], workers: int, max_pdf_mb: float, health: dict
) -> tuple[list[dict], dict]:
    sink: list[dict] = []
    lock = threading.Lock()
    lo = bool(health.get("libreoffice"))
    profiles: dict = {}
    plock = threading.Lock()
    skipped: list[int] = []
    unreadable: list[int] = []

    def job_file(idx_path):
        idx, path = idx_path
        kind = kind_of(path)
        ctx = Ctx(path=path, index=idx)
        runner = Runner(sup, lo, sink, lock)
        try:
            try:
                data = Path(path).read_bytes()
            except OSError:  # p.ex. placeholder do OneDrive não baixado
                unreadable.append(idx)
                return
            if kind == "pdf" and len(data) > max_pdf_mb * 1024 * 1024:
                skipped.append(idx)
                return
            if kind == "pdf":
                run_pdf(runner, ctx, data, profiles, plock)
            else:
                run_image(runner, ctx, data)
        except Exception as exc:  # noqa: BLE001 - erro do próprio script não derruba a corrida
            runner.record(
                ctx,
                "(script)",
                FAIL,
                0,
                0,
                0,
                0,
                f"erro do script: {type(exc).__name__}: {exc}"[:200],
            )
        finally:
            runner.close()

    items = list(enumerate(paths))
    with cf.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        list(ex.map(job_file, items))

    # fase 2: merge de pares consecutivos de PDFs normais + lotes de imagens
    normal = [
        (p, profiles[p])
        for p in paths
        if p in profiles
        and not profiles[p]["locked"]
        and not profiles[p]["broken"]
        and profiles[p]["pages"] >= 1
    ]
    pairs = [(normal[i], normal[i + 1]) for i in range(0, len(normal) - 1, 2)]
    imgs_ok = []
    for idx, p in items:
        if kind_of(p) == "image":
            try:
                d = Path(p).read_bytes()
                _fmt, (w, h), _ = open_image(d)
                if w * h <= MAX_PIXELS:
                    imgs_ok.append((Ctx(path=p, index=idx), d))
            except Exception:  # noqa: BLE001, S112
                continue
    batches = [imgs_ok[i : i + 5] for i in range(0, len(imgs_ok) - 4, 5)]

    def job_merge(pair):
        (pa, ia), (pb, ib) = pair
        runner = Runner(sup, lo, sink, lock)
        try:
            try:
                a = (Ctx(path=pa, index=ia["index"]), Path(pa).read_bytes(), ia["pages"])
                b = (Ctx(path=pb, index=ib["index"]), Path(pb).read_bytes(), ib["pages"])
            except OSError:
                return
            run_merge(runner, a, b)
        finally:
            runner.close()

    def job_batch(group):
        runner = Runner(sup, lo, sink, lock)
        try:
            run_image_batch(runner, group)
        finally:
            runner.close()

    with cf.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        list(ex.map(job_merge, pairs))
        list(ex.map(job_batch, batches))
    info = {
        "ignorados por --max-pdf-mb": len(skipped),
        "ilegíveis (ex.: OneDrive só na nuvem)": len(unreadable),
        "quedas do servidor": sup.crashes,
        "corrida abortada": sup.aborted,
    }
    return sink, info


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--url", help="servidor já em execução, ex.: http://127.0.0.1:8000")
    g.add_argument(
        "--spawn", action="store_true", help="sobe a API do código-fonte numa porta livre"
    )
    ap.add_argument("--list", help="arquivo com um caminho por linha")
    ap.add_argument("--dir", action="append", help="pasta a varrer (repetível)")
    ap.add_argument(
        "--out", default="e2e-report", help="pasta dos relatórios (padrão ./e2e-report)"
    )
    ap.add_argument("--max-pdf-mb", type=float, default=50.0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0, help="só os N primeiros arquivos (0 = todos)")
    ap.add_argument("--anonymize", action="store_true", help="relatórios sem nomes de arquivo")
    args = ap.parse_args(argv)

    paths = load_paths(args.list, args.dir)
    if args.limit:
        paths = paths[: args.limit]
    if not paths:
        print("nenhum arquivo PDF/imagem encontrado (use --list e/ou --dir)")
        return 2
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    sup = Server(
        url=args.url, spawn=args.spawn, log_path=out / "server.log" if args.spawn else None
    )
    if args.spawn:
        sup.start()
    health = sup.health(tries=150, delay=0.2)
    if health is None:
        sup.stop()
        print(f"servidor não respondeu em {sup.url}")
        return 2
    url = sup.url
    print(f"servidor {url} versão {health.get('version')} libreoffice={health.get('libreoffice')}")
    n_pdf = sum(kind_of(p) == "pdf" for p in paths)
    print(
        f"{len(paths)} arquivos ({n_pdf} PDFs, {len(paths) - n_pdf} imagens), {args.workers} workers"
    )

    t0 = time.time()
    try:
        results, info = run_all(sup, paths, args.workers, args.max_pdf_mb, health)
    finally:
        sup.stop()
    elapsed = time.time() - t0

    for r in results:
        if args.anonymize:
            r["file"] = f"#{r['file_index']}"
    rows = summarize(results)
    print(format_table(rows))
    print(info)
    fails = [r for r in results if r["status"] == FAIL]
    print(
        f"\nTOTAL casos={len(results)} pass={sum(r['status'] == PASS for r in results)} "
        f"expected={sum(r['status'] == EXPECTED for r in results)} fail={len(fails)} "
        f"({elapsed:.0f}s)"
    )
    for r in fails[:60]:  # console só com índice (privacidade)
        print(
            f"  FAIL {r['endpoint']} arquivo#{r['file_index']} HTTP {r['http']}: {r['note'][:110]}"
        )

    meta = {
        "servidor": url,
        "versão": health.get("version"),
        "libreoffice": health.get("libreoffice"),
        "arquivos": len(paths),
        "duração (s)": round(elapsed),
        "data": time.strftime("%Y-%m-%d %H:%M"),
        **info,
    }
    (out / "results.json").write_text(
        json.dumps(
            {"meta": meta, "summary": rows, "results": results}, ensure_ascii=False, indent=1
        ),
        encoding="utf-8",
    )
    (out / "report.md").write_text(
        markdown_report(results, rows, meta, args.anonymize), encoding="utf-8"
    )
    print(f"relatórios em {out.resolve()}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
