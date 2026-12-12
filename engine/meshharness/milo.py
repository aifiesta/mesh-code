"""Sign in with Milo: a company's Milo gives this device its own Mesh key.
Contract: Milo's docs/mesh-code-sign-in.md. Why the token lives apart: DECISIONS.md."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import secrets
import socket
import tempfile
import threading
import webbrowser
from typing import Callable
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from .core import config as config_mod

CLIENT_ID = "mesh-code"
WAIT_SECONDS = 300
MAX_HEADER_LINES = 100
_renew_lock = threading.Lock()
# Every write of milo.json or the credentials file, so a late reply can't undo a sign-out.
_files_lock = threading.Lock()
_key_listeners: list[Callable[[str], None]] = []
_signed_out_listeners: list[Callable[[], None]] = []


class SignedOut(Exception):
    """Milo no longer lets this device in (signed out, removed, or left)."""


class SignInFailed(Exception):
    pass


def urls() -> tuple[str, str]:
    """Milo's API and site; raises config.InsecureBaseURL unless https or loopback."""
    return (config_mod._validate_base_url(os.getenv("MILO_API_URL", "https://api.milo.meshapi.ai")),
            config_mod._validate_base_url(os.getenv("MILO_SITE_URL", "https://milo.meshapi.ai")))


def device() -> dict | None:
    try:
        d = json.loads(config_mod.MILO_FILE.read_text())
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and d.get("token") and d.get("api") else None


def active() -> dict | None:
    """The Milo sign-in, unless a key from the environment overrides every stored one."""
    if os.environ.get("MESHAPI_API_KEY") or os.environ.get("MESH_API_KEY"):
        return None
    return device()


def device_name() -> str:
    return socket.gethostname().split(".")[0] or "Mesh Code"


def on_new_key(listener: Callable[[str], None]) -> Callable[[], None]:
    _key_listeners.append(listener)
    return lambda: _key_listeners.remove(listener)


def on_signed_out(listener: Callable[[], None]) -> Callable[[], None]:
    _signed_out_listeners.append(listener)
    return lambda: _signed_out_listeners.remove(listener)


def _save_device(d: dict) -> None:
    config_mod._secure_dir(config_mod.CONFIG_DIR)
    fd, tmp = tempfile.mkstemp(dir=config_mod.CONFIG_DIR, prefix=".milo-")
    try:
        with os.fdopen(fd, "w") as f:   # mkstemp creates it 0600
            json.dump(d, f)
        os.replace(tmp, config_mod.MILO_FILE)
    except BaseException:
        os.unlink(tmp)
        raise


def _forget_unlocked() -> None:
    for path in (config_mod.MILO_FILE, config_mod.CREDENTIALS_FILE):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def forget() -> None:
    with _files_lock:
        _forget_unlocked()


def _body(r: httpx.Response) -> dict:
    try:
        data = r.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _same_device(token: str) -> bool:
    d = device()
    return bool(d) and d["token"] == token


def _check_signed_out(r: httpx.Response, token: str) -> None:
    if r.status_code != 401 or _body(r).get("code") != "device_signed_out":
        return
    with _files_lock:
        if not _same_device(token):
            raise SignedOut()     # already signed out or replaced here; nothing to undo
        _forget_unlocked()
    for listener in list(_signed_out_listeners):
        listener()
    raise SignedOut()


async def sign_in(name: str, on_link: Callable[[str], None] = lambda url: None,
                  open_browser: Callable[[str], object] | None = None,
                  wait: float = WAIT_SECONDS) -> dict:
    """Run the browser approval and store Milo's answer; returns it.
    Raises SignInFailed, TimeoutError, or httpx errors when Milo is unreachable."""
    try:
        api, site = urls()
    except config_mod.InsecureBaseURL as e:
        raise SignInFailed(f"Milo's address must use https: {e}") from None
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    loop = asyncio.get_running_loop()
    answer: asyncio.Future = loop.create_future()

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = (await asyncio.wait_for(reader.readline(), 10)).decode("latin-1")
            for _ in range(MAX_HEADER_LINES):
                if (await asyncio.wait_for(reader.readline(), 10)) in (b"\r\n", b"\n", b""):
                    break
            else:
                return
            parts = line.split(" ")
            target = urlparse(parts[1]) if len(parts) > 2 else None
            query = {k: v[0] for k, v in parse_qs(target.query).items()} if target else {}
            # Anything but this sign-in's own answer is ignored, so a stray local request can't end it.
            if not target or target.path != "/callback" or query.get("state") != state or answer.done():
                writer.write(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                return
            finished: asyncio.Future = loop.create_future()
            answer.set_result((query, finished))
            location = await finished
            writer.write((f"HTTP/1.1 302 Found\r\nLocation: {location}\r\n"
                          "Content-Length: 0\r\nConnection: close\r\n\r\n").encode())
        except (asyncio.TimeoutError, ConnectionError, UnicodeError, ValueError):
            pass
        finally:
            try:
                await writer.drain()
            except ConnectionError:
                pass
            writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    redirect = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/callback"
    link = f"{site}/oauth/authorize?" + urlencode({
        "response_type": "code", "client_id": CLIENT_ID, "redirect_uri": redirect,
        "code_challenge": challenge, "code_challenge_method": "S256",
        "state": state, "device_name": name,
    })
    try:
        on_link(link)
        (open_browser or webbrowser.open)(link)
        query, finished = await asyncio.wait_for(answer, wait)
        try:
            if query.get("error"):
                raise SignInFailed("Sign-in was cancelled in the browser.")
            result = await _exchange(api, query.get("code", ""), verifier, redirect)
            old = device()
            _store(api, site, result)
            if old and old["token"] != result["access_token"]:
                await _sign_out_token(old)   # after storing, so the old token's 401 is ignored
        except BaseException:
            finished.set_result(f"{site}/oauth/signed-in?error=1")
            raise
        finished.set_result(f"{site}/oauth/signed-in")
        return result
    finally:
        server.close()


async def _exchange(api: str, code: str, verifier: str, redirect: str) -> dict:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(f"{api}/oauth/token", json={
            "grant_type": "authorization_code", "code": code, "code_verifier": verifier,
            "client_id": CLIENT_ID, "redirect_uri": redirect,
        })
    body = _body(r)
    if r.status_code != 200 or not body.get("access_token") or not body.get("mesh_api_key"):
        raise SignInFailed(body.get("error_description") or body.get("message")
                           or f"Milo answered HTTP {r.status_code}.")
    if body.get("mesh_base_url"):
        try:
            config_mod._validate_base_url(body["mesh_base_url"])
        except config_mod.InsecureBaseURL:
            await _sign_out_token({"api": api, "token": body["access_token"]})
            raise SignInFailed("Milo gave a Mesh address that isn't https.") from None
    return body


def _store(api: str, site: str, result: dict) -> None:
    with _files_lock:
        _save_device({
            "api": api, "site": site, "token": result["access_token"],
            "gateway": result.get("mesh_base_url") or "", "account": result.get("account") or {},
        })
        config_mod.save_api_key(result["mesh_api_key"])


def gateway_url(d: dict) -> str:
    """Milo's Mesh address as the client's base URL, or '' to keep the default."""
    base = (d.get("gateway") or "").rstrip("/")
    return f"{base}/v1" if base and not base.endswith("/v1") else base


def renew_key(failed_key: str) -> str:
    """A new Mesh key after Mesh refused `failed_key` (an admin rotated it).
    Only the first chat to hit the refusal asks Milo: each ask suspends the key the others hold."""
    with _renew_lock:
        d = active()
        if not d:
            raise SignedOut()
        current = config_mod.load_api_key()
        if current and current != failed_key:
            return current
        r = httpx.post(f"{d['api']}/device/key",
                       headers={"Authorization": f"Bearer {d['token']}"}, timeout=15)
        _check_signed_out(r, d["token"])
        r.raise_for_status()
        key = _body(r)["mesh_api_key"]
        with _files_lock:
            # Signed out or replaced while we asked: what is stored now wins.
            if not _same_device(d["token"]) or config_mod.load_api_key() != current:
                return config_mod.load_api_key()
            config_mod.save_api_key(key)
    for listener in list(_key_listeners):
        listener(key)
    return key


async def refresh_account() -> dict | None:
    """The latest budget and company, or None if Milo can't be reached."""
    d = active()
    if not d:
        return None
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(f"{d['api']}/device/me",
                            headers={"Authorization": f"Bearer {d['token']}"})
    except httpx.HTTPError:
        return None
    _check_signed_out(r, d["token"])
    account = _body(r)
    if r.status_code != 200 or not account:
        return None
    with _files_lock:
        if not _same_device(d["token"]):
            return None
        _save_device({**d, "account": account})
    return account


async def _sign_out_token(d: dict) -> None:
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            await c.post(f"{d['api']}/device/sign-out",
                         headers={"Authorization": f"Bearer {d['token']}"})
    except httpx.HTTPError:
        pass  # Signing out locally still matters when Milo is unreachable.


async def sign_out() -> None:
    d = device()
    if d:
        await _sign_out_token(d)
    forget()
