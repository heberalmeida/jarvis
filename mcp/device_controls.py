from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import device_dispatch
import tools_core

ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / "data" / "controls.json"

DEFAULT = {
    "volume": 60,
    "brightness": 70,
    "conversation_mode": "auto",
    "conversation_active": False,
}


def _clamp(value: int, lo: int = 0, hi: int = 100) -> int:
    return max(lo, min(hi, int(value)))


def _ensure() -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)


def read_state() -> dict[str, Any]:
    _ensure()
    if not STATE_PATH.exists():
        write_state(DEFAULT.copy())
        return DEFAULT.copy()
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    out = DEFAULT.copy()
    out.update({k: data[k] for k in DEFAULT if k in data})
    out["volume"] = _clamp(out["volume"])
    out["brightness"] = _clamp(out["brightness"])
    if out["conversation_mode"] not in {"auto", "manual", "realtime"}:
        out["conversation_mode"] = "auto"
    out["conversation_active"] = bool(out.get("conversation_active"))
    return out


def write_state(state: dict[str, Any]) -> dict[str, Any]:
    _ensure()
    clean = {
        "volume": _clamp(state.get("volume", DEFAULT["volume"])),
        "brightness": _clamp(state.get("brightness", DEFAULT["brightness"])),
        "conversation_mode": state.get("conversation_mode", "auto"),
        "conversation_active": bool(state.get("conversation_active", False)),
    }
    if clean["conversation_mode"] not in {"auto", "manual", "realtime"}:
        clean["conversation_mode"] = "auto"
    STATE_PATH.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    return clean


def _phrases(state: dict[str, Any], action: str) -> dict[str, Any]:
    vol = state["volume"]
    bri = state["brightness"]
    mode = state["conversation_mode"]
    speak = {
        "volume": f"Coloca o volume em {vol}",
        "brightness": f"Ajusta o brilho da tela para {bri} por cento",
        "conversation_on": "Entra em modo conversacao continua e fica me ouvindo",
        "conversation_off": "Sai do modo conversacao e volta ao idle",
        "conversation_mode": f"Usa o modo de escuta {mode}",
        "sync": f"Ajusta volume para {vol}, brilho para {bri} por cento e modo de escuta {mode}",
    }
    device_tools = []
    if action in {"volume", "sync", "adjust_volume"}:
        device_tools.append({"name": "self.audio_speaker.set_volume", "arguments": {"volume": vol}})
    if action in {"brightness", "sync", "adjust_brightness"}:
        device_tools.append({"name": "self.screen.set_brightness", "arguments": {"brightness": bri}})
    if action in {"conversation_on", "conversation_mode", "sync"}:
        device_tools.append(
            {
                "name": "listen",
                "arguments": {"mode": mode, "state": "start"},
                "note": "mensagem listen do protocolo (auto/manual/realtime)",
            }
        )
    if action == "conversation_off":
        device_tools.append({"name": "listen", "arguments": {"state": "stop"}})
    return {
        "speak_pt": speak.get(action, speak["sync"]),
        "wake_then_speak": ["Hi ESP", speak.get(action, speak["sync"])],
        "device_tools": device_tools,
    }


def apply(action: str, source: str = "ui", **kwargs: Any) -> dict[str, Any]:
    state = read_state()
    if action == "volume":
        state["volume"] = _clamp(kwargs.get("volume", state["volume"]))
    elif action == "adjust_volume":
        state["volume"] = _clamp(state["volume"] + int(kwargs.get("delta", 0)))
        action = "volume"
    elif action == "brightness":
        state["brightness"] = _clamp(kwargs.get("brightness", state["brightness"]))
    elif action == "adjust_brightness":
        state["brightness"] = _clamp(state["brightness"] + int(kwargs.get("delta", 0)))
        action = "brightness"
    elif action == "conversation_mode":
        mode = str(kwargs.get("mode", state["conversation_mode"]))
        if mode not in {"auto", "manual", "realtime"}:
            raise ValueError("mode must be auto, manual or realtime")
        state["conversation_mode"] = mode
        state["conversation_active"] = True
    elif action == "conversation_on":
        mode = str(kwargs.get("mode", state["conversation_mode"] or "realtime"))
        if mode not in {"auto", "manual", "realtime"}:
            mode = "realtime"
        state["conversation_mode"] = mode
        state["conversation_active"] = True
        action = "conversation_on"
    elif action == "conversation_off":
        state["conversation_active"] = False
    elif action == "sync":
        pass
    else:
        raise ValueError(f"unknown action: {action}")

    state = write_state(state)
    helper = _phrases(state, action)
    dispatch = device_dispatch.dispatch_to_device(
        device_tools=helper.get("device_tools") or [],
        wake_then_speak=helper.get("wake_then_speak") or [],
        reason=f"controls_{action}",
        speak=True,
    )
    result = {
        **state,
        **helper,
        "action": action,
        "dispatch": dispatch,
        "activated": bool(dispatch.get("activated")),
        "hint": (
            "Comando enviado ao aparelho (voz no PC"
            + (" + bridge MCP" if dispatch.get("bridge", {}).get("ok") else "")
            + ")."
        ),
    }
    tools_core.log_event(
        f"controls_{action}",
        source,
        kwargs,
        result,
        0.0,
    )
    tools_core.touch_heartbeat(source)
    return result
