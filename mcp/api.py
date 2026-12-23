import asyncio
import json
from typing import Any

from fastapi import FastAPI, File, Form, Header, Query, Request, UploadFile, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

import conversation_store
import device_bridge
import device_controls
import device_profile
import ota_proxy
import photo_store
import tools_core
import vision_service

app = FastAPI(title="Pixel Lab API", version="2.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class EchoBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class AddBody(BaseModel):
    a: int
    b: int


class VolumeBody(BaseModel):
    volume: int | None = Field(default=None, ge=0, le=100)
    delta: int | None = None


class BrightnessBody(BaseModel):
    brightness: int | None = Field(default=None, ge=0, le=100)
    delta: int | None = None


class ConversationBody(BaseModel):
    mode: str = Field(default="realtime")
    active: bool = True


class PhotoAskBody(BaseModel):
    question: str = Field(default="Descreva o que voce ve", min_length=1, max_length=500)


class ChatIngestBody(BaseModel):
    type: str | None = None
    text: str | None = None
    state: str | None = None
    emotion: str | None = None
    session_id: str | None = None
    role: str | None = None
    kind: str | None = None


@app.on_event("startup")
def on_startup() -> None:
    tools_core._ensure_data_dir()
    tools_core.touch_heartbeat("api")
    photo_store._ensure()


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "service": "pixel-lab-api",
        "version": "2.1.0",
        "ts": tools_core.utc_now(),
        "bridge": tools_core.bridge_status(),
        "vision_urls": photo_store.vision_urls(),
        "photos": len(photo_store.list_photos(limit=500)),
    }


@app.get("/api/bridge")
def bridge():
    mcp = tools_core.bridge_status()
    device = device_bridge.status()
    return {**mcp, "device": device, "device_online": device.get("device_online")}


@app.get("/api/bridge/device")
def bridge_device():
    return device_bridge.status()


@app.post("/api/bridge/inject")
async def bridge_inject(request: Request):
    body = await request.json()
    commands = body.get("commands") or []
    result = await device_bridge.inject_commands(commands)
    return JSONResponse(result, status_code=200 if result.get("ok") else 503)


@app.websocket("/xiaozhi/v1")
@app.websocket("/xiaozhi/v1/")
async def xiaozhi_device_ws(websocket: WebSocket):
    await device_bridge.bridge_fastapi_socket(websocket)


@app.get("/api/stats")
def stats():
    return tools_core.stats()


@app.get("/api/events")
def events(limit: int = Query(default=80, ge=1, le=400)):
    return {"events": tools_core.read_events(limit=limit)}


@app.get("/api/events/stream")
async def events_stream():
    async def gen():
        last_id = None
        last_photo = None
        last_chat = None
        while True:
            items = tools_core.read_events(limit=20)
            newest = items[0]["id"] if items else None
            photos = photo_store.list_photos(limit=12)
            photo_id = photos[0]["id"] if photos else None
            chat = conversation_store.list_messages(limit=40)
            chat_id = chat[0]["id"] if chat else None
            pending = vision_service.get_pending()
            changed = (
                (newest and newest != last_id)
                or (photo_id != last_photo)
                or (chat_id != last_chat)
            )
            if changed:
                is_new_photo = bool(photo_id and photo_id != last_photo)
                is_new_chat = bool(chat_id and chat_id != last_chat)
                last_id = newest or last_id
                last_photo = photo_id
                last_chat = chat_id
                payload = {
                    "events": items[:10],
                    "stats": tools_core.stats(),
                    "photos": photos,
                    "chat": chat,
                    "pending_photo": pending,
                    "new_photo": is_new_photo,
                    "new_chat": is_new_chat,
                }
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            else:
                yield f"data: {json.dumps({'heartbeat': True, 'bridge': tools_core.bridge_status(), 'latest_photo': photo_id, 'latest_chat': chat_id, 'pending_photo': pending})}\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.get("/api/tools")
def tools():
    return {
        "tools": [
            {"name": "ping", "description": "Health check", "via": ["ui", "mcp", "device"]},
            {"name": "echo", "description": "Echo text", "via": ["ui", "mcp", "device"]},
            {"name": "get_time", "description": "Local/UTC time", "via": ["ui", "mcp", "device"]},
            {"name": "add_numbers", "description": "Safe integer sum", "via": ["ui", "mcp", "device"]},
            {"name": "system_info", "description": "Bridge/system info", "via": ["ui", "mcp", "device"]},
            {"name": "self.camera.take_photo", "description": "Device camera → Pixel Lab vision", "via": ["device"]},
        ],
        "phrases": [
            "Usa a ferramenta ping",
            "Repete com echo: laboratorio pixel",
            "Que horas sao no computador do bridge",
            "Some 37 mais 58 com a ferramenta",
            "Mostra system info do bridge",
            "Tire uma foto e diga o que voce ve",
            "Abra a camera e descreva a imagem",
            "Aumenta o volume",
            "Diminui o volume",
            "Aumenta o brilho da tela",
            "Diminui o brilho",
            "Entra em modo conversacao continua",
            "Aplica os controles do Pixel Lab",
        ],
    }


@app.get("/api/device")
def device():
    profile = device_profile.get_device_profile()
    profile["vision"] = {
        "endpoint_paths": ["/mcp/vision/explain", "/api/vision/explain"],
        "urls": photo_store.vision_urls(),
        "how": [
            "O ESP posta JPEG multipart (question + file) neste endpoint ao chamar self.camera.take_photo.",
            "No xiaozhi-server self-host: server.vision_explain = URL LAN do Pixel Lab.",
            "No cloud oficial a URL vem da nuvem; para espelhar aqui use self-host ou aponte vision_explain para a LAN.",
            "Teste local: aba Photos → upload, ou POST /api/photos/upload.",
        ],
    }
    return profile


@app.get("/api/photos")
def photos(limit: int = Query(default=40, ge=1, le=80)):
    return {
        "photos": photo_store.list_photos(limit=limit),
        "vision_urls": photo_store.vision_urls(),
        "pending": vision_service.get_pending(),
    }


@app.get("/api/photos/{photo_id}/file")
def photo_file(photo_id: str):
    path = photo_store.photo_path(photo_id)
    if not path:
        return JSONResponse({"error": "not found"}, status_code=404)
    media = "image/jpeg" if path.suffix.lower() in {".jpg", ".jpeg"} else "application/octet-stream"
    return FileResponse(path, media_type=media)


@app.post("/api/photos/upload")
async def photos_upload(
    file: UploadFile = File(...),
    question: str = Form(default="upload manual"),
):
    data = await file.read()
    meta = photo_store.save_photo(data, question=question, source="ui")
    return {"ok": True, "photo": meta}


@app.get("/mcp/vision/explain")
@app.get("/api/vision/explain")
@app.get("/vision/explain")
def vision_explain_get():
    urls = photo_store.vision_urls() + ["http://127.0.0.1:8787/vision/explain"]
    return PlainTextResponse(
        "MCP Vision Pixel Lab ok. POST multipart fields question+file. "
        + " | ".join(dict.fromkeys(urls))
    )


@app.post("/mcp/vision/explain")
@app.post("/api/vision/explain")
@app.post("/vision/explain")
async def vision_explain_post(
    request: Request,
    device_id: str | None = Header(default="", alias="Device-Id"),
    client_id: str | None = Header(default="", alias="Client-Id"),
    authorization: str | None = Header(default=None),
):
    body = await request.body()
    content_type = request.headers.get("content-type", "")
    try:
        result = vision_service.handle_upload(
            body,
            content_type=content_type,
            authorization=authorization or "",
            device_id=device_id or "",
            client_id=client_id or "",
            source="device",
        )
        return JSONResponse(
            {
                "success": result["success"],
                "action": "RESPONSE",
                "response": result["response"],
            }
        )
    except Exception as exc:
        return JSONResponse({"success": False, "response": str(exc)}, status_code=400)


@app.post("/api/photos/ask")
def photos_ask(body: PhotoAskBody):
    import device_dispatch

    pending = vision_service.set_pending(body.question, active=True)
    phrase = f"Tire uma foto e {body.question}"
    dispatch = device_dispatch.dispatch_to_device(
        device_tools=[
            {"name": "listen", "arguments": {"mode": "realtime", "state": "start"}},
            {"name": "self.camera.take_photo", "arguments": {"question": body.question}},
        ],
        wake_then_speak=["Hi ESP", phrase],
        reason="ask_photo",
        speak=True,
        wait_online=True,
    )
    tools_core.log_event(
        "ask_photo",
        "ui",
        {"question": body.question},
        {
            "pending": pending,
            "speak_pt": phrase,
            "vision_urls": photo_store.vision_urls(),
            "dispatch": dispatch,
        },
        0.0,
    )
    return {
        "ok": True,
        "pending": pending,
        "speak_pt": phrase,
        "wake_then_speak": ["Hi ESP", phrase],
        "vision_urls": photo_store.vision_urls(),
        "dispatch": dispatch,
        "device_online": dispatch.get("device_online"),
        "hint": "Acorde com Hi ESP (ou o botao). O JPEG sobe em /mcp/vision/explain via ws://LAN:8787/xiaozhi/v1/.",
    }


@app.get("/api/photos/pending")
def photos_pending():
    return {"pending": vision_service.get_pending(), "photos": photo_store.list_photos(limit=5)}


@app.get("/api/ping")
def ping():
    return tools_core.run_tool("ping", "ui")


@app.post("/api/echo")
def echo(body: EchoBody):
    return tools_core.run_tool("echo", "ui", text=body.text)


@app.get("/api/time")
def get_time():
    return tools_core.run_tool("get_time", "ui")


@app.post("/api/add")
def add_numbers(body: AddBody):
    return tools_core.run_tool("add_numbers", "ui", a=body.a, b=body.b)


@app.get("/api/system")
def system_info():
    return tools_core.run_tool("system_info", "ui")


@app.post("/api/clear")
def clear_lab():
    tools_core.clear_events()
    photos_removed = photo_store.clear_photos()
    vision_service.clear_pending()
    conversation_store.clear()
    return {
        "ok": True,
        "cleared": {"events": True, "photos": photos_removed, "pending": True, "chat": True},
        "stats": tools_core.stats(),
        "photos": [],
        "chat": [],
    }


@app.get("/api/chat")
def chat_list(limit: int = Query(default=80, ge=1, le=300)):
    return {"messages": conversation_store.list_messages(limit=limit)}


@app.post("/api/chat/ingest")
def chat_ingest(body: ChatIngestBody):
    payload = body.model_dump(exclude_none=True)
    if body.role and body.text:
        msg = conversation_store.add_message(
            body.role,
            body.text,
            kind=body.kind or "text",
            emotion=body.emotion,
            raw=payload,
        )
        return {"ok": True, "message": msg}
    msg = conversation_store.ingest_protocol(payload)
    if not msg:
        return JSONResponse({"ok": False, "error": "ignored"}, status_code=400)
    return {"ok": True, "message": msg}


@app.get("/api/controls")
def controls_get():
    return {"ok": True, "controls": device_controls.read_state()}


@app.post("/api/controls/volume")
def controls_volume(body: VolumeBody):
    if body.delta is not None:
        return {"ok": True, "controls": device_controls.apply("adjust_volume", "ui", delta=body.delta)}
    if body.volume is None:
        return JSONResponse({"error": "volume or delta required"}, status_code=400)
    return {"ok": True, "controls": device_controls.apply("volume", "ui", volume=body.volume)}


@app.post("/api/controls/brightness")
def controls_brightness(body: BrightnessBody):
    if body.delta is not None:
        return {"ok": True, "controls": device_controls.apply("adjust_brightness", "ui", delta=body.delta)}
    if body.brightness is None:
        return JSONResponse({"error": "brightness or delta required"}, status_code=400)
    return {"ok": True, "controls": device_controls.apply("brightness", "ui", brightness=body.brightness)}


@app.post("/api/controls/conversation")
def controls_conversation(body: ConversationBody):
    if body.active:
        return {
            "ok": True,
            "controls": device_controls.apply("conversation_on", "ui", mode=body.mode),
        }
    return {"ok": True, "controls": device_controls.apply("conversation_off", "ui")}


@app.post("/api/controls/sync")
def controls_sync():
    return {"ok": True, "controls": device_controls.apply("sync", "ui")}


def _ota_headers(request: Request) -> dict[str, str]:
    return {k: v for k, v in request.headers.items()}


@app.api_route("/xiaozhi/ota", methods=["GET", "POST"])
@app.api_route("/xiaozhi/ota/", methods=["GET", "POST"])
async def xiaozhi_ota(request: Request):
    body = await request.body()
    status, payload = ota_proxy.proxy_check(body, _ota_headers(request))
    tools_core.log_event(
        "ota_check",
        "device",
        {
            "device_id": request.headers.get("Device-Id") or request.headers.get("device-id"),
            "client_id": request.headers.get("Client-Id") or request.headers.get("client-id"),
            "ws": (payload or {}).get("websocket", {}).get("url") if isinstance(payload, dict) else None,
            "force_ws": ota_proxy.FORCE_WS,
        },
        {"status": status},
        0.0,
    )
    return JSONResponse(payload, status_code=status)


@app.api_route("/xiaozhi/ota/activate", methods=["GET", "POST"])
async def xiaozhi_ota_activate(request: Request):
    body = await request.body()
    status, payload = ota_proxy.proxy_activate(body, _ota_headers(request))
    return JSONResponse(payload, status_code=status)


@app.get("/api/ota/lab")
def ota_lab_info():
    return {
        "ok": True,
        "ota_url": f"http://{ota_proxy.lan_ip()}:8787/xiaozhi/ota/",
        "ws_url": ota_proxy.lab_ws_url(),
        "upstream_ota": ota_proxy.UPSTREAM_OTA,
        "force_ws": ota_proxy.FORCE_WS,
        "hint": "Grave wifi.ota_url no NVS do ESP para este ota_url; o lab remove mqtt e aponta websocket para o bridge.",
    }
