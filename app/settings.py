from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppSettings:
    data_dir: Path
    db_path: Path
    profiles_dir: Path
    profile_path: Path
    downloads_dir: Path
    default_call_year: str
    default_status: str
    page_size: int
    rate_limit_seconds: float
    salto_page_size: int
    salto_daily_times: list[str]
    salto_scheduler_enabled: bool
    salto_default_max_pages: int
    ai_provider: str
    openai_api_key: str
    openai_model: str
    anthropic_api_key: str
    anthropic_model: str
    ollama_base_url: str
    ollama_model: str

    def ai_settings(self) -> dict[str, str]:
        return {
            "AI_PROVIDER": self.ai_provider,
            "OPENAI_API_KEY": self.openai_api_key,
            "OPENAI_MODEL": self.openai_model,
            "ANTHROPIC_API_KEY": self.anthropic_api_key,
            "ANTHROPIC_MODEL": self.anthropic_model,
            "OLLAMA_BASE_URL": self.ollama_base_url,
            "OLLAMA_MODEL": self.ollama_model,
        }


def get_settings() -> AppSettings:
    data_dir = Path(os.getenv("DATA_DIR", "data"))
    profiles_dir = Path(os.getenv("PROFILES_DIR", "profiles"))
    downloads_dir = Path(os.getenv("DOWNLOADS_DIR", "downloads"))
    profile_path = Path(os.getenv("PROFILE_PATH", str(profiles_dir / "default.yaml")))
    return AppSettings(
        data_dir=data_dir,
        db_path=Path(os.getenv("DB_PATH", str(data_dir / "radar.sqlite3"))),
        profiles_dir=profiles_dir,
        profile_path=profile_path,
        downloads_dir=downloads_dir,
        default_call_year=os.getenv("DEFAULT_CALL_YEAR", "2024"),
        default_status=os.getenv("DEFAULT_PROJECT_STATUS", "ongoing"),
        page_size=int(os.getenv("PAGE_SIZE", "100")),
        rate_limit_seconds=float(os.getenv("RATE_LIMIT_SECONDS", "0.25")),
        salto_page_size=int(os.getenv("SALTO_PAGE_SIZE", "10")),
        salto_daily_times=_list(os.getenv("SALTO_DAILY_TIMES", "09:00,18:00")),
        salto_scheduler_enabled=_bool(os.getenv("SALTO_SCHEDULER_ENABLED", "1")),
        salto_default_max_pages=int(os.getenv("SALTO_DEFAULT_MAX_PAGES", "2")),
        ai_provider=os.getenv("AI_PROVIDER", "ollama"),
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
        anthropic_model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5-20250929"),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434"),
        ollama_model=os.getenv("OLLAMA_MODEL", "gemma4:31b"),
    )


def _list(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def _bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}
