# Agent.md - Assistant AI Time Project

## Purpose
This repository contains the MVP of **Assistant AI Time**: a self-hosted web portal where users register, manage their own AI-assisted tasks, run them on a schedule or manually, and receive notifications.

## Core rules
- Stack: Nginx + FastAPI (Python) + React + PostgreSQL + DB worker + Podman Compose. No Redis in MVP.
- Database is PostgreSQL (containerized in Podman for the default setup).
- Users see and manage only their own tasks/chats/runs/results.
- Registration: e-mail + 6-digit verification code (60 min TTL) -> account becomes `pending` -> admin approval required.
- Login by username or e-mail. Roles: `admin` / `user`.
- Admin manages account status (`pending|active|blocked`), role, and deletion. Admin must not access task content, chat content, or results.
- The system must always keep at least 2 active admins.
- Secrets (task credentials, integration tokens) are encrypted at rest (`MASTER_KEY` / Fernet), masked in UI, never logged and never returned by API.
- LLM integration uses an adapter (`LLM_PROVIDER`): `opencode` (CLI) or `ollama` (CLI by default, optional HTTP API). Provider/model is selectable per user.
- AI feasibility assessment is advisory; saving a task is allowed despite warnings.
- Notifications are sent only to the task owner ("Note to Self"), never to third parties.
- Signal integration uses host `signal-cli` (QR-linked account, per-user profile). E-mail uses SMTP.

## Development / operations notes
- Main runtime config is in `.env` (see `.env.example`).
- Default local entrypoint: `http://localhost:8080` (Nginx -> frontend + `/api` proxy -> FastAPI).
- Run DB migrations before starting app services: `podman compose run --rm api alembic upgrade head`.
- Do not commit real secrets (`.env`, keys, tokens, passwords).

## English-only project variant
This directory is the English version of the project (docs, config names, and default UI language are English; Polish remains available as a UI language option).
