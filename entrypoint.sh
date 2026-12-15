#!/bin/sh
set -e

GPS_DEVICE="${GPS_DEVICE:-/dev/ttyAMA0}"

# Apply baud rate flag only when GPS_BAUD is set (used for UART/USB serial)
if [ -n "$GPS_BAUD" ]; then
  gpsd -n -s "$GPS_BAUD" -S 2947 "$GPS_DEVICE"
else
  gpsd -n -S 2947 "$GPS_DEVICE"
fi

# Give gpsd 1 second to initialize the GPS
sleep 1

# Start embedded Mosquitto broker in the background
mosquitto -c /etc/mosquitto/mosquitto.conf -d

# Start FastAPI REST + WebSocket server in the foreground
exec uvicorn app:app --host 0.0.0.0 --port "${HTTP_PORT:-8080}"