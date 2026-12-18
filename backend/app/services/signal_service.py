"""Signal notifications via signal-cli (host, per-user linked profile).

Sending is always "Note to Self": the recipient is the account owner, never a
third party. The service never logs message bodies or account identifiers.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field

from app.core.config import settings


@dataclass
class LinkState:
    status: str = "idle"  # idle|linking|linked|error|timeout
    uri: str | None = None
    message: str = ""
    device_name: str = ""
    started_at: float = 0.0
    proc: subprocess.Popen[str] | None = field(default=None, repr=False)


_LINKS: dict[str, LinkState] = {}
_LOCK = threading.Lock()
_URI_RE = re.compile(r"(sgnl://\S+|https://signal\.\S+|https://signal\.group\S+)")


def _safe_device_name(username: str | None, user_id: str) -> str:
    base = (username or "user").strip().lower()
    base = re.sub(r"[^a-z0-9._-]+", "-", base).strip("-._") or "user"
    return f"assistant-{base}"[:50]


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


def _accounts_file(profile_dir: str) -> str:
    return os.path.join(profile_dir, "data", "accounts.json")


def is_profile_linked(profile_dir: str | None, account: str | None = None) -> bool:
    if not profile_dir:
        return False
    path = _accounts_file(profile_dir)
    if not os.path.isfile(path):
        return False
    try:
        data = json.loads(open(path, "r", encoding="utf-8").read())
    except Exception:
        # If accounts.json exists but is unreadable, treat as not confidently linked.
        return False
    accounts = data.get("accounts") or []
    if not isinstance(accounts, list) or not accounts:
        return False
    wanted = (account or "").strip()
    if not wanted:
        return True
    for a in accounts:
        if not isinstance(a, dict):
            continue
        num = str(a.get("number") or "").strip()
        uid = str(a.get("uuid") or "").strip()
        if wanted and wanted in {num, uid}:
            return True
    # Profile has accounts but not the selected one.
    return False


def get_link_status(*, user_id: str, account: str | None = None) -> dict:
    profile_dir = signal_profile_dir(user_id)
    with _LOCK:
        st = _LINKS.get(str(user_id))
        if st and st.status == "linking":
            _refresh_locked(str(user_id), st)
        snapshot = {
            "status": st.status if st else "idle",
            "uri": st.uri if st else None,
            "message": st.message if st else "",
            "device_name": st.device_name if st else "",
        }
    linked = is_profile_linked(profile_dir, account)
    if linked:
        # Don't leak an old URI once linked.
        snapshot["status"] = "linked"
        snapshot["uri"] = None
        if not snapshot["message"]:
            snapshot["message"] = "Signal profile is linked."
    elif snapshot["status"] == "idle":
        snapshot["message"] = "Signal profile is not linked."
    snapshot["linked"] = linked
    snapshot["profile_dir_configured"] = bool(profile_dir)
    snapshot["signal_cli_available"] = bool(signal_binary())
    return snapshot


def _refresh_locked(user_id: str, st: LinkState) -> None:
    proc = st.proc
    if not proc:
        return
    rc = proc.poll()
    if rc is None:
        # Still waiting for scan/confirmation.
        # If URI never appeared after a short while, keep waiting but expose message.
        if not st.uri and time.time() - st.started_at > 15:
            st.message = "Waiting for signal-cli to provide a linking QR..."
        return
    # Process finished.
    out = ""
    err = ""
    try:
        if proc.stdout:
            out = proc.stdout.read() or ""
    except Exception:
        out = ""
    try:
        if proc.stderr:
            err = proc.stderr.read() or ""
    except Exception:
        err = ""
    text = "\n".join([out.strip(), err.strip()]).strip()
    if rc == 0:
        st.status = "linked"
        st.uri = None
        st.message = "Signal profile linked successfully."
    else:
        # Common case: timeout while waiting for scan.
        lower = text.lower()
        if "timed out" in lower or "timeout" in lower:
            st.status = "timeout"
            st.message = "Link request timed out. Generate a new QR and scan it."
        else:
            st.status = "error"
            lines = [l.strip() for l in text.splitlines() if l.strip()]
            # Avoid leaking URI; it was already shown intentionally, but keep messages clean.
            lines = [l for l in lines if not l.startswith("sgnl://")]
            st.message = (lines[-1] if lines else f"signal-cli exited with code {rc}")[:300]
        st.uri = None
    st.proc = None


def _reader(user_id: str, proc: subprocess.Popen[str]) -> None:
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            m = _URI_RE.search(line)
            if m:
                with _LOCK:
                    st = _LINKS.get(user_id)
                    if st and st.proc is proc:
                        st.uri = m.group(1)
                        st.status = "linking"
                        st.message = "Scan the QR code in Signal (Linked devices)."
            # else ignore non-URI output to avoid leaking sensitive info into status
    except Exception:
        pass
    finally:
        # Ensure final state is refreshed.
        with _LOCK:
            st = _LINKS.get(user_id)
            if st and st.proc is proc:
                _refresh_locked(user_id, st)


def start_link(*, user_id: str, username: str | None = None, account: str | None = None, force: bool = False) -> dict:
    profile_dir = signal_profile_dir(user_id)
    if not profile_dir:
        return {"ok": False, "status": "error", "message": "SIGNAL_CONFIG_ROOT is not configured on the server."}
    binary = signal_binary()
    if not binary:
        return {"ok": False, "status": "error", "message": "signal-cli is not installed on the server."}

    if not force and is_profile_linked(profile_dir, account):
        return {"ok": True, "status": "linked", "linked": True, "uri": None, "message": "Signal profile is already linked."}

    os.makedirs(profile_dir, exist_ok=True)
    device_name = _safe_device_name(username, str(user_id))

    with _LOCK:
        existing = _LINKS.get(str(user_id))
        if existing and existing.status == "linking" and existing.proc and existing.proc.poll() is None:
            # Already linking; return current URI if present.
            return {
                "ok": True,
                "status": "linking",
                "linked": False,
                "uri": existing.uri,
                "message": existing.message or "Linking in progress.",
                "device_name": existing.device_name,
            }
        # Stop stale process if any.
        if existing and existing.proc and existing.proc.poll() is None:
            try:
                existing.proc.terminate()
            except Exception:
                pass

        cmd = [binary, "--config", profile_dir, "link", "-n", device_name]
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except Exception:
            return {"ok": False, "status": "error", "message": "Could not start signal-cli link process."}

        st = LinkState(status="linking", uri=None, message="Starting Signal linking...", device_name=device_name, started_at=time.time(), proc=proc)
        _LINKS[str(user_id)] = st

    t = threading.Thread(target=_reader, args=(str(user_id), proc), daemon=True)
    t.start()

    # Give the process a moment to emit the URI.
    for _ in range(30):
        with _LOCK:
            cur = _LINKS.get(str(user_id))
            uri = cur.uri if cur else None
            status = cur.status if cur else "linking"
            msg = cur.message if cur else ""
            proc_done = cur.proc.poll() is not None if cur and cur.proc else False
        if uri or proc_done:
            break
        time.sleep(0.2)

    return get_link_status(user_id=str(user_id), account=account) | {"ok": True, "device_name": device_name}


def send_note_to_self(*, account: str, text: str, profile_dir: str | None = None) -> tuple[bool, str]:
    """Send a message to the account's own \"Note to Self\" chat."""
    account = (account or "").strip()
    body = (text or "").strip()
    if not account:
        return False, "missing Signal account"
    if not body:
        return False, "empty message"

    binary = signal_binary()
    if not binary:
        return False, "signal-cli is not installed"

    if profile_dir:
        if not os.path.isdir(profile_dir):
            return False, "Signal profile is not linked"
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
        return False, "signal-cli is not installed"
    except subprocess.TimeoutExpired:
        return False, "signal-cli timed out"
    except OSError:
        return False, "could not run signal-cli"

    if proc.returncode != 0:
        # stderr may contain transport diagnostics; keep it short and never include the body.
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        reason = detail[-1][:200] if detail else f"signal-cli exit code {proc.returncode}"
        return False, reason
    return True, "sent"
