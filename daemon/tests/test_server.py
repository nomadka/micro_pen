import base64
import json
import sqlite3
import struct
import zlib

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from micropen.bootstrap import ensure_profile
from micropen.server import create_app

TOKEN = "test-token-1234567890"


def tiny_png() -> bytes:
    def chunk(name: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + name
            + data
            + struct.pack(">I", zlib.crc32(name + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    raw = b"\x00\xff\x00\x00"
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MICRO_PEN_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MICRO_PEN_TOKEN", TOKEN)
    ensure_profile(demo=True)
    with TestClient(create_app()) as test_client:
        yield test_client


def auth(ws):
    ws.send_json({"type": "auth", "token": TOKEN})
    hello = ws.receive_json()
    assert hello["type"] == "hello"
    return hello


def test_health_does_not_leak_profile_values(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["profile"]["facts"] > 0
    assert "jane" not in response.text.casefold()
    assert "example.com" not in response.text


def test_host_header_guard(client):
    response = client.get("/health", headers={"host": "evil.example"})
    assert response.status_code == 403


def test_websocket_auth_and_plan(client):
    with client.websocket_connect(
        "/ws", headers={"origin": "chrome-extension://abcdefghijklmnop"}
    ) as ws:
        auth(ws)
        ws.send_json(
            {
                "type": "plan.request",
                "id": "plan-1",
                "payload": {
                    "snapshot": {
                        "url": "https://example.com/apply",
                        "title": "Apply",
                        "fields": [
                            {"id": "email", "kind": "email", "label": "Email address"},
                            {"id": "name", "kind": "text", "label": "Full name"},
                            {"id": "dob", "kind": "date", "label": "Date of birth"},
                            {"id": "terms", "kind": "checkbox", "label": "I agree to the terms"},
                        ],
                    }
                },
            }
        )
        message = ws.receive_json()
        assert message["type"] == "plan.proposed"
        assert message["id"] == "plan-1"
        plan = message["plan"]
        assert plan["session_id"] > 0
        proposals = {item["field_id"]: item for item in plan["proposals"]}
        assert proposals["email"]["value"] == "jane.doe@example.com"
        assert proposals["name"]["value"] == "Jane Ann Doe"
        assert proposals["dob"]["requires_confirmation"] is True
        assert plan["unresolved"][0]["field_id"] == "terms"

        with sqlite3.connect(client.app.state.audit.path) as connection:
            row = connection.execute(
                "SELECT detail FROM events WHERE kind = 'proposal' AND field_key = ?",
                ("identity.date_of_birth",),
            ).fetchone()
        assert row is not None
        detail = json.loads(row[0])
        assert detail["redacted"] is True
        assert detail["value"] is None
        assert "1990-04-12" not in row[0]

        ws.send_json(
            {
                "type": "actions.verified",
                "id": "verify-1",
                "payload": {
                    "session_id": plan["session_id"],
                    "results": [{"field_id": "email", "ok": True, "value": "jane.doe@example.com"}],
                },
            }
        )
        assert ws.receive_json()["type"] == "actions.verified"

        data_url = "data:image/png;base64," + base64.b64encode(tiny_png()).decode()
        ws.send_json(
            {
                "type": "screenshot",
                "id": "shot-1",
                "payload": {"session_id": plan["session_id"], "data_url": data_url},
            }
        )
        saved = ws.receive_json()
        assert saved["type"] == "screenshot.saved"
        assert saved["bytes"] > 0
        assert (client.app.state.audit.path.parent / saved["path"]).is_file()

        ws.send_json({"type": "chat", "id": "chat-1", "payload": {"text": "status"}})
        reply = ws.receive_json()
        assert reply["type"] == "chat.reply"
        assert isinstance(reply["reply"], str)
        assert len(reply["reply"]) > 0


def test_websocket_rejects_bad_token(client):
    with client.websocket_connect(
        "/ws", headers={"origin": "chrome-extension://abcdefghijklmnop"}
    ) as ws:
        ws.send_json({"type": "auth", "token": "wrong"})
        message = ws.receive_json()
        assert message["type"] == "error"
        assert message["error"] == "unauthorized"


def test_websocket_rejects_web_origin(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(
            "/ws", headers={"origin": "https://evil.example"}
        ) as ws:
            ws.send_json({"type": "auth", "token": TOKEN})
            ws.receive_json()


def test_websocket_rejects_bad_host(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(
            "/ws",
            headers={"host": "evil.example", "origin": "chrome-extension://abcdefghijklmnop"},
        ) as ws:
            ws.send_json({"type": "auth", "token": TOKEN})
            ws.receive_json()


def test_profile_set_saves_answer_for_replan(client):
    with client.websocket_connect(
        "/ws", headers={"origin": "chrome-extension://abcdefghijklmnop"}
    ) as ws:
        auth(ws)
        ws.send_json(
            {
                "type": "profile.set",
                "id": "set-1",
                "payload": {"key": "custom.favourite_colour", "value": "Blue"},
            }
        )
        saved = ws.receive_json()
        assert saved["type"] == "profile.set"
        assert saved["ok"] is True
        assert saved["id"] == "set-1"

        ws.send_json(
            {
                "type": "plan.request",
                "id": "plan-2",
                "payload": {
                    "snapshot": {
                        "url": "https://example.com/apply",
                        "title": "Apply",
                        "fields": [
                            {
                                "id": "colour",
                                "label": "Favourite colour",
                                "required": True,
                            }
                        ],
                    }
                },
            }
        )
        plan = ws.receive_json()["plan"]
        assert len(plan["proposals"]) == 1
        assert plan["proposals"][0]["value"] == "Blue"
        assert plan["proposals"][0]["key"] == "custom.favourite_colour"

        ws.send_json(
            {
                "type": "profile.set",
                "id": "set-2",
                "payload": {"key": "schema", "value": "bad"},
            }
        )
        error = ws.receive_json()
        assert error["type"] == "error"
        assert error["id"] == "set-2"

        # The socket stays usable after a rejected write.
        ws.send_json({"type": "ping", "id": "ping-1"})
        assert ws.receive_json()["type"] == "pong"
