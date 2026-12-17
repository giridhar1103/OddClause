"""Settings, read once from the environment."""

import os
from dataclasses import dataclass
from pathlib import Path


def _load_env_file() -> None:
    path = os.environ.get("ODDCLAUSE_ENV_FILE")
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
    db: str = os.environ.get("ODDCLAUSE_DB", "postgresql://localhost/oddclause")
    secret: str = os.environ.get("ODDCLAUSE_SECRET", "dev-only")
    data: Path = Path(os.environ.get("ODDCLAUSE_DATA", "data"))
    providers: str = os.environ.get("ODDCLAUSE_PROVIDERS", "providers.json")
    phoenix: str = os.environ.get("ODDCLAUSE_PHOENIX", "")
    base_path: str = os.environ.get("ODDCLAUSE_BASE_PATH", "").rstrip("/")
    public_url: str = os.environ.get("ODDCLAUSE_PUBLIC_URL", "http://127.0.0.1:8060").rstrip("/")
    threads: int = _int("ODDCLAUSE_THREADS", 2)
    max_upload_mb: int = _int("ODDCLAUSE_MAX_UPLOAD_MB", 10)
    max_pages: int = _int("ODDCLAUSE_MAX_PAGES", 80)
    max_ocr_pages: int = _int("ODDCLAUSE_MAX_OCR_PAGES", 25)
    max_documents: int = _int("ODDCLAUSE_MAX_DOCUMENTS", 12)
    retention_hours: int = _int("ODDCLAUSE_RETENTION_HOURS", 24)
    # What one visitor and the whole site may use in a day. Tokens are the real cost; the counts keep it
    # easy to understand.
    visitor_questions: int = _int("ODDCLAUSE_VISITOR_QUESTIONS", 12)
    site_questions: int = _int("ODDCLAUSE_SITE_QUESTIONS", 80)
    visitor_analyses: int = _int("ODDCLAUSE_VISITOR_ANALYSES", 4)
    site_analyses: int = _int("ODDCLAUSE_SITE_ANALYSES", 25)
    visitor_tokens: int = _int("ODDCLAUSE_VISITOR_TOKENS", 120_000)
    site_tokens: int = _int("ODDCLAUSE_SITE_TOKENS", 900_000)
    visitor_uploads: int = _int("ODDCLAUSE_VISITOR_UPLOADS", 24)
    site_uploads: int = _int("ODDCLAUSE_SITE_UPLOADS", 150)


settings = Settings()
