"""Signal notifications via signal-cli (host, per-user linked profile).

Sending is always "Note to Self": the recipient is the account owner, never a
third party. The service never logs message bodies or account identifiers.
"""
import os
import shutil
import subprocess

from app.core.config import settings


def signal_profile_dir(user_id) -> str | None:
    """Return the per-user signal-cli config dir if configured."""
    root = (settings.signal_config_root or "").strip()
    if not root:
        return None
    return os.path.join(root, str(user_id))


def signal_binary() -> str | None:
    binary = (settings.signal_cli_bin or "").strip()
    if not binary:
        return None
    if os.path.isabs(binary):
        return binary if os.path.isfile(binary) and os.access(binary, os.X_OK) else None
    return shutil.which(binary)


def send_note_to_self(*, account: str, text: str, profile_dir: str | None = None) -> tuple[bool, str]:
    """Send a message to the account's own "Note to Self" chat."""
    account = (account or "").strip()
    body = (text or "").strip()
    if not account:
        return False, "brak konta Signal"
    if not body:
        return False, "pusta treść"

    binary = signal_binary()
    if not binary:
        return False, "signal-cli nie jest zainstalowany"

    if profile_dir:
        if not os.path.isdir(profile_dir):
            return False, "profil Signal nie jest podłączony"
        cmd = [binary, "--config", profile_dir, "-a", account, "send", "--note-to-self", "-m", body]
    else:
        cmd = [binary, "-a", account, "send", "--note-to-self", "-m", body]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=max(5, settings.signal_timeout_seconds),
            check=False,
        )
    except FileNotFoundError:
        return False, "signal-cli nie jest zainstalowany"
    except subprocess.TimeoutExpired:
        return False, "signal-cli przekroczył limit czasu"
    except OSError:
        return False, "nie można uruchomić signal-cli"

    if proc.returncode != 0:
        # stderr may contain transport diagnostics; keep it short and never include the body.
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        reason = detail[-1][:200] if detail else f"signal-cli kod {proc.returncode}"
        return False, reason
    return True, "wysłano"
