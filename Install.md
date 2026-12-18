# Install.md - Assistant AI Time (Podman)

This guide installs the **Assistant AI Time** project on a Linux server using **Podman + podman-compose**.
The default setup runs PostgreSQL, API, worker, and Nginx as containers.

## 1. Requirements

- Linux host (tested on Debian 13)
- Podman and podman-compose
- Git
- (Optional) Node.js/npm if you want to rebuild the frontend
- (Optional) OpenCode CLI or Ollama for AI features
- (Optional) signal-cli + Java runtime for Signal notifications
- (Optional) SMTP account for e-mail verification/notifications

### Install base packages (Debian/Ubuntu)

```bash
sudo apt-get update
sudo apt-get install -y podman podman-compose git
```

Verify:

```bash
podman --version
podman compose version
```

## 2. Get the project

### Option A: release tarball (recommended)

Download the archive and checksum from GitHub Releases, verify it, then unpack:

```bash
VERSION=0.1.0
curl -fsSLO "https://github.com/zk-code196/Assistant-AI-Time/releases/download/v${VERSION}/assistant-ai-time-${VERSION}.tar.gz"
curl -fsSLO "https://github.com/zk-code196/Assistant-AI-Time/releases/download/v${VERSION}/assistant-ai-time-${VERSION}.tar.gz.sha256"
sha256sum -c "assistant-ai-time-${VERSION}.tar.gz.sha256"
tar xzf "assistant-ai-time-${VERSION}.tar.gz"
cd "assistant-ai-time-${VERSION}"
```

The tarball contains the prebuilt frontend, so Node/npm is not needed on the target machine.

### Option B: build from source

```bash
git clone https://github.com/zk-code196/Assistant-AI-Time.git
cd Assistant-AI-Time
(cd frontend && npm ci && npm run build)
```

### Option C: automated install (both options)

From the project root, run:

```bash
./scripts/install.sh
```

The script creates `.env` with generated secrets only when it does not exist yet, builds the images, applies database migrations, starts the stack, and checks API health. It is safe to re-run after an update.

## 3. Configure environment

Create `.env` from the template:

```bash
cp .env.example .env
```

Edit `.env` and set at least:

- `SECRET_KEY` - long random secret (JWT/signing)
- `MASTER_KEY` - Fernet key (encrypts stored task secrets)
- `POSTGRES_PASSWORD` - PostgreSQL password
- `DATABASE_URL` - must match PostgreSQL credentials/host/db
- `BASE_URL` - public/local URL (e.g. `https://super.rf.pl`)
- `TZ` - timezone

Generate secrets:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### Important notes

- Do not commit `.env`.
- `AUTH_DEV_SHOW_CODES=true` is for local development only. Never enable it on a shared/LAN/public host.
- For Ollama running on the host, default CLI mode uses `OLLAMA_BIN=ollama` and `OLLAMA_HOST=http://host.containers.internal:11434`.

## 4. Start the stack (Podman)

From the project root (`/home/test/Project/Assistant`):

```bash
podman compose build
podman compose up -d db
podman compose run --rm api alembic upgrade head
podman compose up -d
```

Check status:

```bash
podman compose ps
podman compose logs -f api
```

Open the app:

- `http://localhost:8080` (or your configured public URL)

## 5. Create the first admin user

After migrations and a running API:

```bash
podman compose run --rm api python create_admin.py
```

Then sign in with the created admin account.

## 6. Optional integrations

### OpenCode CLI (LLM provider)

If you use `LLM_PROVIDER=opencode`, mount the OpenCode binary and config into `api` and `worker` in `docker-compose.yml` and set:

- `OPENCODE_BIN=/usr/local/bin/opencode`
- `OPENCODE_MODEL=...`

### Ollama (LLM provider)

Default mode is **CLI** (same contact style as OpenCode): the app runs `ollama run` / `ollama list`.

Run Ollama on the host and set:

- `LLM_PROVIDER=ollama`
- `OLLAMA_MODE=cli`
- `OLLAMA_BIN=ollama` (or mounted path inside container)
- `OLLAMA_HOST=http://host.containers.internal:11434` (host Ollama service)
- `OLLAMA_MODEL=<installed-model>`

Mount the host `ollama` binary into `api`/`worker` (see `docker-compose.yml`).

Optional HTTP fallback mode (instead of CLI):

- `OLLAMA_MODE=http`
- `OLLAMA_BASE_URL=http://host.containers.internal:11434`

### SMTP (e-mail)

Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_USE_TLS`.

### Signal (optional)

Signal delivery uses host `signal-cli` and per-user linked profiles. Mount `signal-cli`, Java runtime (if needed), and profile directory into `api`/`worker` and configure:

- `SIGNAL_CLI_BIN`
- `SIGNAL_CONFIG_ROOT`

Users can link their own Signal device from **Settings** (QR code) when signal-cli is mounted.

## 7. TLS / public access

For production/public access, put TLS in front of the `web` container (port 8080) using a reverse proxy such as:

- Caddy (recommended, automatic Let's Encrypt)
- Nginx + certbot on the host
- an external reverse proxy

Set `BASE_URL=https://your-domain`.

## 8. Updates

```bash
git pull
podman compose build
podman compose run --rm api alembic upgrade head
podman compose up -d
```

Or re-run `./scripts/install.sh` after updating the source or unpacking a newer release tarball.

## 9. Backup / restore (PostgreSQL)

Backup:

```bash
podman compose exec -T db pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > backup.sql
```

Restore (careful: overwrites data):

```bash
cat backup.sql | podman compose exec -T db psql -U "$POSTGRES_USER" "$POSTGRES_DB"
```

## 10. Troubleshooting

- **DB connection errors**: check `db` health (`podman compose ps`) and `DATABASE_URL`.
- **Migrations fail**: run `podman compose logs db` and verify credentials.
- **Ollama not reachable from container**: ensure Ollama listens on a host interface reachable from Podman and `OLLAMA_HOST`/`OLLAMA_BASE_URL` is correct.
- **No e-mail delivery**: verify SMTP settings and server logs.
- **Signal not delivered**: verify `signal-cli` mount/path and linked profile in `SIGNAL_CONFIG_ROOT`.
