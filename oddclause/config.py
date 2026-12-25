"""Settings, read once from the environment."""

import os
from dataclasses import dataclass, field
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
    # Kept out of repr, so a traceback or a log line that shows the settings never shows a password.
    db: str = field(default=os.environ.get("ODDCLAUSE_DB", "postgresql://localhost/oddclause"), repr=False)
    secret: str = field(default=os.environ.get("ODDCLAUSE_SECRET", "dev-only"), repr=False)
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
    # Reading one uploaded file happens in a child process with these limits.
    parse_seconds: int = _int("ODDCLAUSE_PARSE_SECONDS", 600)
    parse_memory_mb: int = _int("ODDCLAUSE_PARSE_MEMORY_MB", 1200)
    max_chars: int = _int("ODDCLAUSE_MAX_CHARS", 1_500_000)
    # What one visitor and the whole site may use in a day. Tokens are the real cost; the counts keep it
    # easy to understand.
    visitor_questions: int = _int("ODDCLAUSE_VISITOR_QUESTIONS", 12)
    site_questions: int = _int("ODDCLAUSE_SITE_QUESTIONS", 80)
    visitor_analyses: int = _int("ODDCLAUSE_VISITOR_ANALYSES", 4)
    site_analyses: int = _int("ODDCLAUSE_SITE_ANALYSES", 25)
    # Sets compared at the same time. Later ones wait in line, in the order their files arrived.
    analyses_at_once: int = _int("ODDCLAUSE_ANALYSES_AT_ONCE", 2)
    visitor_tokens: int = _int("ODDCLAUSE_VISITOR_TOKENS", 120_000)
    site_tokens: int = _int("ODDCLAUSE_SITE_TOKENS", 900_000)
    visitor_uploads: int = _int("ODDCLAUSE_VISITOR_UPLOADS", 24)
    visitor_sets: int = _int("ODDCLAUSE_VISITOR_SETS", 40)          # new sets and copies of samples
    site_sets: int = _int("ODDCLAUSE_SITE_SETS", 1500)
    visitor_ocr: int = _int("ODDCLAUSE_VISITOR_OCR", 60)            # drawn boxes read from a picture
    site_ocr: int = _int("ODDCLAUSE_SITE_OCR", 1000)
    site_uploads: int = _int("ODDCLAUSE_SITE_UPLOADS", 150)


settings = Settings()
