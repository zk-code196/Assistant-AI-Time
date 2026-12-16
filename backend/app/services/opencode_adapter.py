"""Backward-compatible wrapper. Prefer services.llm_adapter."""
from dataclasses import dataclass

from app.services.llm_adapter import LLMResult, run_prompt as _run_prompt


@dataclass
class OpenCodeResult:
    ok: bool
    output: str
    error: str = ""
    exit_code: int = 0


def run_prompt(prompt: str, model: str | None = None, timeout: int | None = None) -> OpenCodeResult:
    r: LLMResult = _run_prompt(prompt, model=model, timeout=timeout, provider="opencode")
    return OpenCodeResult(ok=r.ok, output=r.output, error=r.error, exit_code=r.exit_code)
