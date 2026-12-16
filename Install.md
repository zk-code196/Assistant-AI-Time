# Install.md - Assistant (Podman)

This guide installs the **Assistant** project on a Linux server using **Podman + podman-compose**.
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



Verify:

podman version 5.4.2
Docker Compose version 2.26.1-4

## 2. Get the project

Place the project in a directory, for example:



If you are using this repository copy, you are already in the project directory.

## 3. Configure environment

Create  from the template:



Edit  and set at least:

-  - long random secret (JWT/signing)
-  - Fernet key (encrypts stored task secrets)
-  - PostgreSQL password
-  - must match PostgreSQL credentials/host/db
-  - public/local URL (e.g. )
-  - timezone

Generate secrets:

HIfgS289C9p3faAFtlD_aUZ6DViGUJNDuZvzt8iGBgRbW1Ry8ccxHpyw_LaZ75Q6
CWDbnfV8QIdlEXlCsf2JCl4yQ8f3ceBfMX6eoHt2Bx8=

### Important notes

- Do not commit .
-  is for local development only. Never enable it on a shared/LAN/public host.
- For Ollama running on the host, the default is .

## 4. Start the stack (Podman)

From the project root ():



Check status:



Open the app:

- 

## 5. Create the first admin user

After migrations and a running API:



Then sign in with the created admin account.

## 6. Optional integrations

### OpenCode CLI (LLM provider)

If you use , mount the OpenCode binary and config into  and  in  (see commented volume examples), and set:

- 
- 

### Ollama (LLM provider)

Run Ollama on the host and set:

- 
- 
- 

### SMTP (e-mail)

Set , , , , , .

### Signal (optional)

Signal delivery uses host  and per-user linked profiles. Mount , Java runtime (if needed), and profile directory into / and configure:

- 
- 

## 7. TLS / public access

For production/public access, put TLS in front of the  container (port 8080) using a reverse proxy such as:

- Caddy (recommended, automatic Let's Encrypt)
- Nginx + certbot on the host
- an external reverse proxy

Set .

## 8. Updates



## 9. Backup / restore (PostgreSQL)

Backup:



Restore (careful: overwrites data):



## 10. Troubleshooting

- **DB connection errors**: check  health () and .
- **Migrations fail**: run  and verify credentials.
- **Ollama not reachable from container**: ensure Ollama listens on a host interface reachable from Podman and  is correct.
- **No e-mail delivery**: verify SMTP settings and server logs.
- **Signal not delivered**: verify  mount/path and linked profile in .
