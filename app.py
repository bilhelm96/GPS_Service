import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Set

import gpsd
import paho.mqtt.client as mqtt
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

# Configuration via environment variables
GPSD_HOST = os.getenv("GPSD_HOST", "127.0.0.1")
GPSD_PORT = int(os.getenv("GPSD_PORT", "2947"))
MQTT_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "trailer/gps")
DEFAULT_LAT = float(os.getenv("DEFAULT_LAT", "39.773200"))
DEFAULT_LON = float(os.getenv("DEFAULT_LON", "-74.885400"))
DEFAULT_ALT = float(os.getenv("DEFAULT_ALT", "40.0"))
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL", "1.0"))

# Shared state matching your ESP32-S2 fallback behavior
state = {
    "has_valid_fix": False,
    "last_lat": DEFAULT_LAT,
    "last_lon": DEFAULT_LON,
    "last_alt": DEFAULT_ALT,
    "current_payload": {
        "hour": 0,
        "min": 0,
        "sec": 0,
        "lat": DEFAULT_LAT,
        "lon": DEFAULT_LON,
        "alt": DEFAULT_ALT,
        "fixType": 0,
    },
}

active_websockets: Set[WebSocket] = set()
mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="rpi5-gps-service")


def connect_gpsd() -> bool:
    try:
        gpsd.connect(host=GPSD_HOST, port=GPSD_PORT)
        return True
    except Exception as exc:
        print(f"[GPSD] Connection failed: {exc}")
        return False


def build_payload() -> dict:
    now = datetime.now(timezone.utc)
    payload = {
        "hour": now.hour,
        "min": now.minute,
        "sec": now.second,
        "lat": state["last_lat"] if state["has_valid_fix"] else DEFAULT_LAT,
        "lon": state["last_lon"] if state["has_valid_fix"] else DEFAULT_LON,
        "alt": state["last_alt"] if state["has_valid_fix"] else DEFAULT_ALT,
        "fixType": 0,
    }

    try:
        packet = gpsd.get_current()
        # gpsd mode: 0/1 = no fix, 2 = 2D fix, 3 = 3D fix
        mode = getattr(packet, "mode", 0)
        payload["fixType"] = mode

        if getattr(packet, "time", None):
            # Parse ISO-8601 UTC timestamp from gpsd (e.g., "2026-12-09T20:06:00.000Z")
            ts = datetime.fromisoformat(packet.time.replace("Z", "+00:00"))
            payload["hour"] = ts.hour
            payload["min"] = ts.minute
            payload["sec"] = ts.second

        if mode >= 2:
            state["has_valid_fix"] = True
            state["last_lat"] = round(float(packet.lat), 7)
            state["last_lon"] = round(float(packet.lon), 7)
            if mode >= 3 and getattr(packet, "alt", None) is not None:
                state["last_alt"] = round(float(packet.alt), 2)

            payload["lat"] = state["last_lat"]
            payload["lon"] = state["last_lon"]
            payload["alt"] = state["last_alt"]

    except Exception as exc:
        print(f"[GPSD] Read error: {exc} — reconnecting...")
        connect_gpsd()

    state["current_payload"] = payload
    return payload


async def gps_publisher_loop():
    mqtt_client.reconnect_delay_set(min_delay=1, max_delay=10)
    mqtt_client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=60)
    mqtt_client.loop_start()
    connect_gpsd()

    while True:
        payload = build_payload()
        json_str = json.dumps(payload)

        # Publish to embedded Mosquitto broker
        if mqtt_client.is_connected():
            mqtt_client.publish(MQTT_TOPIC, json_str)

        # Broadcast to active WebSocket clients
        dead_sockets = []
        for ws in active_websockets:
            try:
                await ws.send_text(json_str)
            except Exception:
                dead_sockets.append(ws)
        for ws in dead_sockets:
            active_websockets.discard(ws)

        await asyncio.sleep(POLL_INTERVAL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(gps_publisher_loop())
    yield
    task.cancel()
    mqtt_client.loop_stop()
    mqtt_client.disconnect()


app = FastAPI(lifespan=lifespan)


@app.get("/getupdate")
async def get_update():
    return JSONResponse(content=state["current_payload"])


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_websockets.add(websocket)
    # Immediately send cached state on connect (matching ESP32-S2 behavior)
    await websocket.send_text(json.dumps(state["current_payload"]))
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        active_websockets.discard(websocket)


# Serve index.html and script.js at /
app.mount("/", StaticFiles(directory="static", html=True), name="static")