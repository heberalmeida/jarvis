from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
EVENTS_PATH = ROOT / "data" / "events.jsonl"
HEARTBEAT_PATH = ROOT / "data" / "bridge.heartbeat"
MAX_EVENTS = 400

_lock = threading.Lock()


def _ensure_data_dir() -> None:
    EVENTS_PATH.parent.mkdir(parents=True, exist_ok=True)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def touch_heartbeat(source: str = "mcp") -> None:
    _ensure_data_dir()
    payload = {"ts": utc_now(), "source": source}
    HEARTBEAT_PATH.write_text(json.dumps(payload), encoding="utf-8")


def read_heartbeat() -> dict[str, Any] | None:
    if not HEARTBEAT_PATH.exists():
        return None
    try:
        return json.loads(HEARTBEAT_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def bridge_status(max_age_sec: float = 12.0) -> dict[str, Any]:
    hb = read_heartbeat()
    if not hb or "ts" not in hb:
        return {"online": False, "age_sec": None, "last": None}
    try:
        last = datetime.fromisoformat(hb["ts"])
        age = (datetime.now(timezone.utc) - last).total_seconds()
    except Exception:
        return {"online": False, "age_sec": None, "last": hb}
    return {
        "online": age <= max_age_sec,
        "age_sec": round(age, 1),
        "last": hb,
    }


def log_event(tool: str, source: str, args: dict[str, Any], result: Any, ms: float, error: str | None = None) -> dict[str, Any]:
    _ensure_data_dir()
    event = {
        "id": str(uuid.uuid4()),
        "ts": utc_now(),
        "tool": tool,
        "source": source,
        "args": args,
        "result": result,
        "ms": round(ms, 1),
        "error": error,
    }
    with _lock:
        with EVENTS_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
        _trim_events()
    return event


def _trim_events() -> None:
    if not EVENTS_PATH.exists():
        return
    lines = EVENTS_PATH.read_text(encoding="utf-8").splitlines()
    if len(lines) <= MAX_EVENTS:
        return
    EVENTS_PATH.write_text("\n".join(lines[-MAX_EVENTS:]) + "\n", encoding="utf-8")


def read_events(limit: int = 80) -> list[dict[str, Any]]:
    if not EVENTS_PATH.exists():
        return []
    lines = EVENTS_PATH.read_text(encoding="utf-8").splitlines()
    events: list[dict[str, Any]] = []
    for line in lines[-limit:]:
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except Exception:
            continue
    events.reverse()
    return events


def stats() -> dict[str, Any]:
    events = read_events(limit=MAX_EVENTS)
    by_tool: dict[str, int] = {}
    by_source: dict[str, int] = {}
    errors = 0
    total_ms = 0.0
    for e in events:
        by_tool[e.get("tool", "?")] = by_tool.get(e.get("tool", "?"), 0) + 1
        by_source[e.get("source", "?")] = by_source.get(e.get("source", "?"), 0) + 1
        if e.get("error"):
            errors += 1
        total_ms += float(e.get("ms") or 0)
    return {
        "total": len(events),
        "errors": errors,
        "avg_ms": round(total_ms / len(events), 1) if events else 0,
        "by_tool": by_tool,
        "by_source": by_source,
        "bridge": bridge_status(),
    }


def run_tool(tool: str, source: str, **kwargs: Any) -> dict[str, Any]:
    started = time.perf_counter()
    touch_heartbeat(source)
    try:
        if tool == "ping":
            result = {
                "ok": True,
                "ts": utc_now(),
                "service": "xiaozhi-test-tools",
            }
        elif tool == "echo":
            text = str(kwargs.get("text", ""))
            if not text:
                raise ValueError("text is required")
            result = {"echo": text}
        elif tool == "get_time":
            now_local = datetime.now().astimezone()
            now_utc = datetime.now(timezone.utc)
            result = {
                "local": now_local.isoformat(),
                "utc": now_utc.isoformat(),
                "timezone": str(now_local.tzinfo),
            }
        elif tool == "add_numbers":
            a = int(kwargs["a"])
            b = int(kwargs["b"])
            if not (-1_000_000 <= a <= 1_000_000 and -1_000_000 <= b <= 1_000_000):
                raise ValueError("Each input must be between -1000000 and 1000000")
            result = {"sum": a + b, "expression": f"{a} + {b}"}
        elif tool == "system_info":
            result = {
                "host_time": utc_now(),
                "events_file": str(EVENTS_PATH),
                "bridge": bridge_status(),
            }
        else:
            raise ValueError(f"unknown tool: {tool}")
        ms = (time.perf_counter() - started) * 1000
        event = log_event(tool, source, kwargs, result, ms)
        return {"ok": True, "result": result, "event": event}
    except Exception as exc:
        ms = (time.perf_counter() - started) * 1000
        event = log_event(tool, source, kwargs, None, ms, error=str(exc))
        return {"ok": False, "error": str(exc), "event": event}


def clear_events() -> None:
    _ensure_data_dir()
    with _lock:
        EVENTS_PATH.write_text("", encoding="utf-8")


def start_heartbeat_loop(source: str = "mcp", interval: float = 5.0) -> None:
    def _loop() -> None:
        while True:
            try:
                touch_heartbeat(source)
            except Exception:
                pass
            time.sleep(interval)

    thread = threading.Thread(target=_loop, name="mcp-heartbeat", daemon=True)
    thread.start()
