"""Bug 102: o salvamento mandava o arquivo inteiro em base64 numa única chamada JS->Python
(80 MB viram ~107 MB de string, várias cópias em memória). Agora há save_begin/save_chunk/save_end."""

import base64

import pytest

from livreconvert.desktop import Bridge


@pytest.mark.regression
def test_chunked_save_roundtrip(tmp_path, monkeypatch):
    target = tmp_path / "grande.bin"
    monkeypatch.setattr(Bridge, "_dialog", lambda self, f: str(target))
    b = Bridge()
    begin = b.save_begin("grande.bin")
    assert begin["ok"] and begin["path"] == str(target)
    payload = bytes(range(256)) * 4000
    for i in range(0, len(payload), 300_000):
        r = b.save_chunk(begin["token"], base64.b64encode(payload[i:i + 300_000]).decode())
        assert r["ok"], r
    end = b.save_end(begin["token"])
    assert end == {"saved": True, "path": str(target), "error": None}
    assert target.read_bytes() == payload


@pytest.mark.regression
def test_chunked_save_cancel_and_bad_data(tmp_path, monkeypatch):
    b = Bridge()
    monkeypatch.setattr(Bridge, "_dialog", lambda self, f: None)
    assert b.save_begin("a.pdf") == {"ok": False, "token": None, "path": None, "error": None}
    target = tmp_path / "a.pdf"
    monkeypatch.setattr(Bridge, "_dialog", lambda self, f: str(target))
    begin = b.save_begin("a.pdf")
    r = b.save_chunk(begin["token"], "!!!")
    assert r["ok"] is False and r["error"]
    assert not target.exists()  # abortado: arquivo parcial removido
    assert b.save_chunk("token-inexistente", "AA==")["ok"] is False
    assert b.save_end("token-inexistente")["saved"] is False
    assert b._saves == {}
