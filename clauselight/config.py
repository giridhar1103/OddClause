"""Settings, read once from the environment."""

import os
from dataclasses import dataclass
from pathlib import Path


def _load_env_file() -> None:
    path = os.environ.get("CLAUSELIGHT_ENV_FILE")
    if not path or not os.path.isfile(path):
        return
    for line in Path(path).read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


_load_env_file()


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


@dataclass(frozen=True)
class Settings:
    db: str = os.environ.get("CLAUSELIGHT_DB", "postgresql://localhost/clauselight")
    secret: str = os.environ.get("CLAUSELIGHT_SECRET", "dev-only")
    data: Path = Path(os.environ.get("CLAUSELIGHT_DATA", "data"))
    providers: str = os.environ.get("CLAUSELIGHT_PROVIDERS", "providers.json")
    phoenix: str = os.environ.get("CLAUSELIGHT_PHOENIX", "")
    base_path: str = os.environ.get("CLAUSELIGHT_BASE_PATH", "").rstrip("/")
    public_url: str = os.environ.get("CLAUSELIGHT_PUBLIC_URL", "http://127.0.0.1:8060").rstrip("/")
    threads: int = _int("CLAUSELIGHT_THREADS", 2)
    max_upload_mb: int = _int("CLAUSELIGHT_MAX_UPLOAD_MB", 10)
    max_pages: int = _int("CLAUSELIGHT_MAX_PAGES", 80)
    max_ocr_pages: int = _int("CLAUSELIGHT_MAX_OCR_PAGES", 25)
    max_documents: int = _int("CLAUSELIGHT_MAX_DOCUMENTS", 12)
    retention_hours: int = _int("CLAUSELIGHT_RETENTION_HOURS", 24)
    visitor_questions: int = _int("CLAUSELIGHT_VISITOR_QUESTIONS", 15)
    site_questions: int = _int("CLAUSELIGHT_SITE_QUESTIONS", 100)
    visitor_uploads: int = _int("CLAUSELIGHT_VISITOR_UPLOADS", 5)
    site_uploads: int = _int("CLAUSELIGHT_SITE_UPLOADS", 50)


settings = Settings()
