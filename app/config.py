"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    app_name: str
    environment: str
    port: int
    auth_secret: str
    session_ttl_seconds: int
    cookie_secure: bool
    database_url: str
    sqlite_path: str
    auth_mode: str  # "auto" | "local" | "supabase"
    supabase_url: str
    supabase_anon_key: str
    supabase_storage_bucket: str
    gemini_api_key: str
    gemini_model: str
    upload_dir: str

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith(("postgres://", "postgresql://"))

    @property
    def use_supabase_auth(self) -> bool:
        if self.auth_mode == "supabase":
            return bool(self.supabase_url and self.supabase_anon_key)
        if self.auth_mode == "local":
            return False
        # "auto": enable Supabase Auth when both URL and Anon Key are configured
        return bool(self.supabase_url and self.supabase_anon_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    env = os.getenv("ENVIRONMENT", "development").lower()
    auth_secret = os.getenv("AUTH_SECRET", "dev-only-change-me-in-cloud-run-secret-manager")
    return Settings(
        app_name=os.getenv("APP_NAME", "FashionPilot AI"),
        environment=env,
        port=int(os.getenv("PORT", "8080")),
        auth_secret=auth_secret,
        session_ttl_seconds=int(os.getenv("SESSION_TTL_SECONDS", str(7 * 24 * 3600))),
        cookie_secure=os.getenv("COOKIE_SECURE", "true" if env == "production" else "false").lower() == "true",
        database_url=os.getenv("DATABASE_URL", "").strip(),
        sqlite_path=os.getenv("SQLITE_PATH", "/tmp/fashionpilot.db"),
        auth_mode=os.getenv("AUTH_MODE", "auto").lower(),
        supabase_url=os.getenv("SUPABASE_URL", "").rstrip("/"),
        supabase_anon_key=os.getenv("SUPABASE_ANON_KEY", "").strip(),
        supabase_storage_bucket=os.getenv("SUPABASE_STORAGE_BUCKET", "product-assets").strip(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        upload_dir=os.getenv("UPLOAD_DIR", "/tmp/fashionpilot_uploads"),
    )
