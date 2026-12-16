import json
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.models.user import User
from app.services.llm_adapter import run_prompt

router = APIRouter(prefix="/ai", tags=["ai"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    task_id: str | None = None
    mode: str = "chat"  # chat | task_draft


class ChatResponse(BaseModel):
    ok: bool
    reply: str
    error: str = ""


class AssessRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=8000)
    action_type: str = Field(default="report", max_length=50)
    action_params: dict[str, Any] = Field(default_factory=dict)
    schedule: dict[str, Any] | None = None


class AssessResponse(BaseModel):
    ok: bool
    feasible: bool | None = None
    risk: str = "unknown"  # low | medium | high | unknown
    notes: list[str] = Field(default_factory=list)
    summary: str = ""
    error: str = ""


def _extract_json(text: str) -> dict[str, Any] | None:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:]
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        value = json.loads(raw[start : end + 1])
    except (ValueError, TypeError):
        return None
    return value if isinstance(value, dict) else None


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, current_user: User = Depends(get_current_user)):
    message = (payload.message or "").strip()
    if not message:
        return ChatResponse(ok=False, reply="", error="Pusta wiadomość.")

    if payload.mode == "task_draft":
        prompt = (
            "Jesteś asystentem w portalu zadań Asystent. Pomóż użytkownikowi przygotować zadanie do zaplanowania. "
            "Dopytuj tylko o brakujące informacje. Gdy masz dość danych, zaproponuj konkretny draft: "
            "tytuł, opis, typ akcji (report/reminder/check), harmonogram (jednorazowo/cyklicznie), "
            "kanały powiadomień (email/signal) i ewentualne parametry. "
            "Nie wykonuj zadania i nie proś o hasła ani sekrety. Odpowiadaj po polsku, zwięźle.\n\n"
            f"Wiadomość użytkownika:\n{message}\n"
        )
    else:
        prompt = (
            "Jesteś pomocnym asystentem w portalu zadań Asystent. Odpowiadaj po polsku, zwięźle i praktycznie. "
            "Nie wykonuj zadań systemowych i nie proś o hasła ani sekrety.\n\n"
            f"Wiadomość użytkownika:\n{message}\n"
        )

    result = run_prompt(prompt, provider=current_user.llm_provider, model=current_user.llm_model)
    if not result.ok:
        return ChatResponse(ok=False, reply="", error=(result.error or "LLM error")[:500])
    return ChatResponse(ok=True, reply=(result.output or "").strip()[:12000])


@router.post("/assess-task", response_model=AssessResponse)
def assess_task(payload: AssessRequest, current_user: User = Depends(get_current_user)):
    """Advisory feasibility check. Never blocks saving the task."""
    params = payload.action_params or {}
    extra = params.get("prompt") or params.get("instruction") or ""
    schedule = payload.schedule or {}
    prompt = (
        "Jesteś doradcą w portalu zadań Asystent. Oceń WYŁĄCZNIE wykonalność i bezpieczeństwo "
        "proponowanego zadania. Nie wykonuj zadania, nie twórz treści merytorycznej, nie proś o sekrety. "
        "Weź pod uwagę: dostępność danych, realność terminu/harmonogramu, ryzyko spamu lub kontaktu "
        "z osobami trzecimi (niedozwolone), niejasności w opisie.\n\n"
        "Zwróć WYŁĄCZNIE poprawny JSON (bez markdown) w formacie:\n"
        '{"feasible": true, "risk": "low|medium|high", "notes": ["krótka uwaga", "..."], '
        '"summary": "1-2 zdania podsumowania"}\n\n'
        f"Tytuł: {payload.title}\n"
        f"Typ akcji: {payload.action_type}\n"
        f"Opis: {payload.description}\n"
        f"Dodatkowe instrukcje: {extra}\n"
        f"Harmonogram: {json.dumps(schedule, ensure_ascii=False) if schedule else 'brak'}\n"
    )

    result = run_prompt(prompt, provider=current_user.llm_provider, model=current_user.llm_model)
    if not result.ok:
        return AssessResponse(ok=False, error=(result.error or "LLM error")[:500])

    parsed = _extract_json(result.output)
    if not parsed:
        return AssessResponse(
            ok=True,
            feasible=None,
            risk="unknown",
            notes=["AI nie zwróciło poprawnego JSON — poniżej surowa odpowiedź."],
            summary=(result.output or "").strip()[:4000],
        )

    feasible = parsed.get("feasible")
    if not isinstance(feasible, bool):
        feasible = None
    risk = str(parsed.get("risk") or "unknown").lower()
    if risk not in {"low", "medium", "high"}:
        risk = "unknown"
    notes_value = parsed.get("notes") or []
    if isinstance(notes_value, str):
        notes_value = [notes_value]
    notes = [str(n).strip()[:500] for n in notes_value if str(n).strip()][:10]
    summary = str(parsed.get("summary") or "").strip()[:2000]
    return AssessResponse(ok=True, feasible=feasible, risk=risk, notes=notes, summary=summary)
