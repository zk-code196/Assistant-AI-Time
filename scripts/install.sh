#!/usr/bin/env bash
# Assistant AI Time - local installer / upgrade helper.
# Safe to re-run: existing .env and application data are never overwritten.
set -euo pipefail

APP="Assistant AI Time"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

log() { printf '\n[%s] %s\n' "$APP" "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "Missing required command: $1"; }

log "Checking prerequisites"
need podman
need python3

if command -v podman-compose >/dev/null 2>&1; then
  COMPOSE=(podman-compose)
elif podman compose version >/dev/null 2>&1; then
  COMPOSE=(podman compose)
else
  die "Install podman-compose or enable the 'podman compose' plugin"
fi

for tool in signal-cli java ollama opencode; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    printf 'WARNING: %s not found in PATH; the related feature will not work until it is installed.\n' "$tool"
  fi
done

if [ ! -f .env ]; then
  log "Creating .env from .env.example"
  cp .env.example .env
  python3 - <<'PY'
from pathlib import Path
import base64
import os
import re
import secrets

path = Path('.env')
text = path.read_text()
password = secrets.token_urlsafe(24)

def replace(key, value):
    global text
    pattern = rf'(?m)^{re.escape(key)}=.*$'
    if re.search(pattern, text):
        text = re.sub(pattern, f'{key}={value}', text, count=1)
    else:
        text += f'\n{key}={value}\n'

replace('SECRET_KEY', secrets.token_urlsafe(48))
replace('MASTER_KEY', base64.urlsafe_b64encode(os.urandom(32)).decode())
replace('POSTGRES_PASSWORD', password)
replace('DATABASE_URL', f'postgresql+psycopg://assistant:{password}@db:5432/assistant')
path.write_text(text)
print('Generated SECRET_KEY, MASTER_KEY and POSTGRES_PASSWORD in .env')
PY
else
  log "Keeping existing .env (secrets are not overwritten)"
fi

if grep -q '^BASE_URL=http://localhost:8080$' .env; then
  BASE_URL=""
  if [ -t 0 ]; then
    read -r -p "Public BASE_URL [http://localhost:8080]: " BASE_URL
  fi
  BASE_URL="${BASE_URL:-http://localhost:8080}"
  python3 - "$BASE_URL" <<'PY'
import re
import sys
from pathlib import Path

path = Path('.env')
path.write_text(re.sub(r'(?m)^BASE_URL=.*$', 'BASE_URL=' + sys.argv[1], path.read_text(), count=1))
PY
fi

log "Building images"
"${COMPOSE[@]}" build

log "Starting database"
"${COMPOSE[@]}" up -d db

log "Applying database migrations"
"${COMPOSE[@]}" run --rm api alembic upgrade head

log "Starting all services"
"${COMPOSE[@]}" up -d

log "Waiting for API health"
healthy=0
for _ in $(seq 1 30); do
  if "${COMPOSE[@]}" exec -T api python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/api/health', timeout=2).read().decode())" 2>/dev/null | grep -q '"status":"ok"'; then
    healthy=1
    break
  fi
  sleep 2
done
[ "$healthy" = 1 ] || die "API did not become healthy; check: ${COMPOSE[*]} logs api"

log "Installation complete"
printf 'Portal:      %s\n' "$(grep '^BASE_URL=' .env | cut -d= -f2-)"
printf 'Status:      %s ps\n' "${COMPOSE[*]}"
printf 'Admin setup: %s run --rm api python create_admin.py\n' "${COMPOSE[*]}"
printf 'Upgrade:     update the source/tarball, then re-run this script\n'
