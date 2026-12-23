from __future__ import annotations

import json
import os
from typing import Any
from urllib import error as urlerror
from urllib import request as urlrequest

import photo_store

UPSTREAM_OTA = os.getenv("XIAOZHI_OTA", "https://api.tenclass.net/xiaozhi/ota/").rstrip("/") + "/"
FORCE_WS = os.getenv("PIXEL_FORCE_WS", "1").strip() not in {"0", "false", "False"}


def lan_ip() -> str:
    ips = photo_store.lan_ips()
    return ips[0] if ips else "127.0.0.1"


def lab_ws_url() -> str:
    # Same TCP port as OTA/API (8787) so Windows Firewall already allowing the ESP path keeps working.
    port = os.getenv("PIXEL_WS_PORT", os.getenv("API_PORT", "8787"))
    path = os.getenv("PIXEL_WS_PATH", "/xiaozhi/v1/")
    if not path.startswith("/"):
        path = "/" + path
    if not path.endswith("/"):
        path += "/"
    return f"ws://{lan_ip()}:{port}{path}"


def rewrite_ota_payload(payload: dict[str, Any]) -> dict[str, Any]:
    data = dict(payload)
    ws = data.get("websocket")
    if not isinstance(ws, dict):
        ws = {}
    ws = dict(ws)
    ws["url"] = lab_ws_url()
    if not ws.get("token"):
        ws["token"] = "test-token"
    data["websocket"] = ws
    if FORCE_WS:
        data.pop("mqtt", None)
    return data


def _forward(
    method: str,
    path_suffix: str,
    body: bytes,
    headers: dict[str, str],
) -> tuple[int, bytes, str]:
    url = UPSTREAM_OTA.rstrip("/") + "/" + path_suffix.lstrip("/")
    if path_suffix in {"", "/"}:
        url = UPSTREAM_OTA
    fwd_headers = {
        "Content-Type": headers.get("content-type") or headers.get("Content-Type") or "application/json",
        "Device-Id": headers.get("device-id") or headers.get("Device-Id") or "",
        "Client-Id": headers.get("client-id") or headers.get("Client-Id") or "",
        "User-Agent": headers.get("user-agent") or headers.get("User-Agent") or "pixel-lab-ota",
        "Accept-Language": headers.get("accept-language") or headers.get("Accept-Language") or "en-US",
        "Activation-Version": headers.get("activation-version") or headers.get("Activation-Version") or "1",
    }
    serial = headers.get("serial-number") or headers.get("Serial-Number")
    if serial:
        fwd_headers["Serial-Number"] = serial

    req = urlrequest.Request(url, data=body if method.upper() != "GET" else None, method=method.upper(), headers=fwd_headers)
    try:
        with urlrequest.urlopen(req, timeout=25) as resp:
            raw = resp.read()
            ctype = resp.headers.get("Content-Type", "application/json")
            return resp.status, raw, ctype
    except urlerror.HTTPError as exc:
        raw = exc.read() if exc.fp else b""
        ctype = exc.headers.get("Content-Type", "application/json") if exc.headers else "application/json"
        return exc.code, raw, ctype


def proxy_check(body: bytes, headers: dict[str, str]) -> tuple[int, Any]:
    status, raw, _ = _forward("POST" if body else "GET", "", body, headers)
    if status != 200:
        try:
            return status, json.loads(raw.decode("utf-8"))
        except Exception:
            return status, {"error": raw.decode("utf-8", errors="replace")}
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        return 502, {"error": "invalid upstream ota json"}
    if not isinstance(payload, dict):
        return 502, {"error": "ota payload not object"}
    return 200, rewrite_ota_payload(payload)


def proxy_activate(body: bytes, headers: dict[str, str]) -> tuple[int, Any]:
    status, raw, _ = _forward("POST" if body else "GET", "activate", body, headers)
    try:
        return status, json.loads(raw.decode("utf-8"))
    except Exception:
        return status, {"raw": raw.decode("utf-8", errors="replace")}
