"""Bug 013: pypdfium2/PDFium não é thread-safe. Duas requisições simultâneas a
``/api/pdf/to-images`` (cada uma numa thread do FastAPI) causam ``PdfiumError: Data format error``
(HTTP 500) e, pior, derrubam o PROCESSO INTEIRO com crash nativo (0xc0000409 em pdfium.dll /
``bad_variant_access``) -- o app de desktop fecha sozinho. Achado no E2E com 4 workers.
Correção sugerida: ``threading.Lock`` global em volta de todo uso de pypdfium2 em
``tools/pdf_convert.py`` (verificado: com lock, 300/300 ok).
O teste roda num subprocesso porque o crash nativo mataria o pytest."""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

pytestmark = pytest.mark.regression

ROOT = Path(__file__).resolve().parents[2]

SCRIPT = textwrap.dedent(
    """
    import concurrent.futures as cf, io, sys
    from reportlab.pdfgen import canvas
    from livreconvert.tools.pdf_convert import pdf_to_images

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for i in range(6):
        c.drawString(72, 720, f"Pagina {i}")
        c.showPage()
    c.save()
    data = buf.getvalue()

    def job(_):
        try:
            return len(pdf_to_images(data, "png", 72, "1-3")) == 3
        except Exception:
            return False

    with cf.ThreadPoolExecutor(8) as ex:
        results = list(ex.map(job, range(300)))
    sys.exit(0 if all(results) else 1)
    """
)


def test_pdf_to_images_is_safe_under_concurrency():
    proc = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=ROOT,
        env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        check=False,
        timeout=120,
    )
    assert proc.returncode == 0, f"código {proc.returncode} (crash nativo ou erros)"
