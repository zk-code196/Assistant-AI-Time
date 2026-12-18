ASSISTANT AI TIME - QUICK CHEATSHEET
============================

Project directory (always run compose commands here):
  cd /home/test/Project/Assistant

Portal addresses:
  Local/LAN:  http://10.0.0.93:8080
  Configured public BASE_URL: see .env (currently https://super.rf.pl:8000)
  Web container maps host port 8080 -> container port 80.


MAIN PORTAL ELEMENTS
--------------------
Login / Register
  - Register with e-mail + 6-digit code (60 min TTL), then admin approves account.
  - Login by username or e-mail.

Dashboard (/)
  - Full-width list of your tasks, sorted by next_run_at.
  - Open a task to see details, run history, results and notification status.

New task (/tasks/new)
  - Title + Description/instruction for AI: the main goal of the task.
  - Additional instruction (prompt): action-specific details (format, length, constraints).
  - Schedule: once / minutely / hourly / daily / weekly / monthly / yearly.
  - Notification channels: e-mail and/or Signal (owner only, "Note to Self").
  - AI assessment is advisory; you can still save a task despite warnings.

Chat
  - AI chat uses the currently selected LLM provider/model.

Settings
  - Language, theme, background, timezone.
  - LLM provider/model: OpenCode (CLI) or Ollama (CLI).
  - Signal account number + "Link/show QR": scan QR in Signal -> Linked devices.
  - "Generate new QR" only for a fresh/expired link request.

Admin
  - Admin is a role, not a status.
  - User statuses: pending | active | blocked.
  - System keeps at least 2 active admins.
  - Admin cannot read task/chat content or results.


MAIN CONTAINERS
---------------
  assistant-db      PostgreSQL 16 (persistent volume postgres_data)
  assistant-api     FastAPI API (http://...:8000/api)
  assistant-worker  Background task runner (no inbound port)
  assistant-web     Nginx static frontend + /api proxy (host port 8080)

Configuration:
  .env              Local runtime config (not committed)
  .env.example      Documentation template
  docker-compose.yml
  docker/nginx/default.conf
  frontend/dist     Built frontend served by Nginx
  backend/          FastAPI app, migrations, worker, LLM/Signal services

Signal/AI host dependencies mounted into api/worker:
  /usr/local/bin/signal-cli       signal-cli wrapper (Java 25)
  /opt/signal-cli-0.14.11
  /opt/temurin-25-jre
  /srv/signal-profiles            per-user profiles: <root>/<user_id>
  /usr/local/bin/ollama           Ollama CLI (connects to host Ollama service)
  /usr/local/bin/opencode         OpenCode CLI


BASIC COMPOSE ACTIONS
---------------------
Status:
  podman compose ps
  podman ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"

Start all services:
  podman compose up -d

Stop all services (containers remain):
  podman compose stop

Start stopped services again:
  podman compose start

Restart all services:
  podman compose restart

Stop and remove containers (data volume is kept):
  podman compose down

Build/rebuild images after Dockerfile changes:
  podman compose build

Apply database migrations:
  podman compose run --rm api alembic upgrade head

Logs:
  podman compose logs -f api
  podman compose logs -f worker
  podman compose logs -f web
  podman logs --tail=50 assistant-api


RELOAD / RESTART NOTES
----------------------
API code reload:
  assistant-api runs uvicorn with --reload, so backend Python changes reload
  automatically. For env/compose/mount changes, restart/recreate the container:
    podman restart assistant-api

Worker code changes:
  Worker does not auto-reload; restart it:
    podman restart assistant-worker

Nginx config reload (after editing docker/nginx/default.conf):
  podman exec assistant-web nginx -t
  podman exec assistant-web nginx -s reload

Frontend rebuild:
  Build frontend (on a host with node/npm), copy output to frontend/dist,
  then reload/restart web:
    podman restart assistant-web

Full clean restart (keeps PostgreSQL data volume):
  cd /home/test/Project/Assistant
  podman compose down
  podman compose up -d

If port/container names are stale after many recreates:
  podman ps -a
  podman rm -f assistant-web assistant-api assistant-worker
  podman compose up -d


USEFUL EXTRAS
-------------
Database shell:
  podman exec -it assistant-db psql -U assistant -d assistant

List users / Signal accounts:
  podman exec assistant-db psql -U assistant -d assistant \
    -c "select id,email,username,role,status,llm_provider,llm_model,signal_account from users;"

PostgreSQL backup:
  podman compose exec -T db pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > backup.sql

Create first admin (if missing):
  podman compose run --rm api python create_admin.py

Health check:
  podman exec assistant-api python -c \
    "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/api/health').read().decode())"
  Expected: {"status":"ok","app":"Assistant AI Time"}

Do not commit real secrets (.env, keys, tokens, DB passwords).
