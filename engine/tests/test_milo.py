"""Sign in with Milo, against a fake Milo that checks PKCE like the real one."""
import asyncio
import base64
import hashlib
import json
import stat
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import httpx
import pytest
from fake_gateway import sse_turn

from meshharness import milo
from meshharness.core import config as config_mod
from fastapi.testclient import TestClient

from meshharness.protocol import Event, Request
from meshharness.server import Engine, create_app

ACCOUNT = {"company": "Zesto", "department": "Marketing", "leftUsd": 82, "totalUsd": 120,
           "providers": ["anthropic"], "defaultModel": "anthropic/claude-sonnet-4.5", "canRequest": True}


class FakeMilo:
    def __init__(self):
        self.challenges: dict[str, str] = {}
        self.calls: list[str] = []
        self.next_key = "rsk_from_milo_1"
        self.signed_out = False
        self.mesh_base_url = "http://127.0.0.1:9"
        self.before_reply = lambda: None   # runs while a device call is in flight
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body=None):
                raw = json.dumps(body).encode() if body is not None else b""
                self.send_response(code)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _device_ok(self):
                return (not outer.signed_out
                        and self.headers.get("authorization") == "Bearer milo_dt_test")

            def do_GET(self):
                outer.calls.append(f"GET {self.path}")
                outer.before_reply()
                if self.path == "/device/me":
                    return self._send(200, ACCOUNT) if self._device_ok() else self._send(401, {"code": "device_signed_out"})
                self._send(404, {})

            def do_POST(self):
                outer.calls.append(f"POST {self.path}")
                body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
                if self.path == "/oauth/token":
                    challenge = outer.challenges.pop(body.get("code"), None)
                    proof = base64.urlsafe_b64encode(hashlib.sha256(
                        body.get("code_verifier", "").encode()).digest()).rstrip(b"=").decode()
                    if challenge is None or proof != challenge:
                        return self._send(400, {"error": "invalid_grant", "error_description": "That sign-in expired."})
                    return self._send(200, {"access_token": "milo_dt_test", "token_type": "Bearer",
                                            "mesh_api_key": outer.next_key, "mesh_key_id": "k1",
                                            "mesh_base_url": outer.mesh_base_url, "account": ACCOUNT})
                outer.before_reply()
                if not self._device_ok():
                    return self._send(401, {"code": "device_signed_out"})
                if self.path == "/device/key":
                    return self._send(200, {"mesh_api_key": outer.next_key, "mesh_key_id": "k2"})
                if self.path == "/device/sign-out":
                    outer.signed_out = True
                    return self._send(204)
                self._send(404, {})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def approve(self, link: str, seen: dict, *, cancel=False, stray=False) -> None:
        """Play the person on Milo's authorize page, recording what the browser saw in `seen`."""
        q = {k: v[0] for k, v in parse_qs(urlparse(link).query).items()}

        def browser():
            if stray:
                seen["stray"] = httpx.get(q["redirect_uri"] + "?" + urlencode({"code": "x", "state": "wrong"})).status_code
            if cancel:
                params = {"error": "access_denied", "state": q["state"]}
            else:
                self.challenges["code1"] = q["code_challenge"]
                params = {"code": "code1", "state": q["state"]}
            r = httpx.get(q["redirect_uri"] + "?" + urlencode(params))
            seen["status"], seen["location"] = r.status_code, r.headers.get("location")

        t = threading.Thread(target=browser)
        t.start()
        seen["thread"] = t
        seen["query"] = q

    def close(self):
        self.server.shutdown()


@pytest.fixture
def fake_milo(monkeypatch):
    m = FakeMilo()
    monkeypatch.setenv("MILO_API_URL", m.url)
    monkeypatch.setenv("MILO_SITE_URL", "https://site.test")
    yield m
    m.close()


def _sign_in(fake_milo, **approve):
    seen = {}
    result = asyncio.run(milo.sign_in(
        "Test laptop", open_browser=lambda link: fake_milo.approve(link, seen, **approve)))
    seen["thread"].join(5)
    return result, seen


def test_sign_in_stores_the_device_token_apart_from_the_key(fake_milo):
    result, seen = _sign_in(fake_milo)
    assert result["mesh_api_key"] == "rsk_from_milo_1"
    assert seen["query"]["client_id"] == "mesh-code"
    assert seen["query"]["device_name"] == "Test laptop"
    assert seen["status"] == 302 and seen["location"] == "https://site.test/oauth/signed-in"
    assert config_mod.load_api_key() == "rsk_from_milo_1"
    stored = config_mod.MILO_FILE.read_text()
    assert "milo_dt_test" in stored and "rsk_" not in stored
    assert stat.S_IMODE(config_mod.MILO_FILE.stat().st_mode) == 0o600
    assert milo.gateway_url(milo.device()) == "http://127.0.0.1:9/v1"


def test_a_stray_callback_does_not_end_the_sign_in(fake_milo):
    result, seen = _sign_in(fake_milo, stray=True)
    assert seen["stray"] == 404
    assert result["access_token"] == "milo_dt_test"


def test_cancel_in_the_browser_fails_and_says_so_on_the_page(fake_milo):
    with pytest.raises(milo.SignInFailed):
        _sign_in(fake_milo, cancel=True)
    assert milo.device() is None and config_mod.load_api_key() == ""


def test_nobody_approving_times_out(fake_milo):
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(milo.sign_in("Test laptop", open_browser=lambda link: None, wait=0.2))


def test_renew_asks_milo_once_and_tells_listeners(fake_milo):
    _sign_in(fake_milo)
    heard = []
    milo.on_new_key(heard.append)
    fake_milo.next_key = "rsk_from_milo_2"
    assert milo.renew_key("rsk_from_milo_1") == "rsk_from_milo_2"
    # A second chat still holding the old key gets the new one without a second ask.
    assert milo.renew_key("rsk_from_milo_1") == "rsk_from_milo_2"
    assert fake_milo.calls.count("POST /device/key") == 1
    assert heard[-1] == "rsk_from_milo_2"
    milo._key_listeners.remove(heard.append)


def test_a_signed_out_device_forgets_everything(fake_milo):
    _sign_in(fake_milo)
    fake_milo.signed_out = True
    with pytest.raises(milo.SignedOut):
        milo.renew_key("rsk_from_milo_1")
    assert milo.device() is None and config_mod.load_api_key() == ""


def test_account_refresh_and_sign_out(fake_milo):
    _sign_in(fake_milo)
    assert asyncio.run(milo.refresh_account())["company"] == "Zesto"
    asyncio.run(milo.sign_out())
    assert "POST /device/sign-out" in fake_milo.calls
    assert milo.device() is None and config_mod.load_api_key() == ""


def test_a_chat_carries_on_after_an_admin_rotates_the_key(fake_milo, harness, gateway):
    _sign_in(fake_milo)
    fake_milo.next_key = "rsk_from_milo_2"
    gateway.script(['__status__:401:{"error": {"message": "invalid api key"}}'], sse_turn("Hello."))
    h = harness(api_key="rsk_from_milo_1")
    h.session.submit("hi")
    h.wait_for(Event.TURN_FINISHED)
    assert not h.of(Event.ERROR)
    assert [x.get("authorization") for x in gateway.headers] == [
        "Bearer rsk_from_milo_1", "Bearer rsk_from_milo_2"]


def _until(ws, want):
    for _ in range(400):
        ev = json.loads(ws.receive_text())
        if ev.get("type") == want:
            return ev["data"]
    raise AssertionError(f"never saw {want}")


def test_the_window_signs_in_and_out_with_milo(fake_milo, gateway, monkeypatch):
    monkeypatch.setenv("MESHAPI_BASE_URL", gateway.base_url)
    seen = {}
    monkeypatch.setattr(milo.webbrowser, "open", lambda link: fake_milo.approve(link, seen))
    with TestClient(create_app(Engine(token="t"))) as client, client.websocket_connect("/ws?token=t") as ws:
        assert json.loads(ws.receive_text())["data"]["has_key"] is False
        ws.send_text(json.dumps({"type": Request.MILO_SIGN_IN}))
        assert _until(ws, Event.MILO_LINK)["url"].startswith("https://site.test/oauth/authorize?")
        done = _until(ws, "key.result")
        seen["thread"].join(5)
        assert done["ok"] is True
        assert done["profile"]["key_source"] == "Milo"
        assert done["profile"]["milo"]["company"] == "Zesto"
        assert done["profile"]["account_url"] == "https://site.test/member"

        ws.send_text(json.dumps({"type": Request.CLEAR_KEY}))
        out = _until(ws, "key.result")
        assert out["cleared"] is True and out["ok"] is False
        assert "POST /device/sign-out" in fake_milo.calls
        assert milo.device() is None


def test_an_insecure_milo_address_is_refused(monkeypatch):
    monkeypatch.setenv("MILO_API_URL", "http://milo.corp.example")
    with pytest.raises(milo.SignInFailed):
        asyncio.run(milo.sign_in("Test laptop", open_browser=lambda link: None, wait=0.2))


def test_an_insecure_mesh_address_from_milo_stores_nothing(fake_milo):
    fake_milo.mesh_base_url = "http://mesh.staging.example:8080"
    with pytest.raises(milo.SignInFailed):
        _sign_in(fake_milo)
    assert milo.device() is None and config_mod.load_api_key() == ""
    assert "POST /device/sign-out" in fake_milo.calls


def test_the_mesh_address_prefers_the_environment_then_milo(fake_milo, monkeypatch):
    monkeypatch.delenv("MESHAPI_BASE_URL", raising=False)
    _sign_in(fake_milo)
    assert config_mod.load_config()["base_url"] == "http://127.0.0.1:9/v1"
    monkeypatch.setenv("MESHAPI_BASE_URL", "https://api.example.test/v1")
    assert config_mod.load_config()["base_url"] == "https://api.example.test/v1"


def test_cancel_in_the_app_ends_the_wait(fake_milo, gateway, monkeypatch):
    monkeypatch.setenv("MESHAPI_BASE_URL", gateway.base_url)
    monkeypatch.setattr(milo.webbrowser, "open", lambda link: None)
    with TestClient(create_app(Engine(token="t"))) as client, client.websocket_connect("/ws?token=t") as ws:
        ws.receive_text()
        ws.send_text(json.dumps({"type": Request.MILO_SIGN_IN}))
        _until(ws, Event.MILO_LINK)
        ws.send_text(json.dumps({"type": Request.MILO_CANCEL}))
        assert _until(ws, "key.result")["detail"] == "Sign-in cancelled."


def test_pasting_a_key_signs_the_milo_device_out(fake_milo, gateway, monkeypatch):
    monkeypatch.setenv("MESHAPI_BASE_URL", gateway.base_url)
    _sign_in(fake_milo)
    with TestClient(create_app(Engine(token="t"))) as client, client.websocket_connect("/ws?token=t") as ws:
        ws.receive_text()
        ws.send_text(json.dumps({"type": Request.SAVE_KEY, "key": "rsk_my_own"}))
        assert _until(ws, "key.result")["ok"] is True
    assert "POST /device/sign-out" in fake_milo.calls
    assert milo.device() is None and config_mod.load_api_key() == "rsk_my_own"


def test_milo_signing_the_device_out_clears_the_key_everywhere(fake_milo, gateway, monkeypatch):
    monkeypatch.setenv("MESHAPI_BASE_URL", gateway.base_url)
    _sign_in(fake_milo)
    fake_milo.signed_out = True
    engine = Engine(token="t")
    assert engine.cfg["api_key"] == "rsk_from_milo_1"
    with TestClient(create_app(engine)):     # the budget check runs at start and gets 401
        for _ in range(200):
            if engine.cfg["api_key"] == "":
                break
            time.sleep(0.02)
    assert engine.cfg["api_key"] == "" and milo.device() is None


def test_a_chat_stops_cleanly_when_milo_signed_the_device_out(fake_milo, harness, gateway):
    _sign_in(fake_milo)
    fake_milo.signed_out = True
    gateway.script(['__status__:401:{"error": {"message": "invalid api key"}}'])
    h = harness(api_key="rsk_from_milo_1")
    h.session.submit("hi")
    err = h.wait_for(Event.ERROR)
    assert err["data"]["fatal"] is True
    assert "signed this device out" in err["data"]["message"]


def test_a_late_key_does_not_undo_a_sign_out(fake_milo):
    _sign_in(fake_milo)
    fake_milo.next_key = "rsk_from_milo_2"
    fake_milo.before_reply = milo.forget          # the person signs out while Milo answers
    assert milo.renew_key("rsk_from_milo_1") == ""
    assert milo.device() is None and config_mod.load_api_key() == ""


def test_a_late_account_does_not_undo_a_sign_out(fake_milo):
    _sign_in(fake_milo)
    fake_milo.before_reply = milo.forget
    assert asyncio.run(milo.refresh_account()) is None
    assert milo.device() is None


def test_an_old_tokens_refusal_keeps_a_newer_sign_in(fake_milo):
    _sign_in(fake_milo)
    newer = {**milo.device(), "token": "milo_dt_newer"}

    def sign_in_again():
        milo._save_device(newer)
        fake_milo.signed_out = True
    fake_milo.before_reply = sign_in_again
    with pytest.raises(milo.SignedOut):
        milo.renew_key("rsk_from_milo_1")
    assert milo.device()["token"] == "milo_dt_newer"
    assert config_mod.load_api_key() == "rsk_from_milo_1"


def test_a_pasted_key_is_checked_on_the_default_gateway(fake_milo, gateway, monkeypatch):
    monkeypatch.delenv("MESHAPI_BASE_URL", raising=False)
    monkeypatch.setitem(config_mod.DEFAULT_CONFIG, "base_url", gateway.base_url)
    _sign_in(fake_milo)                           # Milo's gateway, 127.0.0.1:9, answers nothing
    with TestClient(create_app(Engine(token="t"))) as client, client.websocket_connect("/ws?token=t") as ws:
        ws.receive_text()
        ws.send_text(json.dumps({"type": Request.SAVE_KEY, "key": "rsk_my_own"}))
        assert _until(ws, "key.result")["ok"] is True
