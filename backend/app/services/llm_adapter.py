import subprocess
from dataclasses import dataclass

import httpx

from app.core.config import settings


@dataclass
class LLMResult:
    ok: bool
    output: str
    error: str = ""
    exit_code: int = 0
    provider: str = ""
    model: str = ""


SUPPORTED_PROVIDERS = ("opencode", "ollama")


def normalize_provider(value: str | None) -> str:
    v = (value or settings.llm_provider or "opencode").strip().lower()
    return v if v in SUPPORTED_PROVIDERS else "opencode"


def default_model_for(provider: str) -> str:
    provider = normalize_provider(provider)
    if provider == "ollama":
        return (settings.llm_model or settings.ollama_model or "").strip()
    return (settings.llm_model or settings.opencode_model or "").strip()


def resolve_provider_model(provider: str | None = None, model: str | None = None) -> tuple[str, str]:
    p = normalize_provider(provider)
    m = (model or "").strip() or default_model_for(p)
    return p, m


def run_prompt(
    prompt: str,
    model: str | None = None,
    timeout: int | None = None,
    provider: str | None = None,
) -> LLMResult:
    p, m = resolve_provider_model(provider, model)
    if p == "ollama":
        if (settings.ollama_mode or "cli").strip().lower() == "http":
            return _run_ollama_http(prompt, model=m, timeout=timeout)
        return _run_ollama_cli(prompt, model=m, timeout=timeout)
    return _run_opencode(prompt, model=m, timeout=timeout)


def list_models(provider: str | None = None) -> dict:
    p = normalize_provider(provider)
    if p == "ollama":
        if (settings.ollama_mode or "cli").strip().lower() == "http":
            return _list_ollama_models_http()
        return _list_ollama_models_cli()
    return _list_opencode_models()


def _run_opencode(prompt: str, model: str, timeout: int | None = None) -> LLMResult:
    cmd = [
        settings.opencode_bin,
        "run",
        "--archived",
        "--agent",
        settings.opencode_agent,
        "--model",
        model or settings.opencode_model,
        "--",
        prompt,
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout or settings.opencode_timeout_seconds,
            check=False,
        )
    except FileNotFoundError:
        return LLMResult(ok=False, output="", error=f"OpenCode binary not found: {settings.opencode_bin}", exit_code=127, provider="opencode", model=model)
    except subprocess.TimeoutExpired:
        return LLMResult(ok=False, output="", error=f"OpenCode timeout after {timeout or settings.opencode_timeout_seconds}s", exit_code=124, provider="opencode", model=model)

    stdout = (proc.stdout or "").strip()
    stderr = (proc.stderr or "").strip()
    if proc.returncode != 0:
        return LLMResult(ok=False, output=stdout, error=stderr or f"OpenCode exited with code {proc.returncode}", exit_code=proc.returncode, provider="opencode", model=model)
    if not stdout:
        return LLMResult(ok=False, output="", error=stderr or "OpenCode returned empty response", exit_code=1, provider="opencode", model=model)
    return LLMResult(ok=True, output=stdout, error=stderr, exit_code=0, provider="opencode", model=model)


def _list_opencode_models() -> dict:
    cmd = [settings.opencode_bin, "models"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    except FileNotFoundError:
        return {"ok": False, "provider": "opencode", "models": [], "error": f"OpenCode binary not found: {settings.opencode_bin}"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "provider": "opencode", "models": [], "error": "OpenCode models timeout"}
    if proc.returncode != 0:
        return {"ok": False, "provider": "opencode", "models": [], "error": (proc.stderr or proc.stdout or "opencode models failed").strip()[:500]}
    models = []
    for line in (proc.stdout or "").splitlines():
        name = line.strip()
        if not name or name.startswith("\x1b") or " " in name and not "/" in name:
            # skip ANSI/noise; model ids are like provider/model
            cleaned = "".join(ch for ch in name if ch.isprintable()).strip()
            if cleaned and "/" in cleaned:
                models.append(cleaned)
            continue
        models.append(name)
    # de-dup preserve order
    seen = set()
    out = []
    for m in models:
        if m not in seen:
            seen.add(m)
            out.append(m)
    return {"ok": True, "provider": "opencode", "models": out, "error": ""}


def _run_ollama(prompt: str, model: str, timeout: int | None = None) -> LLMResult:
    # Backward-compatible alias; CLI is the default mode.
    if (settings.ollama_mode or "cli").strip().lower() == "http":
        return _run_ollama_http(prompt, model=model, timeout=timeout)
    return _run_ollama_cli(prompt, model=model, timeout=timeout)


def _run_ollama_cli(prompt: str, model: str, timeout: int | None = None) -> LLMResult:
    cmd = [settings.ollama_bin, "run", model or settings.ollama_model, prompt]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout or settings.ollama_timeout_seconds,
            check=False,
        )
    except FileNotFoundError:
        return LLMResult(ok=False, output="", error=f"Ollama binary not found: {settings.ollama_bin}", exit_code=127, provider="ollama", model=model)
    except subprocess.TimeoutExpired:
        return LLMResult(ok=False, output="", error=f"Ollama timeout after {timeout or settings.ollama_timeout_seconds}s", exit_code=124, provider="ollama", model=model)

    stdout = (proc.stdout or "").strip()
    stderr = (proc.stderr or "").strip()
    if proc.returncode != 0:
        return LLMResult(ok=False, output=stdout, error=stderr or f"Ollama exited with code {proc.returncode}", exit_code=proc.returncode, provider="ollama", model=model)
    if not stdout:
        return LLMResult(ok=False, output="", error=stderr or "Ollama returned empty response", exit_code=1, provider="ollama", model=model)
    return LLMResult(ok=True, output=stdout, error=stderr, exit_code=0, provider="ollama", model=model)


def _run_ollama_http(prompt: str, model: str, timeout: int | None = None) -> LLMResult:
    base = settings.ollama_base_url.rstrip("/")
    payload = {"model": model or settings.ollama_model, "prompt": prompt, "stream": False}
    try:
        with httpx.Client(timeout=timeout or settings.ollama_timeout_seconds) as client:
            resp = client.post(f"{base}/api/generate", json=payload)
    except httpx.TimeoutException:
        return LLMResult(ok=False, output="", error=f"Ollama timeout after {timeout or settings.ollama_timeout_seconds}s", exit_code=124, provider="ollama", model=payload["model"])
    except httpx.HTTPError as exc:
        return LLMResult(ok=False, output="", error=f"Ollama connection error: {exc}", exit_code=1, provider="ollama", model=payload["model"])

    if resp.status_code >= 400:
        detail = resp.text[:500]
        return LLMResult(ok=False, output="", error=f"Ollama HTTP {resp.status_code}: {detail}", exit_code=resp.status_code, provider="ollama", model=payload["model"])
    try:
        data = resp.json()
    except ValueError:
        return LLMResult(ok=False, output="", error="Ollama returned invalid JSON", exit_code=1, provider="ollama", model=payload["model"])
    text = (data.get("response") or "").strip()
    if not text:
        return LLMResult(ok=False, output="", error=data.get("error") or "Ollama returned empty response", exit_code=1, provider="ollama", model=payload["model"])
    return LLMResult(ok=True, output=text, error="", exit_code=0, provider="ollama", model=payload["model"])


def _list_ollama_models() -> dict:
    if (settings.ollama_mode or "cli").strip().lower() == "http":
        return _list_ollama_models_http()
    return _list_ollama_models_cli()


def _list_ollama_models_cli() -> dict:
    cmd = [settings.ollama_bin, "list"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    except FileNotFoundError:
        return {"ok": False, "provider": "ollama", "models": [], "error": f"Ollama binary not found: {settings.ollama_bin}"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "provider": "ollama", "models": [], "error": "Ollama models timeout"}
    if proc.returncode != 0:
        return {"ok": False, "provider": "ollama", "models": [], "error": (proc.stderr or proc.stdout or "ollama list failed").strip()[:500]}
    models = []
    for i, line in enumerate((proc.stdout or "").splitlines()):
        raw = line.strip()
        if not raw:
            continue
        # skip header like: NAME ID SIZE MODIFIED
        if i == 0 and raw.lower().startswith("name"):
            continue
        name = raw.split()[0].strip()
        if name and name.lower() != "name":
            models.append(name)
    # de-dup preserve order
    seen=set(); out=[]
    for m in models:
        if m not in seen:
            seen.add(m); out.append(m)
    return {"ok": True, "provider": "ollama", "models": out, "error": ""}


def _list_ollama_models_http() -> dict:
    base = settings.ollama_base_url.rstrip("/")
    try:
        with httpx.Client(timeout=15) as client:
            resp = client.get(f"{base}/api/tags")
    except httpx.TimeoutException:
        return {"ok": False, "provider": "ollama", "models": [], "error": "Ollama timeout"}
    except httpx.HTTPError as exc:
        return {"ok": False, "provider": "ollama", "models": [], "error": f"Ollama connection error: {exc}"}
    if resp.status_code >= 400:
        return {"ok": False, "provider": "ollama", "models": [], "error": f"Ollama HTTP {resp.status_code}: {resp.text[:300]}"}
    try:
        data = resp.json()
    except ValueError:
        return {"ok": False, "provider": "ollama", "models": [], "error": "Ollama returned invalid JSON"}
    models = []
    for item in data.get("models") or []:
        name = (item or {}).get("name") or (item or {}).get("model")
        if name:
            models.append(str(name))
    return {"ok": True, "provider": "ollama", "models": models, "error": ""}
