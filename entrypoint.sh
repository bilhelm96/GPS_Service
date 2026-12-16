#!/bin/sh
set -e

GPS_DEVICE="${GPS_DEVICE:-/dev/ttyAMA0}"

case "$GPS_DEVICE" in
  /dev/i2c-*)
    BUS_NUM="${GPS_DEVICE#/dev/i2c-}"
    I2C_BUS="$BUS_NUM" PTY_LINK="/tmp/gps_i2c" python3 /app/i2c_bridge.py &
    sleep 1
    gpsd -n -S 2947 /tmp/gps_i2c
    ;;
  *)
    if [ -n "$GPS_BAUD" ]; then
      gpsd -n -s "$GPS_BAUD" -S 2947 "$GPS_DEVICE"
    else
      gpsd -n -S 2947 "$GPS_DEVICE"
    fi
    ;;
esac

sleep 1

mosquitto -c /etc/mosquitto/mosquitto.conf -d
exec uvicorn app:app --host 0.0.0.0 --port "${HTTP_PORT:-8080}"