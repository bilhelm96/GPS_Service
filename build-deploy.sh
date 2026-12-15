#!/usr/bin/env bash
set -euo pipefail

IMAGE="bilhelm96/gps-service"
DATE_TAG="$(date +%Y-%m-%d)"

docker buildx build \
  --push \
  --platform linux/arm64,linux/amd64 \
  --tag "${IMAGE}:${DATE_TAG}" \
  --tag "${IMAGE}:latest" .