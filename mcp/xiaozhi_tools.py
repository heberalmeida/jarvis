import logging
import sys

from mcp.server.fastmcp import FastMCP

import device_controls
import photo_store
import tools_core
import vision_service

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("XiaoZhiTestTools")

if sys.platform == "win32":
    sys.stderr.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")

mcp = FastMCP("XiaoZhiTestTools")
tools_core.start_heartbeat_loop(source="mcp", interval=5.0)


@mcp.tool()
def ping() -> dict:
    """Health check for the MCP bridge. Returns ok and a UTC timestamp."""
    out = tools_core.run_tool("ping", "mcp")
    if not out["ok"]:
        raise RuntimeError(out["error"])
    return out["result"]


@mcp.tool()
def echo(text: str) -> dict:
    """Echo back the exact text received. Useful to verify tool invocation from the device."""
    out = tools_core.run_tool("echo", "mcp", text=text)
    if not out["ok"]:
        raise RuntimeError(out["error"])
    return out["result"]


@mcp.tool()
def get_time() -> dict:
    """Return the current local and UTC time from the computer running the bridge."""
    out = tools_core.run_tool("get_time", "mcp")
    if not out["ok"]:
        raise RuntimeError(out["error"])
    return out["result"]


@mcp.tool()
def add_numbers(a: int, b: int) -> dict:
    """Add two integers exactly. Each input must be between -1000000 and 1000000."""
    out = tools_core.run_tool("add_numbers", "mcp", a=a, b=b)
    if not out["ok"]:
        raise RuntimeError(out["error"])
    return out["result"]


@mcp.tool()
def system_info() -> dict:
    """Return bridge/system info from the computer hosting the MCP tools."""
    out = tools_core.run_tool("system_info", "mcp")
    if not out["ok"]:
        raise RuntimeError(out["error"])
    return out["result"]


@mcp.tool()
def set_volume(volume: int) -> dict:
    """Set XiaoZhi speaker volume 0-100. Also call device tool self.audio_speaker.set_volume with the same volume."""
    if not (0 <= volume <= 100):
        raise ValueError("volume must be 0-100")
    return device_controls.apply("volume", "mcp", volume=volume)


@mcp.tool()
def adjust_volume(delta: int) -> dict:
    """Adjust XiaoZhi speaker volume by delta (-100..100). Then call self.audio_speaker.set_volume with the returned volume."""
    if not (-100 <= delta <= 100):
        raise ValueError("delta must be -100..100")
    return device_controls.apply("adjust_volume", "mcp", delta=delta)


@mcp.tool()
def set_brightness(brightness: int) -> dict:
    """Set XiaoZhi screen brightness 0-100. Also call device tool self.screen.set_brightness with the same value."""
    if not (0 <= brightness <= 100):
        raise ValueError("brightness must be 0-100")
    return device_controls.apply("brightness", "mcp", brightness=brightness)


@mcp.tool()
def adjust_brightness(delta: int) -> dict:
    """Adjust XiaoZhi screen brightness by delta. Then call self.screen.set_brightness with the returned brightness."""
    if not (-100 <= delta <= 100):
        raise ValueError("delta must be -100..100")
    return device_controls.apply("adjust_brightness", "mcp", delta=delta)


@mcp.tool()
def set_conversation_mode(mode: str = "realtime") -> dict:
    """Enter XiaoZhi conversation/listening mode. mode is auto, manual, or realtime (continuous conversation). Prefer realtime for ongoing talk."""
    return device_controls.apply("conversation_on", "mcp", mode=mode)


@mcp.tool()
def end_conversation_mode() -> dict:
    """Leave conversation mode and return the device toward idle listening."""
    return device_controls.apply("conversation_off", "mcp")


@mcp.tool()
def get_controls() -> dict:
    """Return Pixel Lab target volume, brightness and conversation mode for the XiaoZhi device. Then apply matching device tools."""
    return device_controls.apply("sync", "mcp")


@mcp.tool()
def take_photo(question: str = "Descreva o que voce ve") -> dict:
    """Take a photo with the XiaoZhi device camera and show it in Pixel Lab. ALWAYS use this when the user asks for a photo or camera. You MUST also call the device tool self.camera.take_photo with the same question so the ESP captures. Pixel Lab displays the JPEG when vision posts to the lab URL."""
    import device_dispatch

    pending = vision_service.set_pending(question, active=True)
    urls = photo_store.vision_urls()
    dispatch = device_dispatch.dispatch_to_device(
        device_tools=[
            {"name": "listen", "arguments": {"mode": "realtime", "state": "start"}},
            {"name": "self.camera.take_photo", "arguments": {"question": question}},
        ],
        wake_then_speak=["Hi ESP", f"Tire uma foto e {question}"],
        reason="mcp_take_photo",
        speak=True,
        wait_online=True,
    )
    tools_core.log_event(
        "ask_photo",
        "mcp",
        {"question": question},
        {"pending": pending, "vision_urls": urls, "dispatch": dispatch},
        0.0,
    )
    return {
        "ok": True,
        "pending": True,
        "question": question,
        "pixel_lab": "waiting for JPEG on vision endpoint",
        "vision_urls": urls,
        "dispatch": dispatch,
        "device_online": dispatch.get("device_online"),
        "device_tool": {
            "name": "self.camera.take_photo",
            "arguments": {"question": question},
        },
        "instruction": (
            "Call device tool self.camera.take_photo with this question now. "
            "Vision URL is forced to Pixel Lab via bridge/meta."
        ),
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
