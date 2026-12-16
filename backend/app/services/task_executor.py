from dataclasses import dataclass

from app.core.config import settings
from app.services.llm_adapter import run_prompt


FRIENDLY_ERROR = "W czasie wykonywanie zadania nastąpiły nieprzewidziane przeszkody zadanie będzie powtórzone w niedługim czasie"


@dataclass
class ExecutionResult:
    ok: bool
    summary: str
    full_text: str
    error_text: str = ""


def build_summary(text: str, max_words: int = 100) -> str:
    words = (text or "").strip().split()
    if not words:
        return ""
    summary = " ".join(words[:max_words]).strip()
    # cut to last full sentence if possible
    for sep in [". ", "! ", "? ", ".\n", "!\n", "?\n"]:
        idx = summary.rfind(sep)
        if idx > 40:
            summary = summary[: idx + 1].strip()
            break
    # if we cut mid-text and no sentence boundary, trim to last sentence-ending punctuation
    if len(words) > max_words:
        last_punct = max(summary.rfind('.'), summary.rfind('!'), summary.rfind('?'))
        if last_punct > 40:
            summary = summary[: last_punct + 1].strip()
        elif summary and summary[-1] not in ".!?":
            summary = summary.rstrip(",:; ") + "."
    elif summary and summary[-1] not in ".!?":
        summary = summary + "."
    return summary


def _trim_full(text: str) -> str:
    raw = (text or "").strip().encode("utf-8")[: settings.task_result_max_bytes]
    return raw.decode("utf-8", errors="ignore").strip()


def redact_secrets(text: str, secrets: dict | None) -> str:
    """Mask any stored secret value that appears in generated output."""
    if not text or not secrets:
        return text or ""
    values = sorted({str(v) for v in secrets.values() if v and len(str(v)) >= 3}, key=len, reverse=True)
    for value in values:
        text = text.replace(value, "***")
    return text


def redact_structure(value, secrets: dict | None):
    """Recursively mask secret values in JSON-like structures (dicts/lists/strings)."""
    if isinstance(value, str):
        return redact_secrets(value, secrets)
    if isinstance(value, list):
        return [redact_structure(v, secrets) for v in value]
    if isinstance(value, dict):
        return {k: redact_structure(v, secrets) for k, v in value.items()}
    return value


def build_prompt(task_snapshot: dict) -> str:
    title = task_snapshot.get("title", "")
    description = task_snapshot.get("description", "")
    action_type = task_snapshot.get("action_type", "report")
    params = task_snapshot.get("action_params") or {}
    extra = params.get("prompt") or params.get("instruction") or ""
    return (
        "Jesteś asystentem wykonującym zadanie użytkownika. "
        "Odpowiedz po polsku, konkretnie i krótko. "
        "Najpierw podaj krótką odpowiedź/wynik, potem ewentualne punkty lub linki.\n\n"
        f"Tytuł zadania: {title}\n"
        f"Typ akcji: {action_type}\n"
        f"Opis zadania: {description}\n"
        f"Dodatkowe instrukcje: {extra}\n"
    )


def execute_task_snapshot(task_snapshot: dict, provider: str | None = None, model: str | None = None) -> ExecutionResult:
    prompt = build_prompt(task_snapshot)
    result = run_prompt(prompt, provider=provider, model=model)
    if not result.ok:
        err = (result.error or "Unknown LLM error").strip()
        full = _trim_full(f"Błąd wykonania zadania.\n\nSzczegóły techniczne (dla portalu):\n{err}")
        return ExecutionResult(ok=False, summary=FRIENDLY_ERROR, full_text=full, error_text=err[:2000])

    full = _trim_full(result.output)
    summary = build_summary(full, max_words=100)
    return ExecutionResult(ok=True, summary=summary, full_text=full, error_text="")
