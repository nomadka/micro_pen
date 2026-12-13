import os

from micropen.runtime import load_or_create_token, read_runtime, write_runtime


def test_token_is_created_once(tmp_path, monkeypatch):
    monkeypatch.setenv("MICRO_PEN_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("MICRO_PEN_TOKEN", raising=False)

    token = load_or_create_token()
    assert len(token) >= 32
    assert load_or_create_token() == token
    data = read_runtime()
    assert data is not None
    assert data["token"] == token

    if os.name == "posix":
        mode = (tmp_path / "runtime.json").stat().st_mode & 0o777
        assert mode == 0o600


def test_env_token_override(tmp_path, monkeypatch):
    monkeypatch.setenv("MICRO_PEN_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MICRO_PEN_TOKEN", "fixed-test-token")
    assert load_or_create_token() == "fixed-test-token"


def test_write_and_read_runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("MICRO_PEN_DATA_DIR", str(tmp_path))
    write_runtime(8765, "abc123")
    data = read_runtime()
    assert data is not None
    assert data["port"] == 8765
    assert data["token"] == "abc123"
