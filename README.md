# GPS Docker Image for a Raspberry PI

## Descrption

## API Usage

The service exposes the latest GPS position and UTC timestamp via **HTTP REST** and **MQTT Pub/Sub**.

### JSON Payload Schema

```json
    "gps"{
        "latitude": float,
        "longitude": float,
        "altitude": float,
        "accuracy": float,
        "fixType": int,
    },
    "time": {
        "hour": int,
        "min": int,
        "sec": int,
    },
```
| Field | Type | Description |
| ----- | --------| ---------------------------------------- |
| hour | integer | UTC hour (0–23) |
| min | integer | UTC minute (0–59) |
| sec | integer | UTC second (0–59) |
| latitude | float | Latitude in decimal degrees (positive = North, negative = South) |
| longitude | float | Longitude in decimal degrees (positive = East, negative = West) |
| altitude | float | Altitude above mean sea level in meters |
| fixType | integer| GNSS fix status: 0/1 = No Fix, 2 = 2D Fix, 3 = 3D Fix
| accuracy | float | GNSS fix area of uncertainy in meters |

**Coordinate Fallback Behavior**
- Live Fix (fixType >= 2): Reports current coordinates from the MAX-M10S and caches them in memory.
- Lost Sync (fixType < 2 after a prior fix): Retains and serves the last valid 2D/3D coordinates while reporting the current fixType.
- Cold Start (fixType < 2 before first fix): Serves DEFAULT_LAT, DEFAULT_LON, and DEFAULT_ALT configured via environment variables.

**API Options**
1. REST API (On-Demand Poll)
  - Endpoint: GET /getupdate: all data
  - Endpoint GET /getpos: Location data
  - Endpoint GET /gettime: Time data
  - Default Port: 8080 
  - Content-Type: application/json
  - Example Request: `curl -s http://<device-ip>:8080/getupdate`
  - Web Test UI :Navigating to `http://<device-ip>:8080/` serves the built-in test page (index.html + script.js) for on-demand REST inspection.

2. MQTT Pub/Sub (Embedded Broker)
An Eclipse Mosquitto broker runs inside the container on port 1883 (anonymous access enabled by default). The GPS service publishes the JSON payload once per POLL_INTERVAL.
- Broker: `<device-ip>:1883`
- Topic header is configurable via the MQTT_TOPIC environment variable
- Subtopics are /gps and /time
- QoS: 0 (not retained)
- Example Subscriber (mosquitto_sub):
```Bash
mosquitto_sub -h <device-ip> -p 1883 -t "trailer/gps"
```
## Hardware Connection

### I2C
Connect the GPS I2C pins to Raspberry Pi.
| GPS Connection | RPI GPIO PIN |
| -------------- | ------------ |
| 3.3V | Pin 1 (3.3V) |
| GND | Pin 6 (GND) |
| SDA | Pin 2 (GPIO2 / SDA) |
| SCL | Pin 5 (GPIO3 / SCL) |

Enable I2C in /boot/firmware/config.txt:
Add or ensure the following line is present under [all]:
`dtparam=i2c_arm=on`

### Serial
Connect the breakout's TX / RX / 3V3 / GND through-hole pins to the Raspberry Pi primary UART.
| GPS Connection | RPI GPIO PIN |
| -------------- | ------------ |
| 3.3V | Pin 1 (3.3V) |
| GND | Pin 6 (GND) |
| TX | Pin 10 (GPIO15 / RXD0) |
| RX | Pin 8 (GPIO14 / TXD0) |

Enable UART in /boot/firmware/config.txt:
Add or ensure the following line is present under [all]:
`dtparam=uart0=on`

Disable the serial console in /boot/firmware/cmdline.txt:
Remove console=serial0,115200 (or console=ttyAMA0,115200) from the single-line boot arguments if present, keeping console=tty1.

## Running the container

### Command line

**Run the I2C container from the command line**
```
docker run -d \
  --name gps-service \
  --restart unless-stopped \
  --device /dev/i2c-1:/dev/i2c-1 \
  -p 1883:1883 \
  -p 8080:8080 \
  -e GPS_DEVICE="/dev/i2c-1" \
  -e GPSD_HOST="127.0.0.1" \
  -e GPSD_PORT="2947" \
  -e MQTT_HOST="127.0.0.1" \
  -e MQTT_PORT="1883" \
  -e MQTT_TOPIC="trailer" \
  -e HTTP_PORT="8080" \
  -e DEFAULT_LAT="39.773200" \
  -e DEFAULT_LON="-74.885400" \
  -e DEFAULT_ALT="40.0" \
  bilhelm96/gps-service:latest
```

**Run the Serial container from the command line**
```
docker run -d \
  --name gps-service \
  --restart unless-stopped \
  --device /dev/ttyAMA0:/dev/ttyAMA0 \
  -p 1883:1883 \
  -p 8080:8080 \
  -e GPS_DEVICE="/dev/ttyAMA0" \
  -e GPS_BAUD="9600" \
  -e GPSD_HOST="127.0.0.1" \
  -e GPSD_PORT="2947" \
  -e MQTT_HOST="127.0.0.1" \
  -e MQTT_PORT="1883" \
  -e MQTT_TOPIC="trailer" \
  -e HTTP_PORT="8080" \
  -e DEFAULT_LAT="39.773200" \
  -e DEFAULT_LON="-74.885400" \
  -e DEFAULT_ALT="40.0" \
  bilhelm96/gps-service:latest
```

### Docker Compose

**I2C GPS compose.yaml**
```
services:
  gps-service:
    image: bilhelm96/gps-service:latest
    container_name: gps-service
    restart: unless-stopped
    devices:
      - "/dev/i2c-1:/dev/i2c-1"
    ports:
      - "1883:1883"
      - "8080:8080"
    environment:
      GPS_DEVICE: "/dev/i2c-1"
      GPSD_HOST: "127.0.0.1"
      GPSD_PORT: "2947"
      MQTT_HOST: "127.0.0.1"
      MQTT_PORT: "1883"
      MQTT_TOPIC: "trailer"
      HTTP_PORT: "8080"
      DEFAULT_LAT: "39.773200"
      DEFAULT_LON: "-74.885400"
      DEFAULT_ALT: "40.0"
```
**Serial GPS compose.yaml**
```
services:
  gps-service:
    image: bilhelm96/gps-service:latest
    container_name: gps-service
    restart: unless-stopped
    devices:
      - "/dev/ttyAMA0:/dev/ttyAMA0"
    ports:
      - "1883:1883"
      - "8080:8080"
    environment:
      GPS_DEVICE: "/dev/ttyAMA0"
      GPS_BAUD: "9600"
      GPSD_HOST: "127.0.0.1"
      GPSD_PORT: "2947"
      MQTT_HOST: "127.0.0.1"
      MQTT_PORT: "1883"
      MQTT_TOPIC: "trailer"
      HTTP_PORT: "8080"
      DEFAULT_LAT: "39.773200"
      DEFAULT_LON: "-74.885400"
      DEFAULT_ALT: "40.0"
```