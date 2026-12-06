"""Bug 101: no executável PyInstaller sem console (console=False) sys.stdout/stderr são None;
o logging padrão do uvicorn chamava ``sys.stdout.isatty()`` e o servidor não subia."""

import subprocess
import sys
import textwrap

import pytest


@pytest.mark.regression
def test_start_server_works_without_stdio():
    code = textwrap.dedent(
        """
        import sys
        sys.stdout = None
        sys.stderr = None
        sys.stdin = None
        import httpx
        from fastapi import FastAPI
        from livreconvert.desktop import find_free_port, start_server

        app = FastAPI()

        @app.get("/ping")
        def ping():
            return {"ok": True}

        port = find_free_port()
        server, thread = start_server(app, port)
        try:
            assert httpx.get(f"http://127.0.0.1:{port}/ping", timeout=5).json() == {"ok": True}
        finally:
            server.should_exit = True
            thread.join(timeout=10)
        """
    )
    r = subprocess.run([sys.executable, "-c", code], check=False, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
