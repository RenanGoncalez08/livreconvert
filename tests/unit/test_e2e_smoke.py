"""Testes dos helpers puros de scripts/e2e_smoke.py (e um fumaça com a API em processo)."""

from __future__ import annotations

import importlib.util
import io
import sys
import zipfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "e2e_smoke.py"
spec = importlib.util.spec_from_file_location("e2e_smoke", SCRIPT)
e2e = importlib.util.module_from_spec(spec)
sys.modules["e2e_smoke"] = e2e  # exigido por @dataclass
spec.loader.exec_module(e2e)


def test_kind_of():
    assert e2e.kind_of("a/B.PDF") == "pdf"
    assert e2e.kind_of("x.JPeg") == "image"
    assert e2e.kind_of("x.docx") is None


def test_load_paths_bom_dedup_and_filter(tmp_path):
    lst = tmp_path / "l.txt"
    lst.write_bytes(("﻿" + "/d/um.pdf\n\n  /d/UM.PDF \n/d/x.txt\nfoto.png\n").encode())
    assert e2e.load_paths(str(lst), None) == ["/d/um.pdf", "foto.png"]


def test_load_paths_dir(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "a.pdf").write_bytes(b"x")
    (tmp_path / "b.png").write_bytes(b"x")
    (tmp_path / "c.txt").write_bytes(b"x")
    got = e2e.load_paths(None, [str(tmp_path)])
    assert sorted(Path(p).name for p in got) == ["a.pdf", "b.png"]


def test_median_and_summary():
    assert e2e.percentile_p50([]) == 0.0
    assert e2e.percentile_p50([1, 3, 2]) == 2
    rows = e2e.summarize(
        [
            {"endpoint": "/x", "status": "PASS", "secs": 1.0},
            {"endpoint": "/x", "status": "FAIL", "secs": 3.0},
            {"endpoint": "/x", "status": "EXPECTED_ERROR", "secs": 2.0},
        ]
    )
    assert rows == [
        {"endpoint": "/x", "total": 3, "pass": 1, "expected": 1, "fail": 1, "p50": 2.0, "max": 3.0}
    ]
    assert "/x" in e2e.format_table(rows)


@pytest.mark.parametrize(
    "status,msg,kw,expected",
    [
        (500, "Erro interno ao processar o arquivo.", {}, "FAIL"),
        (400, "falhou <_io.BytesIO object at 0x7f0012345678>", {"broken": True}, "FAIL"),
        (401, "Este PDF está protegido por senha.", {"locked": True}, "EXPECTED_ERROR"),
        (401, "Este PDF está protegido por senha.", {}, "FAIL"),
        (400, "O arquivo não é um PDF válido.", {"broken": True}, "EXPECTED_ERROR"),
        (400, "O arquivo não é um PDF válido.", {}, "FAIL"),
        (400, "Imagem grande demais: limite de 50 Mpx.", {}, "EXPECTED_ERROR"),
        (400, "xyz", {"broken": True}, "FAIL"),
    ],
)
def test_classify_error(status, msg, kw, expected):
    assert e2e.classify_error(status, msg, **kw)[0] == expected


def test_dims_candidates():
    assert e2e.dims_candidates(10, 20) == {(10, 20)}
    assert e2e.dims_candidates(10, 20, 6) == {(10, 20), (20, 10)}
    assert e2e.close_to(100, 101) and not e2e.close_to(100, 110)


def test_zip_entries_and_open_image(png):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("a.png", png)
    ((name, data),) = e2e.zip_entries(buf.getvalue())
    fmt, size, orient = e2e.open_image(data)
    assert (name, fmt, size, orient) == ("a.png", "PNG", (320, 200), 1)


def test_pdf_pages(pdf3):
    assert e2e.pdf_pages(pdf3) == 3


def test_markdown_report_anonymize():
    res = [
        {
            "endpoint": "/x",
            "file": "segredo.pdf",
            "file_index": 7,
            "status": "FAIL",
            "http": 500,
            "secs": 1.0,
            "in_bytes": 1,
            "out_bytes": 0,
            "note": "n",
        }
    ]
    rows = e2e.summarize(res)
    assert "segredo" in e2e.markdown_report(res, rows, {}, False)
    assert "segredo" not in e2e.markdown_report(res, rows, {}, True)


def test_end_to_end_spawn_synthetic(tmp_path, pdf3, png):
    (tmp_path / "doc.pdf").write_bytes(pdf3)
    (tmp_path / "img.png").write_bytes(png)
    out = tmp_path / "rep"
    code = e2e.main(["--spawn", "--dir", str(tmp_path), "--out", str(out), "--workers", "2"])
    assert code == 0
    assert (out / "results.json").exists() and (out / "report.md").exists()
