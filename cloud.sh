#!/bin/bash
set -eu
cd "$(dirname "$0")"
source .venv/bin/activate
set -a
source .env
export DATABASE_URL="postgresql+asyncpg://sentinel:$POSTGRES_PASSWORD@127.0.0.1:55432/sentinel"
export REDIS_URL=redis://127.0.0.1:56379/0
export PYTHONPATH="$PWD/backend"
export CHROMIUM_PATH=/usr/bin/chromium
export ALLOW_LOCALHOST_TESTING=true
export DEV_NO_SANDBOX=true
set +a
exec "$@"
