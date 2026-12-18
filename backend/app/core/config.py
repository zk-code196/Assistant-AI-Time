from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Assistant AI Time"
    app_env: str = "dev"
    secret_key: str = "change-me-secret-key"
    master_key: str = "change-me"
    base_url: str = "http://localhost:8080"
    tz: str = "Europe/Warsaw"

    database_url: str = "postgresql+psycopg://assistant:assistant@localhost:5432/assistant"

    access_token_expire_minutes: int = 60
    session_cookie_name: str = "assistant_session"

    # Dev only: return the verification code in the API response (never enable on a shared host).
    auth_dev_show_codes: bool = False

    # LLM provider: "opencode" (CLI) or "ollama" (CLI by default). User can override per account.
    llm_provider: str = "opencode"
    llm_model: str = ""  # empty = use provider default (opencode_model / ollama_model)

    opencode_bin: str = "opencode"
    opencode_model: str = "opencode/big-pickle"
    opencode_agent: str = "plan"
    opencode_timeout_seconds: int = 120

    # Ollama: CLI mode is default ("ollama run/list"). HTTP API mode is kept as fallback.
    ollama_mode: str = "cli"  # cli | http
    ollama_bin: str = "ollama"
    ollama_base_url: str = "http://host.containers.internal:11434"
    ollama_model: str = "qwen3.8:latest"
    ollama_timeout_seconds: int = 120

    worker_poll_seconds: int = 5
    max_parallel_tasks_per_user: int = 2
    task_result_max_bytes: int = 10240

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True

    # Signal notifications (signal-cli on the host, linked per user via QR).
    signal_cli_bin: str = "signal-cli"
    signal_config_root: str = ""  # e.g. /signal-profiles; per-user dir = <root>/<user_id>
    signal_timeout_seconds: int = 60

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
