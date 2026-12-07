"""Travas globais para bibliotecas nativas que não são thread-safe.

A API (FastAPI, endpoints síncronos) executa cada requisição numa thread; o app de desktop pode
receber várias ao mesmo tempo. Duas bibliotecas nativas quebram nesse cenário:

* ``PDFIUM_LOCK`` -- pypdfium2/PDFium. Uso concorrente dá ``PdfiumError`` ou derruba o processo
  inteiro com crash nativo (bug 013, ``docs/BUGS.md``).
* ``QPDF_LOCK`` -- pikepdf/qpdf. Abrir/salvar PDFs criptografados em paralelo dá ``PasswordError``
  espúrio e saídas corrompidas (bug 012). Por segurança a trava cobre TODA a vida do trabalho com
  pikepdf (abrir -> modificar -> salvar), não só o ``open``: use ``@with_qpdf_lock`` nas funções
  públicas de ``tools/`` ou ``with qpdf_session():``.

Ambas são ``RLock``: chamadas aninhadas (merge abrindo vários PDFs, uma ferramenta chamando outra)
não travam. **Ordem de aquisição quando uma função usa as duas: QPDF_LOCK e depois PDFIUM_LOCK**,
nunca o contrário, para evitar deadlock.
"""

from __future__ import annotations

import functools
import threading
from collections.abc import Callable
from contextlib import contextmanager
from typing import Any, TypeVar

PDFIUM_LOCK = threading.RLock()
QPDF_LOCK = threading.RLock()

F = TypeVar("F", bound=Callable[..., Any])


@contextmanager
def qpdf_session():
    """Segura ``QPDF_LOCK`` durante todo o trabalho com pikepdf."""
    with QPDF_LOCK:
        yield


def with_qpdf_lock(func: F) -> F:
    """Decorator: executa ``func`` inteira sob ``QPDF_LOCK``."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        with QPDF_LOCK:
            return func(*args, **kwargs)

    return wrapper  # type: ignore[return-value]
