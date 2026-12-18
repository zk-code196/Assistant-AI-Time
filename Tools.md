# Tools.md - Tools and Technologies

## Runtime / platform
- **Podman + podman-compose** - container runtime and compose orchestration.
- **PostgreSQL 16** (`docker.io/library/postgres:16-alpine`) - primary database.
- **Nginx** (`docker.io/library/nginx:1.27-alpine`) - serves frontend static files and proxies `/api`.

## Backend
- **Python 3.12** (container base image: `python:3.12-slim`).
- **FastAPI + Uvicorn** - HTTP API.
- **SQLAlchemy 2 + psycopg** - database access.
- **Alembic** - schema migrations.
- **Pydantic / pydantic-settings** - schemas and configuration.
- **python-jose + passlib/bcrypt** - JWT auth and password hashing.
- **cryptography (Fernet)** - encryption of stored secrets (`MASTER_KEY`).

## Frontend
- **React + TypeScript + Vite** - SPA frontend.
- Built static assets served by Nginx (`frontend/dist`).

## AI / integrations
- **OpenCode CLI** (`opencode run`) - optional LLM provider via local CLI.
- **Ollama CLI** - default local LLM provider (`ollama run` / `ollama list`). HTTP API mode is optional fallback.
- **SMTP** - e-mail verification codes and notifications.
- **signal-cli** (host binary, optional) - Signal "Note to Self" notifications.

## Key project files
- `docker-compose.yml` - Podman compose services (db/api/worker/web).
- `backend/Dockerfile` - backend image for API and worker.
- `backend/app/main.py` - FastAPI entrypoint.
- `backend/app/workers/runner.py` - background worker.
- `backend/app/services/llm_adapter.py` - LLM provider adapter.
- `docker/nginx/default.conf` - Nginx routing.
- `.env.example` - configuration template.
