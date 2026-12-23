"""
Device bridge: proxies ESP <-> XiaoZhi cloud, rewrites vision URL,
and injects control commands (volume/brightness/listen) from Pixel Lab.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib import request as urlrequest

import websockets
from dotenv import load_dotenv

import device_dispatch
import photo_store

CHAT_INGEST_URL = os.getenv("PIXEL_CHAT_INGEST", "http://127.0.0.1:8787/api/chat/ingest")

load_dotenv()

LISTEN_HOST = os.getenv("VISION_PROXY_HOST", "0.0.0.0")
LISTEN_PORT = int(os.getenv("VISION_PROXY_PORT", "8765"))
INJECT_PORT = int(os.getenv("VISION_INJECT_PORT", "8766"))
UPSTREAM = os.getenv("XIAOZHI_WS", "").strip() or "wss://api.tenclass.net/xiaozhi/v1/"
FORWARD_HEADERS = ("Authorization", "Protocol-Version", "Device-Id", "Client-Id", "User-Agent")

_device_ws = None
_session_id = ""
_loop: asyncio.AbstractEventLoop | None = None
_lock = threading.Lock()


def lan_ip() -> str:
    ips = photo_store.lan_ips()
    return ips[0] if ips else "127.0.0.1"


def lab_vision_url() -> str:
    return f"http://{lan_ip()}:8787/mcp/vision/explain"


def rewrite_vision(text: str) -> str:
    target = lab_vision_url()
    try:
        data = json.loads(text)
    except Exception:
        return text

    changed = False

    def walk(node):
        nonlocal changed
        if isinstance(node, dict):
            if "session_id" in node and isinstance(node["session_id"], str) and node["session_id"]:
                global _session_id
                _session_id = node["session_id"]
            vision = node.get("vision")
            if isinstance(vision, dict) and vision.get("url") != target:
                vision["url"] = target
                changed = True
            caps = node.get("clientCapabilities")
            if isinstance(caps, dict):
                ext = caps.get("extensions")
                if isinstance(ext, dict):
                    xz = ext.get("me.xiaozhi/vision")
                    if isinstance(xz, dict) and xz.get("url") != target:
                        xz["url"] = target
                        changed = True
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    if changed:
        return json.dumps(data, ensure_ascii=False)

    def repl(match: re.Match[str]) -> str:
        return match.group(1) + target + match.group(3)

    new_text, n = re.subn(
        r'("url"\s*:\s*")(https?://[^"]*vision[^"]*)(")',
        repl,
        text,
        flags=re.I,
    )
    return new_text if n else text


def capture_session(text: str) -> None:
    global _session_id
    try:
        data = json.loads(text)
    except Exception:
        return
    sid = data.get("session_id")
    if isinstance(sid, str) and sid:
        _session_id = sid


def forward_chat(text: str) -> None:
    try:
        data = json.loads(text)
    except Exception:
        return
    if not isinstance(data, dict):
        return
    if data.get("type") not in {"stt", "tts", "llm"}:
        return
    if data.get("type") == "tts" and data.get("state") not in {"sentence_start", "sentence_end"}:
        return

    def _post() -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        req = urlrequest.Request(
            CHAT_INGEST_URL,
            data=raw,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urlrequest.urlopen(req, timeout=2)
        except Exception:
            pass

    threading.Thread(target=_post, name="chat-ingest", daemon=True).start()


async def send_to_device(message: dict[str, Any]) -> bool:
    ws = _device_ws
    if ws is None:
        return False
    if "session_id" not in message and _session_id:
        message = {**message, "session_id": _session_id}
    await ws.send(json.dumps(message, ensure_ascii=False))
    return True


async def inject_commands(commands: list[dict[str, Any]]) -> dict[str, Any]:
    sent = 0
    errors: list[str] = []
    for cmd in commands:
        ok = await send_to_device(cmd)
        if ok:
            sent += 1
        else:
            errors.append("device offline")
            break
    return {"ok": sent > 0, "sent": sent, "session_id": _session_id, "errors": errors}


def start_inject_server(loop: asyncio.AbstractEventLoop) -> None:
    class Handler(BaseHTTPRequestHandler):
        def _json(self, code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):  # noqa: N802
            if self.path.startswith("/status"):
                self._json(
                    200,
                    {
                        "ok": True,
                        "device_online": _device_ws is not None,
                        "session_id": _session_id,
                        "vision_url": lab_vision_url(),
                        "proxy": f"ws://{lan_ip()}:{LISTEN_PORT}/",
                    },
                )
                return
            self._json(404, {"ok": False, "error": "not found"})

        def do_POST(self):  # noqa: N802
            if self.path != "/inject":
                self._json(404, {"ok": False, "error": "not found"})
                return
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length) if length else b"{}"
            try:
                data = json.loads(body.decode("utf-8"))
                commands = data.get("commands") or []
            except Exception:
                self._json(400, {"ok": False, "error": "bad json"})
                return
            fut = asyncio.run_coroutine_threadsafe(inject_commands(commands), loop)
            try:
                result = fut.result(timeout=3)
            except Exception as exc:
                result = {"ok": False, "error": str(exc)}
            self._json(200 if result.get("ok") else 503, result)

        def log_message(self, fmt: str, *args) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", INJECT_PORT), Handler)
    thread = threading.Thread(target=server.serve_forever, name="inject-http", daemon=True)
    thread.start()
    print(f"[bridge] inject API http://127.0.0.1:{INJECT_PORT}/inject")


async def drain_queue():
    while True:
        items = device_dispatch.pop_pending(limit=5)
        for item in items:
            await inject_commands(item.get("commands") or [])
        await asyncio.sleep(0.4)


async def pipe(src, dst, *, rewrite: bool = False, track_session: bool = False, mirror_chat: bool = False):
    try:
        async for message in src:
            if isinstance(message, str):
                if track_session:
                    capture_session(message)
                if mirror_chat:
                    forward_chat(message)
                if rewrite:
                    message = rewrite_vision(message)
            await dst.send(message)
    except Exception:
        pass


def device_upstream_headers(device_ws) -> list[tuple[str, str]]:
    headers: list[tuple[str, str]] = []
    req = getattr(device_ws, "request", None)
    raw = getattr(req, "headers", None) if req is not None else None
    if raw is None:
        return headers
    for key in FORWARD_HEADERS:
        try:
            val = raw.get(key)
        except Exception:
            val = None
        if val:
            headers.append((key, val))
    return headers


async def handler(device_ws):
    global _device_ws
    extra = device_upstream_headers(device_ws)
    print(f"[bridge] device connected → {UPSTREAM}")
    print(f"[bridge] vision rewrite → {lab_vision_url()}")
    print(f"[bridge] fwd headers → {[k for k, _ in extra]}")
    with _lock:
        _device_ws = device_ws
    try:
        async with websockets.connect(
            UPSTREAM,
            additional_headers=extra or None,
            max_size=8 * 1024 * 1024,
        ) as upstream:
            await asyncio.gather(
                pipe(device_ws, upstream, rewrite=False, track_session=True, mirror_chat=False),
                pipe(upstream, device_ws, rewrite=True, track_session=True, mirror_chat=True),
            )
    finally:
        with _lock:
            if _device_ws is device_ws:
                _device_ws = None
        print("[bridge] device disconnected")


async def main():
    global _loop
    _loop = asyncio.get_running_loop()
    start_inject_server(_loop)
    asyncio.create_task(drain_queue())
    print(f"[bridge] listen ws://{LISTEN_HOST}:{LISTEN_PORT}/")
    print(f"[bridge] LAN ws://{lan_ip()}:{LISTEN_PORT}/")
    async with websockets.serve(handler, LISTEN_HOST, LISTEN_PORT, max_size=8 * 1024 * 1024):
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
