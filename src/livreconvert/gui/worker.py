"""Execução das ferramentas fora da thread da interface (QThreadPool), sem travar a janela."""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from ..core.errors import LivreConvertError

INTERNAL_ERROR = "Erro interno ao processar o arquivo."

# Mantém as tarefas vivas até o pool terminar de usá-las (autoDelete desligado).
_KEEP: deque = deque(maxlen=32)


def friendly_error(exc: BaseException) -> str:
    """Mensagem para o usuário: erros esperados mostram o texto; o resto vira mensagem genérica."""
    if isinstance(exc, LivreConvertError):
        return str(exc) or INTERNAL_ERROR
    return INTERNAL_ERROR


def read_files(paths: Sequence[str | Path]) -> list[tuple[str, bytes]]:
    """Lê os arquivos escolhidos (nome, bytes). Falha de leitura vira ``LivreConvertError``."""
    from ..core.errors import InvalidInputError

    out: list[tuple[str, bytes]] = []
    for p in paths:
        path = Path(p)
        try:
            out.append((path.name, path.read_bytes()))
        except OSError as exc:
            raise InvalidInputError(
                f"Não foi possível ler o arquivo {path.name}. Confira se ele ainda existe e tente de novo."
            ) from exc
    return out


def run_job(tool_id: str, paths: Sequence[str | Path], params: dict[str, object] | None):
    """Lê os arquivos e executa a ferramenta (síncrono; usado pelo worker e pelos testes)."""
    from .. import service

    return service.run_tool(tool_id, read_files(paths), params)


class JobSignals(QObject):
    finished = Signal(object)  # FileResult | InfoResult
    failed = Signal(str)


class ToolJob(QRunnable):
    """Tarefa do QThreadPool; os resultados voltam à thread da interface por sinais."""

    def __init__(
        self,
        tool_id: str,
        paths: Sequence[str | Path],
        params: dict[str, object] | None = None,
    ) -> None:
        super().__init__()
        self.tool_id = tool_id
        self.paths = list(paths)
        self.params = dict(params or {})
        self.signals = JobSignals()
        self.setAutoDelete(False)  # a janela guarda a referência até receber o sinal

    def run(self) -> None:  # executa na thread do pool
        try:
            result = run_job(self.tool_id, self.paths, self.params)
        except BaseException as exc:  # noqa: BLE001 - nada pode vazar para a thread do pool
            self.signals.failed.emit(friendly_error(exc))
            return
        self.signals.finished.emit(result)


class SaveJob(QRunnable):
    """Grava o resultado em disco fora da thread da interface."""

    def __init__(self, path: str | Path, data: bytes) -> None:
        super().__init__()
        self.path = Path(path)
        self.data = data
        self.signals = JobSignals()
        self.setAutoDelete(False)

    def run(self) -> None:
        try:
            self.path.write_bytes(self.data)
        except OSError as exc:
            self.data = b""  # a lista de tarefas vivas não deve reter o resultado
            self.signals.failed.emit(exc.strerror or str(exc) or exc.__class__.__name__)
            return
        self.data = b""
        self.signals.finished.emit(str(self.path))


def start_job(job: QRunnable, pool: QThreadPool | None = None) -> None:
    _KEEP.append(job)
    (pool or QThreadPool.globalInstance()).start(job)
