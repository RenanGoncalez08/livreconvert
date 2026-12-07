"""Testes de scripts/bench_compress.py (helpers puros e um fumaça com baseline e SSIM falso)."""

from __future__ import annotations

import csv
import importlib.util
import io
import sys
from pathlib import Path

import pikepdf
import pytest
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from tests.conftest import make_pdf

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "bench_compress.py"
spec = importlib.util.spec_from_file_location("bench_compress", SCRIPT)
bench = importlib.util.module_from_spec(spec)
sys.modules["bench_compress"] = bench  # exigido por @dataclass
spec.loader.exec_module(bench)

BASELINE_SRC = "def compress_pdf(data, level):\n    return data\n"


def pdf_with_image(size: int = 200) -> bytes:
    img = Image.new("RGB", (size, size), (120, 40, 200))
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawString(72, 800, "Imagem")
    c.drawImage(ImageReader(img), 50, 300, width=300, height=300)
    c.showPage()
    c.save()
    return buf.getvalue()


@pytest.fixture
def fake_ssim(monkeypatch):
    """SSIM falso (o _image_codec real pode ainda não existir). Devolve 0.9 e grava chamadas."""
    calls = []

    def _ssim(a, b):
        calls.append((a.size, b.size))
        return 0.9

    monkeypatch.setattr(bench, "_ssim_fn", lambda: _ssim)
    return calls


@pytest.fixture
def inputs(tmp_path):
    d = tmp_path / "entrada"
    d.mkdir()
    (d / "a.pdf").write_bytes(make_pdf(2))
    (d / "b.pdf").write_bytes(pdf_with_image())
    baseline = tmp_path / "baseline.py"
    baseline.write_text(BASELINE_SRC, encoding="utf-8")
    return d, baseline


def read_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


# ---------------------------------------------------------------- helpers puros


def test_load_inputs_list_comments_blanks_bom_and_dedup(tmp_path):
    lst = tmp_path / "l.txt"
    lst.write_bytes(("﻿" + '# comentario\n\n/d/um.pdf\n  /d/UM.PDF \n"/d/dois.pdf"\n').encode())
    assert bench.load_inputs(str(lst), ["/d/tres.pdf", "/d/dois.pdf"]) == [
        "/d/um.pdf",
        "/d/dois.pdf",
        "/d/tres.pdf",
    ]


def test_parse_levels_and_validation():
    assert bench.parse_levels("high,low") == ["low", "high"]
    with pytest.raises(ValueError):
        bench.parse_levels("ultra")


def test_load_baseline_and_missing_function(tmp_path):
    good = tmp_path / "ok.py"
    good.write_text(BASELINE_SRC, encoding="utf-8")
    fn = bench.load_baseline(str(good))
    assert fn(b"x", "low") == b"x"
    bad = tmp_path / "bad.py"
    bad.write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(TypeError):
        bench.load_baseline(str(bad))


def test_summarize_medians_and_savings():
    rows = [
        {
            "file_id": 1,
            "level": "low",
            "orig_bytes": 1000,
            "new_bytes": 500,
            "new_ratio": 0.5,
            "new_ssim": 0.99,
            "new_s": 2.0,
            "base_bytes": 800,
            "base_ratio": 0.8,
            "base_ssim": 0.97,
            "base_s": 1.0,
            "status": "OK",
        },
        {
            "file_id": 2,
            "level": "low",
            "orig_bytes": 1000,
            "new_bytes": 400,
            "new_ratio": 0.4,
            "new_ssim": 0.95,
            "new_s": 4.0,
            "base_bytes": 900,
            "base_ratio": 0.9,
            "base_ssim": 0.96,
            "base_s": 3.0,
            "status": "OK",
        },
    ]
    (s,) = bench.summarize(rows, ["low"])
    assert s["files"] == 2 and s["ok"] == 2
    assert s["median_ratio_new"] == pytest.approx(0.45)
    assert s["saved_new"] == 1100 and s["saved_base"] == 300
    assert s["min_ssim_new"] == pytest.approx(0.95)
    assert s["slowest_new"] == 4.0


def test_min_ssim_takes_minimum_over_pages(monkeypatch):
    scores = iter([0.8, 0.95])
    monkeypatch.setattr(bench, "_ssim_fn", lambda: lambda a, b: next(scores))
    data = make_pdf(2)
    assert bench.min_ssim(data, data, pages=5) == pytest.approx(0.8)


def test_render_pages_caps_at_requested_count():
    imgs = bench.render_pages(make_pdf(3), 2)
    assert len(imgs) == 2 and imgs[0].mode == "RGB"


# ---------------------------------------------------------------- CLI de ponta a ponta


def test_main_writes_report_and_files_csv(tmp_path, inputs, fake_ssim):
    d, baseline = inputs
    out = tmp_path / "rel"
    lst = tmp_path / "lista.txt"
    missing = str(tmp_path / "nao_existe.pdf")
    lst.write_text(f"{d / 'a.pdf'}\n{d / 'b.pdf'}\n# ignorado\n{missing}\n", encoding="utf-8")

    rc = bench.main(
        [
            "--list",
            str(lst),
            "--baseline",
            str(baseline),
            "--levels",
            "medium",
            "--out",
            str(out),
            "--workers",
            "1",
        ]
    )
    assert rc == 0

    rows = read_rows(out / "report.csv")
    assert list(rows[0].keys()) == bench.REPORT_COLUMNS
    assert len(rows) == 3
    by_id = {r["file_id"]: r for r in rows}
    assert by_id["1"]["status"] == "OK"
    assert by_id["1"]["level"] == "medium"
    assert int(by_id["1"]["orig_bytes"]) == (d / "a.pdf").stat().st_size
    # baseline devolve a entrada intacta
    assert by_id["1"]["base_bytes"] == by_id["1"]["orig_bytes"]
    assert float(by_id["1"]["base_ratio"]) == pytest.approx(1.0)
    assert by_id["1"]["new_ssim"] == "0.9" and by_id["1"]["base_ssim"] == "0.9"
    assert by_id["3"]["status"].startswith("SKIP")

    files = read_rows(out / "files.csv")
    assert [f["file_id"] for f in files] == ["1", "2", "3"]
    assert files[2]["path"] == missing

    # privacidade: nenhum nome de arquivo no relatório
    report_text = (out / "report.csv").read_text(encoding="utf-8")
    assert "a.pdf" not in report_text and "b.pdf" not in report_text


def test_main_without_baseline_leaves_base_columns_empty(tmp_path, inputs, fake_ssim):
    d, _ = inputs
    out = tmp_path / "rel"
    rc = bench.main([str(d / "a.pdf"), "--levels", "low", "--out", str(out), "--workers", "1"])
    assert rc == 0
    (row,) = read_rows(out / "report.csv")
    assert row["status"] == "OK"
    assert row["base_bytes"] == "" and row["base_ssim"] == ""
    assert float(row["new_s"]) >= 0


def test_unreadable_file_is_skip(tmp_path, fake_ssim):
    out = tmp_path / "rel"
    rc = bench.main(
        [str(tmp_path / "sumiu.pdf"), "--levels", "high", "--out", str(out), "--workers", "1"]
    )
    assert rc == 0
    (row,) = read_rows(out / "report.csv")
    assert row["status"] == "SKIP:ilegivel"
    assert row["new_bytes"] == ""


def test_too_big_file_is_skip(tmp_path, inputs, fake_ssim):
    d, _ = inputs
    out = tmp_path / "rel"
    bench.main(
        [
            str(d / "a.pdf"),
            "--max-mb",
            "0.000001",
            "--levels",
            "low",
            "--out",
            str(out),
            "--workers",
            "1",
        ]
    )
    (row,) = read_rows(out / "report.csv")
    assert row["status"] == "SKIP:grande"


def test_encrypted_pdf_is_error_with_class_name_only(tmp_path, fake_ssim):
    src = tmp_path / "cript.pdf"
    pdf = pikepdf.new()
    pdf.add_blank_page()
    buf = io.BytesIO()
    pdf.save(buf, encryption=pikepdf.Encryption(owner="dono", user="usuario", R=4))
    src.write_bytes(buf.getvalue())
    out = tmp_path / "rel"
    bench.main([str(src), "--levels", "low", "--out", str(out), "--workers", "1"])
    (row,) = read_rows(out / "report.csv")
    assert row["status"].startswith("ERROR:new=")
    assert "dono" not in row["status"] and "usuario" not in row["status"]


def test_ssim_missing_module_keeps_size_and_marks_error(tmp_path, inputs, monkeypatch):
    d, _ = inputs

    def _no_codec():
        raise ImportError("sem _image_codec")

    monkeypatch.setattr(bench, "_ssim_fn", _no_codec)
    out = tmp_path / "rel"
    bench.main([str(d / "a.pdf"), "--levels", "low", "--out", str(out), "--workers", "1"])
    (row,) = read_rows(out / "report.csv")
    assert row["new_bytes"] != ""
    assert row["new_ssim"] == ""
    assert "ssim-new=ImportError" in row["status"]


def test_no_inputs_returns_2(tmp_path, capsys):
    assert bench.main(["--out", str(tmp_path / "rel")]) == 2


def test_invalid_level_is_usage_error(tmp_path):
    with pytest.raises(SystemExit):
        bench.main([str(tmp_path / "a.pdf"), "--levels", "extremo", "--out", str(tmp_path)])
