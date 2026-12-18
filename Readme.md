# Assistant AI Time

This repository and system was created with the dominant role of OpenCode/Big Pickle LLM.

Assistant AI Time is a self-hosted web portal for managing personal AI-assisted tasks. Each user has an isolated account, can create one-time or recurring tasks, run them manually or on a schedule, and receive result notifications.

## What the project includes

- **Web UI (React + Vite)**: login/registration, task list and task editor, AI chat, settings/profile, and an admin user panel.
- **API (FastAPI, Python)**: authentication, task CRUD/run endpoints, AI chat/assessment endpoints, settings and model listing.
- **Worker (Python)**: polls the database queue, executes scheduled/manual task runs, stores results, and sends notifications.
- **Database (PostgreSQL)**: stores users, verification codes, tasks, schedules, runs, and encrypted secrets.
- **Reverse proxy (Nginx)**: serves the built frontend and proxies `/api` to the API container.

## Main capabilities

- E-mail registration with a 6-digit verification code (60 min TTL), then admin approval before activation.
- Login by username or e-mail; roles `admin`/`user`; account statuses `pending`/`active`/`blocked`.
- Users can manage only their own tasks, runs, chat, and profile data. Admins manage accounts but do not have access to task content/results.
- Task scheduling (one-time / recurring), manual run, run history, and encrypted per-task secrets (Fernet / `MASTER_KEY`).
- AI adapter with selectable provider and model per user:
  - `opencode` (CLI, e.g. `opencode run --model ...`)
  - `ollama` (CLI by default; optional HTTP API mode)
- Notifications to the owner only ("Note to Self"): e-mail (SMTP) and optional Signal via host `signal-cli`.
- UI language: English by default, with Polish available as a selectable language in settings.

## Stack

- Frontend: React, TypeScript, Vite
- Backend: Python 3.12, FastAPI, SQLAlchemy 2, Alembic
- Database: PostgreSQL 16
- Runtime: Podman + podman-compose (Nginx, PostgreSQL, API, worker containers)

## Installation

Two supported ways to install on another Linux machine:

1. **Release tarball (recommended)** - download `assistant-ai-time-<version>.tar.gz` and its `.sha256` file from [GitHub Releases](https://github.com/zk-code196/Assistant-AI-Time/releases), verify it with `sha256sum -c`, unpack, then run `./scripts/install.sh`. The archive includes the prebuilt frontend, so Node/npm is not required.
2. **From source** - `git clone` this repository, build the frontend with `npm ci && npm run build` inside `frontend/`, then run `./scripts/install.sh`.

See [Install.md](./Install.md) for prerequisites, configuration, and upgrade steps.

## Quick start (Podman)

See [Install.md](./Install.md) for full installation and configuration details.

```bash
cp .env.example .env
# edit .env (set SECRET_KEY, MASTER_KEY, POSTGRES_PASSWORD, BASE_URL, etc.)

podman compose build
podman compose up -d db
podman compose run --rm api alembic upgrade head
podman compose up -d
```

Open `http://localhost:8080` (or the configured host/port).

## Documentation

- [Install.md](./Install.md) - installation, configuration, TLS, operations
- [Manual.md](./Manual.md) - quick reference for portal and container operations
- [Agent.md](./Agent.md) - project rules/notes for coding agents
- [Tools.md](./Tools.md) - tools and technologies
- [Skills.md](./Skills.md) - project capabilities/skills map
