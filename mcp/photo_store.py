from __future__ import annotations

import json
import socket
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import tools_core

ROOT = Path(__file__).resolve().parent
PHOTOS_DIR = ROOT / "data" / "photos"
INDEX_PATH = PHOTOS_DIR / "index.jsonl"
MAX_PHOTOS = 80


def _ensure() -> None:
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def lan_ips() -> list[str]:
    ips: list[str] = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip.startswith("127."):
                continue
            if ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127.") and ip not in ips:
            ips.insert(0, ip)
    except Exception:
        pass
    return ips


def vision_urls() -> list[str]:
    urls = ["http://127.0.0.1:8787/mcp/vision/explain"]
    for ip in lan_ips():
        urls.append(f"http://{ip}:8787/mcp/vision/explain")
    return urls


def save_photo(
    data: bytes,
    *,
    question: str = "",
    source: str = "device",
    device_id: str = "",
    client_id: str = "",
) -> dict[str, Any]:
    _ensure()
    if not data:
        raise ValueError("empty image")
    if len(data) > 8 * 1024 * 1024:
        raise ValueError("image too large (max 8MB)")
    if not (data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n"):
        # firmware sends JPEG; still accept if content-type was image
        if len(data) < 32:
            raise ValueError("invalid image")

    photo_id = str(uuid.uuid4())
    ext = ".jpg" if data[:3] == b"\xff\xd8\xff" else ".bin"
    filename = f"{photo_id}{ext}"
    path = PHOTOS_DIR / filename
    path.write_bytes(data)

    meta = {
        "id": photo_id,
        "ts": utc_now(),
        "filename": filename,
        "url": f"/api/photos/{photo_id}/file",
        "bytes": len(data),
        "question": question or "",
        "source": source,
        "device_id": device_id or "",
        "client_id": client_id or "",
    }
    with INDEX_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(meta, ensure_ascii=False) + "\n")
    _trim_index()

    tools_core.log_event(
        "take_photo",
        source,
        {"question": question, "device_id": device_id},
        {
            "photo_id": photo_id,
            "url": meta["url"],
            "bytes": meta["bytes"],
            "question": question,
        },
        0.0,
    )
    return meta


def _trim_index() -> None:
    if not INDEX_PATH.exists():
        return
    lines = INDEX_PATH.read_text(encoding="utf-8").splitlines()
    if len(lines) <= MAX_PHOTOS:
        return
    keep = lines[-MAX_PHOTOS:]
    INDEX_PATH.write_text("\n".join(keep) + "\n", encoding="utf-8")
    keep_names = set()
    for line in keep:
        try:
            keep_names.add(json.loads(line)["filename"])
        except Exception:
            continue
    for path in PHOTOS_DIR.glob("*"):
        if path.name in {"index.jsonl"}:
            continue
        if path.name not in keep_names:
            try:
                path.unlink()
            except Exception:
                pass


def list_photos(limit: int = 40) -> list[dict[str, Any]]:
    _ensure()
    if not INDEX_PATH.exists():
        return []
    items: list[dict[str, Any]] = []
    for line in INDEX_PATH.read_text(encoding="utf-8").splitlines()[-limit:]:
        line = line.strip()
        if not line:
            continue
        try:
            items.append(json.loads(line))
        except Exception:
            continue
    items.reverse()
    return items


def get_photo(photo_id: str) -> dict[str, Any] | None:
    for item in list_photos(limit=MAX_PHOTOS):
        if item.get("id") == photo_id:
            return item
    return None


def photo_path(photo_id: str) -> Path | None:
    meta = get_photo(photo_id)
    if not meta:
        return None
    path = PHOTOS_DIR / meta["filename"]
    return path if path.exists() else None


def latest_id() -> str | None:
    items = list_photos(limit=1)
    return items[0]["id"] if items else None


def clear_photos() -> int:
    _ensure()
    removed = 0
    for path in PHOTOS_DIR.glob("*"):
        try:
            path.unlink()
            removed += 1
        except Exception:
            pass
    INDEX_PATH.write_text("", encoding="utf-8")
    return removed
