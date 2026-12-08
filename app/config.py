"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import quote, quote_plus


_DB_URL_ENV_CANDIDATES = (
    "DATABASE_URL",
    "POSTGRES_URL",
    "POSTGRESQL_URL",
    "SUPABASE_DB_URL",
    "SQLALCHEMY_DATABASE_URI",
    "DB_URL",
)


def _normalize_postgres_url(raw: str) -> str:
    val = raw.strip().strip('"').strip("'").strip()
    for prefix in (
        "postgresql+psycopg://",
        "postgres+psycopg://",
        "postgresql+psycopg2://",
        "postgres+psycopg2://",
    ):
        if val.startswith(prefix):
            return "postgresql://" + val[len(prefix) :]
    return val


def _detect_cloudsql_sockets(base_dir: str = "/cloudsql") -> tuple[str, ...]:
    if not os.path.isdir(base_dir):
        return ()
    try:
        entries = [
            name
            for name in sorted(os.listdir(base_dir))
            if not name.startswith(".") and ":" in name
        ]
        return tuple(entries)
    except OSError:
        return ()


def resolve_database_config(cloudsql_dir: str = "/cloudsql") -> tuple[str, str, tuple[str, ...]]:
    """Resolve PostgreSQL connection URL from standard env vars or Cloud SQL / PG* vars."""
    sockets = _detect_cloudsql_sockets(cloudsql_dir)

    for env_name in _DB_URL_ENV_CANDIDATES:
        raw = os.getenv(env_name, "")
        if not raw.strip():
            continue
        normalized = _normalize_postgres_url(raw)
        if normalized.startswith(("postgres://", "postgresql://")):
            return normalized, env_name, sockets

    db_user = (os.getenv("DB_USER") or os.getenv("POSTGRES_USER") or os.getenv("PGUSER") or "").strip()
    db_pass = (
        os.getenv("DB_PASSWORD")
        or os.getenv("DB_PASS")
        or os.getenv("POSTGRES_PASSWORD")
        or os.getenv("PGPASSWORD")
        or ""
    ).strip()
    db_name = (os.getenv("DB_NAME") or os.getenv("POSTGRES_DB") or os.getenv("PGDATABASE") or "postgres").strip()

    conn_name = (
        os.getenv("CLOUD_SQL_CONNECTION_NAME")
        or os.getenv("INSTANCE_CONNECTION_NAME")
        or (sockets[0] if len(sockets) == 1 else "")
    ).strip()

    if conn_name and db_user:
        auth = f"{quote_plus(db_user)}:{quote_plus(db_pass)}" if db_pass else quote_plus(db_user)
        url = f"postgresql://{auth}@/{quote_plus(db_name)}?host=/cloudsql/{quote(conn_name, safe=':')}"
        return url, "CLOUD_SQL_VARS", sockets

    db_host = (os.getenv("DB_HOST") or os.getenv("PGHOST") or "").strip()
    if db_host and db_user:
        auth = f"{quote_plus(db_user)}:{quote_plus(db_pass)}" if db_pass else quote_plus(db_user)
        if db_host.startswith("/"):
            url = f"postgresql://{auth}@/{quote_plus(db_name)}?host={quote(db_host, safe='/:')}"
        else:
            db_port = (os.getenv("DB_PORT") or os.getenv("PGPORT") or "5432").strip()
            url = f"postgresql://{auth}@{db_host}:{db_port}/{quote_plus(db_name)}"
        return url, "PG_HOST_VARS", sockets

    return "", "sqlite_local", sockets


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
    database_source: str = "sqlite_local"
    cloudsql_sockets: tuple[str, ...] = ()

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith(("postgres://", "postgresql://"))

    @property
    def database_hint(self) -> str:
        if self.is_postgres:
            return f"PostgreSQL 已连接 (来源: {self.database_source})"
        if self.cloudsql_sockets:
            return (
                f"检测到容器已挂载 Cloud SQL 实例 ({', '.join(self.cloudsql_sockets)})，"
                "但未配置 DATABASE_URL（或 DB_USER/DB_PASSWORD/DB_NAME），当前回退为临时 SQLite"
            )
        if self.supabase_url and self.supabase_anon_key:
            return "已配置 SUPABASE_URL，但未配置 PostgreSQL DATABASE_URL，当前业务数据使用临时 SQLite"
        return "未配置 DATABASE_URL，当前使用容器本地临时 SQLite"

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
    database_url, database_source, cloudsql_sockets = resolve_database_config()
    return Settings(
        app_name=os.getenv("APP_NAME", "FashionPilot AI"),
        environment=env,
        port=int(os.getenv("PORT", "8080")),
        auth_secret=auth_secret,
        session_ttl_seconds=int(os.getenv("SESSION_TTL_SECONDS", str(7 * 24 * 3600))),
        cookie_secure=os.getenv("COOKIE_SECURE", "true" if env == "production" else "false").lower() == "true",
        database_url=database_url,
        sqlite_path=os.getenv("SQLITE_PATH", "/tmp/fashionpilot.db"),
        auth_mode=os.getenv("AUTH_MODE", "auto").lower(),
        supabase_url=os.getenv("SUPABASE_URL", "").rstrip("/"),
        supabase_anon_key=os.getenv("SUPABASE_ANON_KEY", "").strip(),
        supabase_storage_bucket=os.getenv("SUPABASE_STORAGE_BUCKET", "product-assets").strip(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        upload_dir=os.getenv("UPLOAD_DIR", "/tmp/fashionpilot_uploads"),
        database_source=database_source,
        cloudsql_sockets=cloudsql_sockets,
    )
