#!/usr/bin/env python
"""Benchmark de `compress_pdf`: tamanho, tempo e SSIM visual, por arquivo e nível.

Para cada PDF e cada nível (low/medium/high) roda o `compress_pdf` atual e, opcionalmente, um
baseline (um .py com `compress_pdf(data, level)`). Mede o tamanho, o tempo e o SSIM visual das
primeiras N páginas (renderizadas a 72 dpi com pypdfium2) entre o original e a saída.

Uso:
    python scripts/bench_compress.py --list arquivos.txt [--baseline caminho/baseline.py]
        [--levels low,medium,high] [--out bench-report] [--workers 2] [--max-mb 60] [--pages 3]
    python scripts/bench_compress.py arquivo1.pdf arquivo2.pdf

PRIVACIDADE: os relatórios não citam nomes de arquivo. Cada arquivo recebe um id sequencial;
o mapeamento id -> caminho fica só em `files.csv` dentro de `--out`. O console mostra só ids.
Erros são registrados pelo nome da classe da exceção, nunca pelo conteúdo do arquivo.
Os arquivos de entrada são só lidos.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import os
import statistics
import sys
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LEVELS = ("low", "medium", "high")
DEFAULT_MAX_MB = 60.0
DEFAULT_PAGES = 3
DEFAULT_WORKERS = 2
RENDER_SCALE = 1.0  # pdfium: escala 1.0 = 72 dpi
REPORT_COLUMNS = [
    "file_id",
    "level",
    "orig_bytes",
    "new_bytes",
    "new_ratio",
    "new_ssim",
    "new_s",
    "base_bytes",
    "base_ratio",
    "base_ssim",
    "base_s",
    "status",
]
FILES_COLUMNS = ["file_id", "path"]
OK = "OK"


# ---------------------------------------------------------------- entradas e utilitários puros


def load_inputs(list_file: str | None, positional: list[str] | None) -> list[str]:
    """Caminhos do arquivo de lista (um por linha; linhas vazias e '#' ignoradas) + posicionais.

    Lê em UTF-8 com ou sem BOM e remove duplicatas (sem distinguir maiúsculas).
    """
    out: list[str] = []
    if list_file:
        for line in Path(list_file).read_text(encoding="utf-8-sig").splitlines():
            item = line.strip().strip('"')
            if not item or item.startswith("#"):
                continue
            out.append(item)
    out.extend(positional or [])
    seen: set[str] = set()
    uniq: list[str] = []
    for p in out:
        key = p.lower()
        if key not in seen:
            seen.add(key)
            uniq.append(p)
    return uniq


def is_pdf(path: str) -> bool:
    return Path(path).suffix.lower() == ".pdf"


def parse_levels(text: str) -> list[str]:
    levels = [x.strip() for x in text.split(",") if x.strip()]
    bad = [x for x in levels if x not in LEVELS]
    if bad or not levels:
        raise ValueError(f"nível inválido: {', '.join(bad) or text!r}")
    return [x for x in LEVELS if x in levels]


def load_baseline(path: str) -> Callable[[bytes, str], bytes]:
    """Carrega `compress_pdf` de um arquivo .py arbitrário, sob um nome de módulo único."""
    resolved = str(Path(path).resolve())
    name = "_bench_baseline_" + hashlib.sha1(resolved.encode("utf-8")).hexdigest()[:12]
    spec = importlib.util.spec_from_file_location(name, resolved)
    if spec is None or spec.loader is None:
        raise ImportError("não foi possível carregar o baseline")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    fn = getattr(module, "compress_pdf", None)
    if not callable(fn):
        raise TypeError("baseline sem função compress_pdf")
    return fn


_BASELINE_CACHE: dict[str, Callable[[bytes, str], bytes]] = {}


def _baseline_fn(path: str) -> Callable[[bytes, str], bytes]:
    if path not in _BASELINE_CACHE:
        _BASELINE_CACHE[path] = load_baseline(path)
    return _BASELINE_CACHE[path]


def _new_compress() -> Callable[[bytes, str], bytes]:
    from livreconvert.tools.pdf_optimize import compress_pdf

    return compress_pdf


def _ssim_fn() -> Callable[[Any, Any], float]:
    # importado tarde: o módulo pode ainda não existir ao importar este script
    from livreconvert.tools._image_codec import ssim

    return ssim


def render_pages(data: bytes, pages: int) -> list[Any]:
    """Primeiras `pages` páginas como imagens RGB a 72 dpi."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(data)
    try:
        imgs = []
        for i in range(min(pages, len(doc))):
            page = doc[i]
            try:
                imgs.append(page.render(scale=RENDER_SCALE).to_pil().convert("RGB"))
            finally:
                page.close()
        return imgs
    finally:
        doc.close()


def min_ssim(orig: bytes, out: bytes, pages: int) -> float | None:
    """Menor SSIM entre as primeiras `pages` páginas de `orig` e `out` (None se sem páginas)."""
    a_imgs = render_pages(orig, pages)
    b_imgs = render_pages(out, pages)
    if not a_imgs:
        return None
    ssim = _ssim_fn()
    scores = []
    for a, b in zip(a_imgs, b_imgs):
        if b.size != a.size:
            b = b.resize(a.size)
        scores.append(float(ssim(a, b)))
    return min(scores) if scores else None


# ---------------------------------------------------------------- tarefa (um arquivo x um nível)


@dataclass(frozen=True)
class Task:
    file_id: int
    path: str
    level: str
    pages: int
    max_bytes: int
    baseline: str | None


def _empty_row(file_id: int, level: str) -> dict[str, Any]:
    return {col: "" for col in REPORT_COLUMNS} | {"file_id": file_id, "level": level}


def _measure(
    compress: Callable[[bytes, str], bytes],
    data: bytes,
    level: str,
    pages: int,
    prefix: str,
    row: dict[str, Any],
    errors: list[str],
) -> None:
    try:
        t0 = time.perf_counter()
        out = compress(data, level)
        secs = time.perf_counter() - t0
    except Exception as exc:  # noqa: BLE001 - qualquer falha vira ERROR com o nome da classe
        errors.append(f"{prefix}={type(exc).__name__}")
        return
    row[f"{prefix}_bytes"] = len(out)
    row[f"{prefix}_ratio"] = round(len(out) / len(data), 4)
    row[f"{prefix}_s"] = round(secs, 3)
    try:
        value = min_ssim(data, out, pages)
        row[f"{prefix}_ssim"] = "" if value is None else round(value, 4)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"ssim-{prefix}={type(exc).__name__}")


def run_task(task: Task) -> dict[str, Any]:
    """Executa um (arquivo, nível). Função de topo de módulo para funcionar no ProcessPool."""
    row = _empty_row(task.file_id, task.level)
    try:
        if os.path.getsize(task.path) > task.max_bytes:
            row["status"] = "SKIP:grande"
            return row
        data = Path(task.path).read_bytes()
    except OSError:
        row["status"] = "SKIP:ilegivel"
        return row
    row["orig_bytes"] = len(data)
    errors: list[str] = []
    _measure(_new_compress(), data, task.level, task.pages, "new", row, errors)
    if task.baseline:
        try:
            base_fn = _baseline_fn(task.baseline)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"baseline-load={type(exc).__name__}")
        else:
            _measure(base_fn, data, task.level, task.pages, "base", row, errors)
    row["status"] = OK if not errors else "ERROR:" + ";".join(errors)
    return row


def _worker_failure(task: Task, exc: BaseException) -> dict[str, Any]:
    row = _empty_row(task.file_id, task.level)
    row["status"] = f"ERROR:worker={type(exc).__name__}"
    return row


def run_all(tasks: list[Task], workers: int) -> list[dict[str, Any]]:
    """Roda as tarefas. `workers <= 1` roda na própria thread (útil em testes)."""
    if workers <= 1:
        results = [run_task(t) for t in tasks]
    else:
        results = []
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futures = {ex.submit(run_task, t): t for t in tasks}
            for fut in as_completed(futures):
                try:
                    results.append(fut.result())
                except Exception as exc:  # noqa: BLE001 - crash de worker não derruba o lote
                    results.append(_worker_failure(futures[fut], exc))
    results.sort(key=lambda r: (r["file_id"], LEVELS.index(r["level"])))
    return results


# ---------------------------------------------------------------- resumo


def _num(value: Any) -> float | None:
    return None if value in ("", None) else float(value)


def _fmt(value: float | None, nd: int = 3) -> str:
    return "-" if value is None else f"{value:.{nd}f}"


def summarize(rows: list[dict[str, Any]], levels: list[str]) -> list[dict[str, Any]]:
    """Resumo por nível: novo vs baseline (medianas, bytes economizados, SSIM, tempo máximo)."""
    out = []
    for level in levels:
        rs = [r for r in rows if r["level"] == level]
        new = [r for r in rs if _num(r["new_bytes"]) is not None]
        base = [r for r in rs if _num(r["base_bytes"]) is not None]
        new_ssim = [v for v in (_num(r["new_ssim"]) for r in new) if v is not None]
        base_ssim = [v for v in (_num(r["base_ssim"]) for r in base) if v is not None]
        new_ratio = [float(r["new_ratio"]) for r in new]
        base_ratio = [float(r["base_ratio"]) for r in base]
        new_s = [float(r["new_s"]) for r in new]
        base_s = [float(r["base_s"]) for r in base]
        out.append(
            {
                "level": level,
                "files": len(rs),
                "ok": sum(r["status"] == OK for r in rs),
                "skip": sum(r["status"].startswith("SKIP") for r in rs),
                "error": sum(r["status"].startswith("ERROR") for r in rs),
                "median_ratio_new": statistics.median(new_ratio) if new_ratio else None,
                "median_ratio_base": statistics.median(base_ratio) if base_ratio else None,
                "saved_new": sum(int(r["orig_bytes"]) - int(r["new_bytes"]) for r in new),
                "saved_base": sum(int(r["orig_bytes"]) - int(r["base_bytes"]) for r in base),
                "median_ssim_new": statistics.median(new_ssim) if new_ssim else None,
                "median_ssim_base": statistics.median(base_ssim) if base_ssim else None,
                "min_ssim_new": min(new_ssim) if new_ssim else None,
                "min_ssim_base": min(base_ssim) if base_ssim else None,
                "slowest_new": max(new_s) if new_s else None,
                "slowest_base": max(base_s) if base_s else None,
            }
        )
    return out


def format_summary(summary: list[dict[str, Any]], has_baseline: bool) -> str:
    lines = ["Resumo por nível (new = atual; base = baseline):"]
    for s in summary:
        lines.append(
            f"[{s['level']}] arquivos={s['files']} ok={s['ok']} skip={s['skip']} erro={s['error']}"
        )
        lines.append(
            f"  mediana razão (new/orig): {_fmt(s['median_ratio_new'], 4)}"
            + (f" | base: {_fmt(s['median_ratio_base'], 4)}" if has_baseline else "")
        )
        if has_baseline:
            lines.append(f"  bytes economizados: new={s['saved_new']} | base={s['saved_base']}")
        lines.append(
            f"  SSIM mediana: new={_fmt(s['median_ssim_new'], 4)}"
            + (f" | base={_fmt(s['median_ssim_base'], 4)}" if has_baseline else "")
            + f" | SSIM mínimo: new={_fmt(s['min_ssim_new'], 4)}"
            + (f" | base={_fmt(s['min_ssim_base'], 4)}" if has_baseline else "")
        )
        lines.append(
            f"  arquivo mais lento (s): new={_fmt(s['slowest_new'], 2)}"
            + (f" | base={_fmt(s['slowest_base'], 2)}" if has_baseline else "")
        )
    return "\n".join(lines)


def write_csv(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("paths", nargs="*", help="PDFs a medir (além dos de --list)")
    ap.add_argument("--list", help="arquivo com um caminho de PDF por linha")
    ap.add_argument("--baseline", help="arquivo .py com compress_pdf(data, level) de referência")
    ap.add_argument("--levels", default=",".join(LEVELS), help="níveis separados por vírgula")
    ap.add_argument("--out", default="bench-report", help="pasta dos relatórios")
    ap.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help="processos em paralelo (0 ou 1 = inline, sem pool)",
    )
    ap.add_argument("--max-mb", type=float, default=DEFAULT_MAX_MB, help="ignora arquivos maiores")
    ap.add_argument("--pages", type=int, default=DEFAULT_PAGES, help="páginas comparadas (SSIM)")
    args = ap.parse_args(argv)

    try:
        levels = parse_levels(args.levels)
    except ValueError as exc:
        ap.error(str(exc))
    if args.pages < 1:
        ap.error("--pages deve ser >= 1")

    paths = [p for p in load_inputs(args.list, args.paths) if is_pdf(p)]
    if not paths:
        print("nenhum PDF informado (use --list e/ou caminhos)")
        return 2
    if args.baseline:
        try:
            load_baseline(args.baseline)
        except Exception as exc:  # noqa: BLE001
            print(f"baseline inválido: {type(exc).__name__}")
            return 2

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    max_bytes = int(args.max_mb * 1024 * 1024)
    baseline = str(Path(args.baseline).resolve()) if args.baseline else None

    tasks = [
        Task(fid, path, level, args.pages, max_bytes, baseline)
        for fid, path in enumerate(paths, start=1)
        for level in levels
    ]
    write_csv(
        out / "files.csv",
        FILES_COLUMNS,
        [{"file_id": fid, "path": p} for fid, p in enumerate(paths, start=1)],
    )
    print(f"{len(paths)} arquivo(s) x {len(levels)} nível(is) = {len(tasks)} tarefa(s)")
    rows = run_all(tasks, args.workers)
    write_csv(out / "report.csv", REPORT_COLUMNS, rows)

    for r in rows:
        if r["status"] != OK:
            print(f"id={r['file_id']} nível={r['level']} {r['status']}")
    print(format_summary(summarize(rows, levels), has_baseline=baseline is not None))
    print(f"relatórios em: {out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
