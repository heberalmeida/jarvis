from __future__ import annotations

import json
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any
from urllib import error, request

ROOT = Path(__file__).resolve().parent
QUEUE_PATH = ROOT / "data" / "device_commands.jsonl"
BRIDGE_URL = "http://127.0.0.1:8787/api/bridge/inject"
BRIDGE_STATUS_URL = "http://127.0.0.1:8787/api/bridge/device"


def _ensure() -> None:
    QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)


def enqueue(commands: list[dict[str, Any]], *, reason: str = "") -> dict[str, Any]:
    _ensure()
    item = {
        "id": str(uuid.uuid4()),
        "ts": time.time(),
        "reason": reason,
        "commands": commands,
    }
    with QUEUE_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")
    return item


def pop_pending(limit: int = 20) -> list[dict[str, Any]]:
    _ensure()
    if not QUEUE_PATH.exists():
        return []
    lines = [ln for ln in QUEUE_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        return []
    take = lines[:limit]
    keep = lines[limit:]
    QUEUE_PATH.write_text(("\n".join(keep) + ("\n" if keep else "")), encoding="utf-8")
    out: list[dict[str, Any]] = []
    for ln in take:
        try:
            out.append(json.loads(ln))
        except Exception:
            continue
    return out


def inject_via_bridge(commands: list[dict[str, Any]]) -> dict[str, Any]:
    payload = json.dumps({"commands": commands}).encode("utf-8")
    req = request.Request(
        BRIDGE_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=2.5) as resp:
            raw = resp.read().decode("utf-8", "ignore")
            try:
                return json.loads(raw)
            except Exception:
                return {"ok": True, "raw": raw}
    except error.URLError as exc:
        return {"ok": False, "error": str(exc)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


WAKE_MP3 = ROOT / "data" / "nvs" / "wake_hiesp2.mp3"
WAKE_WAV = ROOT / "data" / "nvs" / "wake_hiesp.wav"


def _is_wake(text: str) -> bool:
    t = text.strip().lower().replace(",", "")
    return t in {
        "ni hao xiao zhi",
        "nihao xiaozhi",
        "ni hao xiao zhi.",
        "你好小智",
        "hi esp",
        "hi, esp",
        "hi,esp",
    }


def play_wake_mp3() -> bool:
    if WAKE_WAV.exists():
        try:
            import winsound

            winsound.PlaySound(str(WAKE_WAV.resolve()), winsound.SND_FILENAME)
            return True
        except Exception:
            pass
    src = WAKE_MP3 if WAKE_MP3.exists() else (ROOT / "data" / "nvs" / "wake.mp3")
    if not src.exists():
        return False
    path = str(src.resolve()).replace("'", "''")
    script = (
        f"$p = '{path}'; "
        "$player = New-Object -ComObject WMPlayer.OCX; "
        "$media = $player.newMedia($p); "
        "$player.currentMedia = $media; "
        "$player.settings.volume = 100; "
        "$player.controls.play(); "
        "Start-Sleep -Milliseconds 1800; "
        "$player.controls.stop(); "
        "$player.close()"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            check=False,
            capture_output=True,
            timeout=15,
        )
        return True
    except Exception:
        return False

def speak_windows(phrases: list[str]) -> None:
    if not phrases:
        return

    def _run() -> None:
        for i, text in enumerate(phrases):
            if not text:
                continue
            if _is_wake(text) and play_wake_mp3():
                if i == 0 and len(phrases) > 1:
                    time.sleep(1.0)
                continue
            safe = text.replace("'", "''")
            script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$s.Rate = -1; "
                "$s.Volume = 100; "
                f"$s.Speak('{safe}');"
            )
            try:
                subprocess.run(
                    ["powershell", "-NoProfile", "-Command", script],
                    check=False,
                    capture_output=True,
                    timeout=25,
                )
            except Exception:
                pass
            if i == 0 and len(phrases) > 1:
                time.sleep(1.0)

    threading.Thread(target=_run, name="device-speak", daemon=True).start()


def lab_vision_url() -> str:
    try:
        import photo_store

        ips = photo_store.lan_ips()
        ip = ips[0] if ips else "127.0.0.1"
    except Exception:
        ip = "127.0.0.1"
    return f"http://{ip}:8787/mcp/vision/explain"


def build_mcp_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    params: dict[str, Any] = {"name": name, "arguments": args}
    if name == "self.camera.take_photo":
        params["_meta"] = {
            "io.modelcontextprotocol/protocolVersion": "2024-11-05",
            "io.modelcontextprotocol/clientInfo": {"name": "pixel-lab", "version": "2.1.0"},
            "io.modelcontextprotocol/clientCapabilities": {
                "extensions": {
                    "me.xiaozhi/vision": {
                        "url": lab_vision_url(),
                        "token": "",
                    }
                }
            },
        }
    return {
        "type": "mcp",
        "payload": {
            "jsonrpc": "2.0",
            "id": int(time.time() * 1000) % 1_000_000_000,
            "method": "tools/call",
            "params": params,
        },
    }


def bridge_status() -> dict[str, Any]:
    req = request.Request(BRIDGE_STATUS_URL, method="GET")
    try:
        with request.urlopen(req, timeout=1.5) as resp:
            return json.loads(resp.read().decode("utf-8", "ignore"))
    except Exception as exc:
        return {"ok": False, "device_online": False, "error": str(exc)}


def wait_device_online(timeout_sec: float = 18.0) -> dict[str, Any]:
    deadline = time.time() + timeout_sec
    last: dict[str, Any] = {"ok": False, "device_online": False}
    while time.time() < deadline:
        last = bridge_status()
        if last.get("device_online"):
            return last
        time.sleep(0.4)
    return last


def dispatch_to_device(
    *,
    device_tools: list[dict[str, Any]],
    wake_then_speak: list[str] | None = None,
    reason: str = "",
    speak: bool = True,
    wait_online: bool = False,
) -> dict[str, Any]:
    commands: list[dict[str, Any]] = []
    for tool in device_tools:
        name = tool.get("name")
        args = tool.get("arguments") or {}
        if name == "listen":
            commands.append(
                {
                    "type": "listen",
                    "state": args.get("state", "start"),
                    "mode": args.get("mode", "auto"),
                }
            )
        elif name:
            commands.append(build_mcp_tool_call(name, args))

    if speak and wake_then_speak:
        speak_windows(wake_then_speak)

    online = bridge_status()
    if wait_online and not online.get("device_online"):
        online = wait_device_online(18.0)

    queued = enqueue(commands, reason=reason) if commands else None
    bridge = (
        inject_via_bridge(commands)
        if commands and online.get("device_online")
        else {"ok": False, "error": "device offline", "device_online": False}
    )
    if commands and not bridge.get("ok"):
        enqueue(commands, reason=f"{reason}_retry")

    return {
        "queued": queued,
        "bridge": bridge,
        "spoken": bool(speak and wake_then_speak),
        "device_online": bool(online.get("device_online")),
        "vision_url": lab_vision_url(),
        "activated": bool(bridge.get("ok")) or bool(speak and wake_then_speak),
    }
