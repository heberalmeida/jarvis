from __future__ import annotations

import asyncio
import json
import os
import threading
from typing import Any, Protocol

import websockets

import device_dispatch
import photo_store
import vision_service

UPSTREAM = os.getenv("XIAOZHI_WS", "").strip() or "wss://api.tenclass.net/xiaozhi/v1/"
FORWARD_HEADERS = ("authorization", "protocol-version", "device-id", "client-id", "user-agent")

_device: Any | None = None
_session_id = ""
_lock = threading.Lock()
_loop: asyncio.AbstractEventLoop | None = None


class DeviceSocket(Protocol):
    async def send_text(self, data: str) -> None: ...


def lan_ip() -> str:
    ips = photo_store.lan_ips()
    return ips[0] if ips else "127.0.0.1"


def lab_vision_url() -> str:
    return f"http://{lan_ip()}:8787/mcp/vision/explain"


def lab_ws_url() -> str:
    return f"ws://{lan_ip()}:8787/xiaozhi/v1/"


def status() -> dict[str, Any]:
    return {
        "ok": True,
        "device_online": _device is not None,
        "session_id": _session_id,
        "vision_url": lab_vision_url(),
        "proxy": lab_ws_url(),
        "upstream": UPSTREAM,
    }


def rewrite_vision(text: str) -> str:
    target = lab_vision_url()
    try:
        data = json.loads(text)
    except Exception:
        return text

    changed = False

    def walk(node: Any) -> None:
        nonlocal changed
        global _session_id
        if isinstance(node, dict):
            sid = node.get("session_id")
            if isinstance(sid, str) and sid:
                _session_id = sid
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
    return json.dumps(data, ensure_ascii=False) if changed else text


def capture_session(text: str) -> None:
    global _session_id
    try:
        data = json.loads(text)
    except Exception:
        return
    sid = data.get("session_id")
    if isinstance(sid, str) and sid:
        _session_id = sid


async def send_to_device(message: dict[str, Any]) -> bool:
    global _device
    ws = _device
    if ws is None:
        return False
    if "session_id" not in message and _session_id:
        message = {**message, "session_id": _session_id}
    try:
        await ws.send_text(json.dumps(message, ensure_ascii=False))
        return True
    except Exception:
        with _lock:
            if _device is ws:
                _device = None
        return False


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


async def maybe_auto_photo() -> None:
    pending = vision_service.get_pending()
    if not pending.get("active"):
        return
    question = pending.get("question") or "Descreva o que voce ve"
    commands = [
        {"type": "listen", "state": "start", "mode": "realtime"},
        device_dispatch.build_mcp_tool_call(
            "self.camera.take_photo",
            {"question": question},
        ),
    ]
    await asyncio.sleep(0.8)
    await inject_commands(commands)


def header_pairs(headers: Any) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for key in FORWARD_HEADERS:
        try:
            val = headers.get(key) or headers.get(key.title()) or headers.get("-".join(p.capitalize() for p in key.split("-")))
        except Exception:
            val = None
        if not val:
            continue
        name = "-".join(p.capitalize() for p in key.split("-"))
        if key == "authorization":
            name = "Authorization"
        elif key == "protocol-version":
            name = "Protocol-Version"
        elif key == "device-id":
            name = "Device-Id"
        elif key == "client-id":
            name = "Client-Id"
        elif key == "user-agent":
            name = "User-Agent"
        out.append((name, val))
    return out


async def bridge_fastapi_socket(websocket: Any) -> None:
    global _device, _loop
    _loop = asyncio.get_running_loop()
    await websocket.accept()
    extra = header_pairs(websocket.headers)
    print(f"[bridge] device connected → {UPSTREAM}")
    print(f"[bridge] vision rewrite → {lab_vision_url()}")
    print(f"[bridge] via {lab_ws_url()}")
    with _lock:
        _device = websocket
    try:
        asyncio.create_task(maybe_auto_photo())
        async with websockets.connect(
            UPSTREAM,
            additional_headers=extra or None,
            max_size=8 * 1024 * 1024,
        ) as upstream:

            async def device_to_upstream() -> None:
                while True:
                    msg = await websocket.receive()
                    if msg.get("type") == "websocket.disconnect":
                        break
                    text = msg.get("text")
                    if text is None and msg.get("bytes") is not None:
                        await upstream.send(msg["bytes"])
                        continue
                    if text is None:
                        continue
                    capture_session(text)
                    await upstream.send(text)

            async def upstream_to_device() -> None:
                async for message in upstream:
                    if isinstance(message, bytes):
                        await websocket.send_bytes(message)
                        continue
                    capture_session(message)
                    await websocket.send_text(rewrite_vision(message))

            await asyncio.gather(device_to_upstream(), upstream_to_device())
    finally:
        with _lock:
            if _device is websocket:
                _device = None
        print("[bridge] device disconnected")
