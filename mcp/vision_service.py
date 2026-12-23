from __future__ import annotations

import json
import os
import re
import threading
from typing import Any
from urllib import error, request

import conversation_store
import photo_store
import tools_core

FORWARD_URL = os.getenv("VISION_FORWARD_URL", "https://api.xiaozhi.me/vision/explain").strip()
_pending_lock = threading.Lock()
_pending: dict[str, Any] = {"active": False, "question": "", "ts": None}


def get_pending() -> dict[str, Any]:
    with _pending_lock:
        return dict(_pending)


def set_pending(question: str, active: bool = True) -> dict[str, Any]:
    with _pending_lock:
        _pending["active"] = active
        _pending["question"] = question or ""
        _pending["ts"] = tools_core.utc_now() if active else None
        return dict(_pending)


def clear_pending() -> None:
    set_pending("", active=False)


def _extract_jpeg(data: bytes) -> bytes | None:
    start = data.find(b"\xff\xd8\xff")
    if start < 0:
        return None
    end = data.rfind(b"\xff\xd9")
    if end < start:
        return None
    return data[start : end + 2]


def parse_multipart(body: bytes, content_type: str) -> tuple[str, bytes]:
    question = ""
    file_bytes = b""
    m = re.search(r"boundary=([^;]+)", content_type or "", flags=re.I)
    if not m:
        jpeg = _extract_jpeg(body)
        return "", jpeg or body
    boundary = m.group(1).strip().strip('"')
    raw_boundary = boundary.encode("utf-8", "ignore")
    parts = body.split(b"--" + raw_boundary)
    for part in parts:
        if b"Content-Disposition" not in part:
            continue
        header, _, payload = part.partition(b"\r\n\r\n")
        if not payload:
            continue
        payload = payload.rstrip(b"\r\n")
        if payload.endswith(b"--"):
            payload = payload[:-2].rstrip(b"\r\n")
        header_txt = header.decode("utf-8", "ignore")
        if 'name="question"' in header_txt:
            question = payload.decode("utf-8", "ignore").strip()
        elif 'name="file"' in header_txt or "filename=" in header_txt:
            file_bytes = payload
    if not file_bytes:
        jpeg = _extract_jpeg(body)
        if jpeg:
            file_bytes = jpeg
    return question, file_bytes


def forward_vision(
    body: bytes,
    *,
    content_type: str,
    authorization: str = "",
    device_id: str = "",
    client_id: str = "",
) -> dict[str, Any] | None:
    if not FORWARD_URL:
        return None
    headers = {
        "Content-Type": content_type or "application/octet-stream",
        "User-Agent": "PixelLab-VisionMirror/1.0",
    }
    if authorization:
        headers["Authorization"] = authorization
    if device_id:
        headers["Device-Id"] = device_id
    if client_id:
        headers["Client-Id"] = client_id
    req = request.Request(FORWARD_URL, data=body, headers=headers, method="POST")
    try:
        with request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8", "ignore")
            try:
                return json.loads(raw)
            except Exception:
                return {"success": True, "response": raw}
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")
        return {"success": False, "response": detail or str(exc), "status": exc.code}
    except Exception as exc:
        return {"success": False, "response": str(exc)}


def handle_upload(
    body: bytes,
    *,
    content_type: str = "",
    question: str = "",
    authorization: str = "",
    device_id: str = "",
    client_id: str = "",
    source: str = "device",
) -> dict[str, Any]:
    parsed_q, file_bytes = parse_multipart(body, content_type)
    q = (question or parsed_q or "descreva a imagem").strip()
    if not file_bytes:
        raise ValueError("missing image file")

    meta = photo_store.save_photo(
        file_bytes,
        question=q,
        source=source,
        device_id=device_id,
        client_id=client_id,
    )
    clear_pending()

    forwarded = forward_vision(
        body if b"Content-Disposition" in body else body,
        content_type=content_type or "application/octet-stream",
        authorization=authorization,
        device_id=device_id,
        client_id=client_id,
    )

    if forwarded and forwarded.get("response"):
        reply = str(forwarded.get("response"))
        success = bool(forwarded.get("success", True))
    elif forwarded and forwarded.get("text"):
        reply = str(forwarded.get("text"))
        success = True
    else:
        reply = (
            f"Foto recebida no Pixel Lab ({meta['bytes']} bytes). "
            f"A imagem ja aparece na aplicacao. Pergunta: {q}"
        )
        success = True

    try:
        conversation_store.add_message("assistant", reply, kind="vision", raw={"photo_id": meta["id"]})
    except Exception:
        pass

    return {
        "success": success,
        "action": "RESPONSE",
        "response": reply,
        "photo": meta,
        "forwarded": bool(forwarded and forwarded.get("success", True)),
    }
