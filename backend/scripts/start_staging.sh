#!/usr/bin/env sh
set -eu

echo "[staging] Running Alembic migrations (upgrade heads)..."
alembic upgrade heads

if [ "${STAGING_AUTO_SEED:-false}" = "true" ]; then
  echo "[staging] Bootstrapping idempotent sample data (Core + AI + demo accounts)..."
  python -m scripts.bootstrap_staging
fi

PORT_TO_USE="${PORT:-8000}"
echo "[staging] Starting FastAPI Uvicorn on 0.0.0.0:${PORT_TO_USE} (TZ=${TZ:-Asia/Ho_Chi_Minh})..."
exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT_TO_USE}" \
  --proxy-headers \
  --forwarded-allow-ips='*'
