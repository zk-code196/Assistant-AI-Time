# Skills.md - Project Capabilities / Skills Map

## Product capabilities
- User registration with e-mail verification code and admin approval.
- Authentication (username or e-mail) with role-based access (`admin` / `user`).
- Personal task management (CRUD), one-time and recurring schedules, manual run.
- Background execution worker with run history and result storage.
- AI chat and AI task-feasibility assessment.
- Per-user LLM provider/model selection (`opencode` or `ollama`) with model listing.
- Owner-only notifications (e-mail / optional Signal "Note to Self").
- Encrypted task secrets at rest; secrets never returned by API.
- English UI by default, Polish selectable in settings.

## Engineering skills exercised in this codebase
- FastAPI API design and dependency-based auth.
- SQLAlchemy modeling and Alembic migrations.
- Background queue/worker processing with PostgreSQL.
- Provider-adapter pattern for LLM integrations.
- Secure handling of secrets (Fernet encryption, masked outputs).
- Containerized deployment with Podman Compose.
- React SPA frontend with simple i18n.

## Operational skills needed
- Podman / podman-compose administration.
- PostgreSQL backup/restore basics.
- Reverse proxy / TLS setup (Nginx, Caddy, or external proxy).
- SMTP and optional Signal (`signal-cli`) configuration.
- OpenCode/Ollama runtime setup (depending on selected LLM provider).
