import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import gpsd
import paho.mqtt.client as mqtt
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

# Configuration via environment variables
GPSD_HOST = os.getenv("GPSD_HOST", "127.0.0.1")
GPSD_PORT = int(os.getenv("GPSD_PORT", "2947"))
MQTT_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "trailer").rstrip("/")
DEFAULT_LAT = float(os.getenv("DEFAULT_LAT", "39.773200"))
DEFAULT_LON = float(os.getenv("DEFAULT_LON", "-74.885400"))
DEFAULT_ALT = float(os.getenv("DEFAULT_ALT", "40.0"))
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL", "1.0"))

# Shared state with fallback logic (Live -> Cached Last Fix -> Default)
state = {
    "has_valid_fix": False,
    "last_lat": DEFAULT_LAT,
    "last_lon": DEFAULT_LON,
    "last_alt": DEFAULT_ALT,
    "last_accuracy": None,
    "current_payload": {
        "latitude": DEFAULT_LAT,
        "longitude": DEFAULT_LON,
        "altitude": DEFAULT_ALT,
        "accuracy": None,
        "fixType": 0,
    },
    "current_time": {
        "hour": 0,
        "min": 0,
        "sec": 0,
    },
}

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
    time_data = {
        "hour": now.hour,
        "min": now.minute,
        "sec": now.second,
    }

    pos_data = {
        "latitude": state["last_lat"] if state["has_valid_fix"] else DEFAULT_LAT,
        "longitude": state["last_lon"] if state["has_valid_fix"] else DEFAULT_LON,
        "altitude": state["last_alt"] if state["has_valid_fix"] else DEFAULT_ALT,
        "accuracy": state["last_accuracy"],
        "fixType": 0,
    }

    try:
        packet = gpsd.get_current()
        mode = getattr(packet, "mode", 0)
        pos_data["fixType"] = mode

        # Pull GPS UTC time if available
        if getattr(packet, "time", None):
            ts = datetime.fromisoformat(packet.time.replace("Z", "+00:00"))
            time_data = {
                "hour": ts.hour,
                "min": ts.minute,
                "sec": ts.second,
            }

        # Pull position and accuracy on 2D/3D fix
        if mode >= 2:
            state["has_valid_fix"] = True
            state["last_lat"] = round(float(packet.lat), 7)
            state["last_lon"] = round(float(packet.lon), 7)

            # Combined horizontal accuracy (meters) from gpsd epx/epy if available
            error = getattr(packet, "error", {}) or {}
            epx = error.get("x")
            epy = error.get("y")
            if epx is not None and epy is not None:
                state["last_accuracy"] = round((epx**2 + epy**2) ** 0.5, 2)

            if mode >= 3 and getattr(packet, "altitude", None) is not None:
                state["last_alt"] = round(float(packet.alt), 2)

            pos_data["latitude"] = state["last_lat"]
            pos_data["longitude"] = state["last_lon"]
            pos_data["altitude"] = state["last_alt"]
            pos_data["accuracy"] = state["last_accuracy"]

    except Exception as exc:
        print(f"[GPSD] Read error: {exc} — reconnecting...")
        connect_gpsd()

    state["current_payload"] = pos_data
    state["current_time"] = time_data
    return pos_data


async def mqtt_publisher_loop():
    mqtt_client.reconnect_delay_set(min_delay=1, max_delay=10)
    mqtt_client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=60)
    mqtt_client.loop_start()
    connect_gpsd()

    while True:
        build_payload()

        if mqtt_client.is_connected():
            # Main position + accuracy payload (e.g., trailer/gps)
            mqtt_client.publish(f"{MQTT_TOPIC}/gps", json.dumps(state["current_payload"]))

            # Separate UTC time topic (e.g., trailer/time)
            mqtt_client.publish(f"{MQTT_TOPIC}/time", json.dumps(state["current_time"]))

            # Flat accuracy value (e.g., trailer/accuracy)
            if state["current_payload"]["accuracy"] is not None:
                mqtt_client.publish(
                    f"{MQTT_TOPIC}/accuracy",
                    str(state["current_payload"]["accuracy"]),
                )

        await asyncio.sleep(POLL_INTERVAL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(mqtt_publisher_loop())
    yield
    task.cancel()
    mqtt_client.loop_stop()
    mqtt_client.disconnect()


app = FastAPI(lifespan=lifespan)


@app.get("/getupdate")
async def get_update():
    return JSONResponse(content=state["current_payload"])


@app.get("/getpos")
async def get_pos():
    return JSONResponse(content={
        "latitude": state["current_payload"]["latitude"],
        "longitude": state["current_payload"]["longitude"],
        "altitude": state["current_payload"]["altitude"],
        "accuracy": state["current_payload"]["accuracy"],
    })


@app.get("/gettime")
async def get_time():
    return JSONResponse(content=state["current_time"])


# Optional: keep static/ mounted if you ever re-enable a web UI later
app.mount("/", StaticFiles(directory="static", html=True), name="static")