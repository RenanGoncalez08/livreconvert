import base64

import httpx
import pytest
from fastapi import FastAPI

from livreconvert import desktop
from livreconvert.desktop import Bridge, find_free_port, sanitize_filename, start_server


def test_find_free_port_usable():
    import socket

    port = find_free_port()
    assert 1024 <= port <= 65535
    with socket.socket() as s:
        s.bind(("127.0.0.1", port))


def test_start_server_serves_and_stops():
    stub = FastAPI()

    @stub.get("/ping")
    def ping():
        return {"ok": True}

    port = find_free_port()
    server, thread = start_server(stub, port)
    try:
        r = httpx.get(f"http://127.0.0.1:{port}/ping", timeout=5)
        assert r.status_code == 200 and r.json() == {"ok": True}
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    assert not thread.is_alive()


def test_start_server_timeout_raises():
    class Broken:
        async def __call__(self, scope, receive, send):  # pragma: no cover
            pass

    # porta ocupada -> uvicorn encerra sem iniciar
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        with pytest.raises(RuntimeError):
            start_server(Broken(), s.getsockname()[1], timeout=5)


@pytest.mark.parametrize("raw,expected", [
    ("../../etc/passwd", "passwd"),
    ("..\\..\\win\\evil.exe", "evil.exe"),
    ('a:b*c?.pdf', "a_b_c_.pdf"),
    ("", "resultado"),
    ("..", "resultado"),
    (None, "resultado"),
    ("relatório.pdf", "relatório.pdf"),
])
def test_sanitize_filename(raw, expected):
    assert sanitize_filename(raw) == expected


def test_save_file_writes_bytes(tmp_path, monkeypatch):
    target = tmp_path / "out.bin"
    seen = {}

    def fake(self, filename):
        seen["name"] = filename
        return str(target)

    monkeypatch.setattr(Bridge, "_dialog", fake)
    payload = bytes(range(256)) * 10
    r = Bridge().save_file("../x/y.pdf", base64.b64encode(payload).decode())
    assert r == {"saved": True, "path": str(target), "error": None}
    assert target.read_bytes() == payload
    assert seen["name"] == "y.pdf"


def test_save_file_cancel(monkeypatch):
    monkeypatch.setattr(Bridge, "_dialog", lambda self, f: None)
    r = Bridge().save_file("a.pdf", base64.b64encode(b"x").decode())
    assert r == {"saved": False, "path": None, "error": None}


def test_save_file_bad_base64(monkeypatch):
    monkeypatch.setattr(Bridge, "_dialog", lambda self, f: pytest.fail("não deve abrir diálogo"))
    r = Bridge().save_file("a.pdf", "!!!não-é-base64!!!")
    assert r["saved"] is False and r["error"]
    assert Bridge().save_file("a.pdf", None)["error"]


def test_save_file_write_error(tmp_path, monkeypatch):
    monkeypatch.setattr(Bridge, "_dialog", lambda self, f: str(tmp_path / "nope" / "a.pdf"))
    r = Bridge().save_file("a.pdf", base64.b64encode(b"x").decode())
    assert r["saved"] is False and r["error"]


def test_app_info_and_open_url_rejects_bad_scheme():
    b = Bridge()
    assert b.app_info()["version"] == desktop.__version__
    assert b.open_url("file:///etc/passwd") is False
