"""Utilitários de desktop: ponte de salvamento, servidor local e modo legado pywebview.

O app de desktop padrão é a interface nativa Qt (`livreconvert.gui.app:main`, comando
`livreconvert-app`). Este módulo mantém o modo legado (`main`, pywebview + API local), usado só
se o pywebview estiver instalado, e as funções auxiliares com testes de regressão.
"""

from __future__ import annotations

import base64
import binascii
import os
import re
import socket
import threading
import time
import uuid
import webbrowser
from pathlib import Path
from typing import Any

from livreconvert import __version__

_BAD_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def find_free_port() -> int:
    """Pede ao SO uma porta TCP livre em 127.0.0.1."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def start_server(app: Any, port: int, timeout: float = 15.0):
    """Sobe o uvicorn num thread daemon e espera ficar pronto. Retorna (server, thread)."""
    import uvicorn

    # log_config=None: no executável sem console sys.stdout/stderr são None e o formatter
    # padrão do uvicorn (isatty) quebraria na subida.
    config = uvicorn.Config(
        app, host="127.0.0.1", port=port, log_level="warning", log_config=None
    )
    server = uvicorn.Server(config)

    def _run() -> None:
        try:
            server.run()
        except SystemExit:  # uvicorn chama sys.exit em falha de startup
            pass

    thread = threading.Thread(target=_run, name="livreconvert-server", daemon=True)
    thread.start()
    deadline = time.monotonic() + timeout
    while not server.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            server.should_exit = True
            raise RuntimeError("Não foi possível iniciar o servidor local do LivreConvert.")
        time.sleep(0.05)
    return server, thread


def sanitize_filename(name: object) -> str:
    """Nome de arquivo seguro (sem diretórios, sem caracteres inválidos)."""
    text = str(name or "")
    text = text.replace("\\", "/").split("/")[-1]
    text = _BAD_CHARS.sub("_", text).strip(" .")
    if not text or set(text) <= {"_"}:
        text = "resultado"
    return text[:150]


class Bridge:
    """API exposta ao JavaScript via window.pywebview.api (nunca levanta exceção)."""

    def __init__(self) -> None:
        self._window: Any = None
        self._saves: dict[str, Any] = {}  # token -> arquivo aberto (salvamento em pedaços)

    def set_window(self, window: Any) -> None:
        self._window = window

    def _dialog(self, filename: str) -> str | None:
        import webview

        window = self._window or (webview.windows[0] if webview.windows else None)
        if window is None:
            return None
        dialog_type = getattr(getattr(webview, "FileDialog", None), "SAVE", None)
        if dialog_type is None:  # pywebview < 5.0
            dialog_type = webview.SAVE_DIALOG
        result = window.create_file_dialog(dialog_type, save_filename=filename)
        if not result:
            return None
        if isinstance(result, (list, tuple)):
            result = result[0]
        return str(result)

    def save_file(self, filename: str, b64: str) -> dict:
        try:
            data = base64.b64decode(b64, validate=True)
        except (binascii.Error, ValueError, TypeError):
            return {"saved": False, "path": None, "error": "Dados do arquivo inválidos."}
        try:
            path = self._dialog(sanitize_filename(filename))
            if path is None:
                return {"saved": False, "path": None, "error": None}
            Path(path).write_bytes(data)
            return {"saved": True, "path": path, "error": None}
        except Exception as exc:  # noqa: BLE001 - nada pode vazar para o JS
            return {"saved": False, "path": None, "error": str(exc) or exc.__class__.__name__}

    # Salvamento em pedaços: evita mandar um base64 de 100+ MB numa única chamada JS->Python.
    def save_begin(self, filename: str) -> dict:
        """Abre o diálogo "Salvar como" e o arquivo de destino. Retorna {ok, token, path, error}."""
        try:
            path = self._dialog(sanitize_filename(filename))
            if path is None:
                return {"ok": False, "token": None, "path": None, "error": None}
            token = uuid.uuid4().hex
            self._saves[token] = (open(path, "wb"), path)  # noqa: SIM115
            return {"ok": True, "token": token, "path": path, "error": None}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "token": None, "path": None, "error": str(exc) or exc.__class__.__name__}

    def save_chunk(self, token: str, b64: str) -> dict:
        entry = self._saves.get(token) if isinstance(token, str) else None
        if entry is None:
            return {"ok": False, "error": "Salvamento não iniciado."}
        try:
            entry[0].write(base64.b64decode(b64, validate=True))
            return {"ok": True, "error": None}
        except Exception as exc:  # noqa: BLE001
            self.save_end(token, abort=True)
            if isinstance(exc, (binascii.Error, ValueError, TypeError)):
                return {"ok": False, "error": "Dados do arquivo inválidos."}
            return {"ok": False, "error": str(exc) or exc.__class__.__name__}

    def save_end(self, token: str, abort: bool = False) -> dict:
        entry = self._saves.pop(token, None) if isinstance(token, str) else None
        if entry is None:
            return {"saved": False, "path": None, "error": None if abort else "Salvamento não iniciado."}
        fh, path = entry
        try:
            fh.close()
            if abort:
                Path(path).unlink(missing_ok=True)
                return {"saved": False, "path": None, "error": None}
            return {"saved": True, "path": path, "error": None}
        except Exception as exc:  # noqa: BLE001
            return {"saved": False, "path": None, "error": str(exc) or exc.__class__.__name__}

    def open_folder(self, path: str) -> dict:
        try:
            folder = Path(path)
            folder = folder if folder.is_dir() else folder.parent
            if not folder.is_dir():
                return {"ok": False, "error": "Pasta não encontrada."}
            if hasattr(os, "startfile"):
                os.startfile(str(folder))  # type: ignore[attr-defined]
            else:
                webbrowser.open(folder.as_uri())
            return {"ok": True, "error": None}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def open_url(self, url: str) -> bool:
        """Abre um link http(s) no navegador do sistema."""
        if isinstance(url, str) and url.startswith(("https://", "http://")):
            try:
                return bool(webbrowser.open(url))
            except Exception:  # noqa: BLE001
                return False
        return False

    def app_info(self) -> dict:
        return {"name": "LivreConvert", "version": __version__}


def main() -> None:
    """Modo legado: janela pywebview apontando para a API local. Use `livreconvert-app` (Qt)."""
    try:
        import webview
    except ImportError:
        raise SystemExit(
            "O modo pywebview não está instalado. Use o comando livreconvert-app (interface Qt)."
        ) from None

    from livreconvert.api.app import create_app

    port = find_free_port()
    server, _thread = start_server(create_app(), port)
    try:
        bridge = Bridge()
        window = webview.create_window(
            "LivreConvert",
            f"http://127.0.0.1:{port}/",
            js_api=bridge,
            width=1200,
            height=820,
            min_size=(800, 600),
        )
        bridge.set_window(window)
        webview.start(debug=os.environ.get("LIVRECONVERT_DEBUG") == "1")
    finally:
        server.should_exit = True


if __name__ == "__main__":
    main()
