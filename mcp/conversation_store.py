from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
PATH = ROOT / "data" / "conversation.jsonl"
MAX_MESSAGES = 300
_lock = threading.Lock()


def _ensure() -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def add_message(
    role: str,
    text: str,
    *,
    kind: str = "text",
    emotion: str | None = None,
    raw: dict[str, Any] | None = None,
) -> dict[str, Any]:
    text = (text or "").strip()
    if not text and kind != "emotion":
        raise ValueError("empty text")
    _ensure()
    msg = {
        "id": str(uuid.uuid4()),
        "ts": utc_now(),
        "role": role,
        "kind": kind,
        "text": text,
        "emotion": emotion,
        "raw_type": (raw or {}).get("type"),
    }
    with _lock:
        with PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(msg, ensure_ascii=False) + "\n")
        _trim()
    return msg


def _trim() -> None:
    if not PATH.exists():
        return
    lines = PATH.read_text(encoding="utf-8").splitlines()
    if len(lines) <= MAX_MESSAGES:
        return
    PATH.write_text("\n".join(lines[-MAX_MESSAGES:]) + "\n", encoding="utf-8")


def list_messages(limit: int = 80) -> list[dict[str, Any]]:
    _ensure()
    if not PATH.exists():
        return []
    items: list[dict[str, Any]] = []
    for line in PATH.read_text(encoding="utf-8").splitlines()[-limit:]:
        line = line.strip()
        if not line:
            continue
        try:
            items.append(json.loads(line))
        except Exception:
            continue
    items.reverse()
    return items


def latest_id() -> str | None:
    items = list_messages(limit=1)
    return items[0]["id"] if items else None


def clear() -> None:
    _ensure()
    PATH.write_text("", encoding="utf-8")


def ingest_protocol(message: dict[str, Any]) -> dict[str, Any] | None:
    """Parse XiaoZhi WS JSON into a chat message."""
    if not isinstance(message, dict):
        return None
    mtype = message.get("type")
    if mtype == "stt":
        text = str(message.get("text") or "").strip()
        if not text:
            return None
        return add_message("user", text, kind="stt", raw=message)
    if mtype == "tts":
        state = message.get("state")
        text = str(message.get("text") or "").strip()
        if state in {"sentence_start", "sentence_end"} and text:
            return add_message("assistant", text, kind="tts", raw=message)
        return None
    if mtype == "llm":
        emotion = str(message.get("emotion") or "").strip() or None
        text = str(message.get("text") or "").strip()
        if emotion or text:
            return add_message(
                "assistant",
                text or emotion or "",
                kind="emotion",
                emotion=emotion,
                raw=message,
            )
        return None
    return None
