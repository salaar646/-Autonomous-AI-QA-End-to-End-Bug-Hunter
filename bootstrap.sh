#!/bin/bash
set -eu
umask 077
if [ ! -e .env ]; then
  python - <<'PY'
import secrets
with open('.env','x') as f:
 for name in ('DASHBOARD_PASSWORD','JWT_SECRET','VAULT_KEY','POSTGRES_PASSWORD'):
  print(name+'='+secrets.token_hex(32),file=f)
 print('COOKIE_SECURE=false',file=f)
PY
fi
docker compose -f docker-compose.yml -f compose.cloud.yml up -d --wait db redis
