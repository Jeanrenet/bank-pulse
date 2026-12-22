"""Application configuration loaded from environment variables / .env file."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_env_file() -> str:
    """Locate .env in the current directory or the project root."""
    candidates = [
        Path.cwd() / ".env",
        Path(__file__).resolve().parents[2] / ".env",
        Path(__file__).resolve().parents[1] / ".env",
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return ".env"


class Settings(BaseSettings):
    enable_banking_app_id: str = ""
    private_key_path: str = "./private.pem"
    redirect_url: str = "https://localhost:8000/callback"
    database_url: str = "sqlite:///./finances.db"
    frontend_url: str = "http://localhost:5173"
    sync_schedule_hours: str = "08:00,20:00"
    timezone: str = "Europe/Paris"
    enable_banking_api_base: str = "https://api.enablebanking.com"
    auto_connect_banks: str = ""
    woob_data_dir: str = "./.woob_data"
    woob_encryption_key: str = ""

    model_config = SettingsConfigDict(
        env_file=_find_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def resolved_private_key_path(self) -> Path:
        """Resolve private key path relative to CWD or project root."""
        p = Path(self.private_key_path)
        if p.is_absolute() or p.exists():
            return p
        root_candidate = Path(__file__).resolve().parents[2] / self.private_key_path
        if root_candidate.exists():
            return root_candidate
        return p

    def parsed_sync_hours(self) -> list[tuple[int, int]]:
        """Parse up to 2 daily sync times (HH:MM) to respect DSP2 rate limits."""
        slots: list[tuple[int, int]] = []
        for raw in self.sync_schedule_hours.split(","):
            part = raw.strip()
            if not part or ":" not in part:
                continue
            try:
                h_str, m_str = part.split(":", 1)
                hour, minute = int(h_str), int(m_str)
                if 0 <= hour <= 23 and 0 <= minute <= 59:
                    slots.append((hour, minute))
            except ValueError:
                continue
        # Strictly enforce max 2 scheduled runs per day for DSP2 compliance
        return slots[:2]

    def parsed_auto_connect_banks(self) -> list[tuple[str, str]]:
        """Parse AUTO_CONNECT_BANKS into [(aspsp_name, country_code), ...]."""
        banks: list[tuple[str, str]] = []
        for raw in self.auto_connect_banks.split(","):
            entry = raw.strip()
            if not entry:
                continue
            if ":" in entry:
                name_part, country_part = entry.rsplit(":", 1)
                name = name_part.strip()
                country = country_part.strip().upper() or "FR"
            else:
                name = entry
                country = "FR"
            if name:
                banks.append((name, country))
        return banks


settings = Settings()
