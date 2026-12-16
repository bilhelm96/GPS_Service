FROM python:3.12-slim-bookworm

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
      gpsd \
      gpsd-clients \
      i2c-tools \
      mosquitto && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY mosquitto.conf /etc/mosquitto/mosquitto.conf
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

COPY app.py .
COPY i2c_bridge.py ./
COPY static/ ./static/

EXPOSE 1883 8080

ENTRYPOINT ["/entrypoint.sh"]