"""Konfigurasi aplikasi DEPAI AI (dibaca dari environment variable / file .env)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _load_dotenv() -> None:
    """Loader .env minimal tanpa dependency tambahan."""
    for candidate in (Path.cwd() / ".env", Path(__file__).resolve().parents[3] / ".env",
                      Path(__file__).resolve().parents[2] / ".env"):
        if candidate.is_file():
            for raw in candidate.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                value = value.strip().strip('"').strip("'")
                os.environ.setdefault(key.strip(), value)
            break


_load_dotenv()


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


BASE_DIR = Path(__file__).resolve().parents[2]          # backend/
ROOT_DIR = BASE_DIR.parent                              # depai-ai/


@dataclass
class Settings:
    app_name: str = "DEPAI AI"
    env: str = os.getenv("APP_ENV", "development")
    debug: bool = _bool("APP_DEBUG", False)
    public_url: str = os.getenv("PUBLIC_URL", "http://localhost:8000")
    cors_origins: list[str] = field(default_factory=lambda: [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()])

    database_url: str = os.getenv("DATABASE_URL", "")
    db_pool_min: int = _int("DB_POOL_MIN", 1)
    db_pool_max: int = _int("DB_POOL_MAX", 10)

    # Kunci master untuk enkripsi API key (AES-256-GCM). WAJIB diisi di production.
    master_key: str = os.getenv("DEPAI_MASTER_KEY", "")
    session_days: int = _int("SESSION_DAYS", 14)
    cookie_secure: bool = _bool("COOKIE_SECURE", False)

    storage_dir: Path = Path(os.getenv("STORAGE_DIR", str(ROOT_DIR / "storage")))
    frontend_dir: Path = Path(os.getenv("FRONTEND_DIR", str(ROOT_DIR / "frontend")))

    # Batas upload & ZIP
    max_upload_mb: int = _int("MAX_UPLOAD_MB", 50)
    zip_max_files: int = _int("ZIP_MAX_FILES", 5000)
    zip_max_uncompressed_mb: int = _int("ZIP_MAX_UNCOMPRESSED_MB", 300)
    zip_max_ratio: int = _int("ZIP_MAX_RATIO", 100)
    zip_max_depth: int = _int("ZIP_MAX_DEPTH", 25)

    # Rate limit & kuota default (bisa diubah admin dari dashboard)
    rate_limit_per_minute: int = _int("RATE_LIMIT_PER_MINUTE", 30)
    daily_message_limit: int = _int("DAILY_MESSAGE_LIMIT", 500)

    # Worker
    embedded_worker: bool = _bool("EMBEDDED_WORKER", True)
    worker_concurrency: int = _int("WORKER_CONCURRENCY", 2)

    # Provider override (opsional) — berguna untuk proxy / self-hosted gateway
    anthropic_base_url: str = os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
    anthropic_version: str = os.getenv("ANTHROPIC_VERSION", "2023-06-01")
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    deepseek_base_url: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    # OpenRouter: satu API key untuk ratusan model (Claude, ChatGPT, DeepSeek, Gemini, Grok, dll).
    # Dipakai DEPAI V2 / V2.0 agar model dasarnya bisa diganti bebas.
    openrouter_base_url: str = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    openrouter_catalog_ttl: int = _int("OPENROUTER_CATALOG_TTL", 3600)
    # API key level server (opsional, fallback bila user belum menyimpan key sendiri)
    server_anthropic_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    server_openai_key: str = os.getenv("OPENAI_API_KEY", "")
    server_deepseek_key: str = os.getenv("DEEPSEEK_API_KEY", "")
    server_openrouter_key: str = os.getenv("OPENROUTER_API_KEY", "")
    allow_server_keys: bool = _bool("ALLOW_SERVER_KEYS", False)

    # Email (lupa password). Jika SMTP kosong & APP_ENV=development, link reset ditampilkan di respons.
    smtp_host: str = os.getenv("SMTP_HOST", "")
    smtp_port: int = _int("SMTP_PORT", 587)
    smtp_user: str = os.getenv("SMTP_USER", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    smtp_from: str = os.getenv("SMTP_FROM", "DEPAI AI <no-reply@depai.local>")

    @property
    def is_dev(self) -> bool:
        return self.env.lower() in {"dev", "development", "local"}

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


settings = Settings()
settings.storage_dir.mkdir(parents=True, exist_ok=True)
