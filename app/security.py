"""Authentication, password hashing, HMAC session tokens, and optional Supabase Auth."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from typing import Any


SESSION_COOKIE_NAME = "fp_session"
_PBKDF2_ITERATIONS = 200_000


def hash_password(password: str, salt: bytes | None = None) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256."""
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")
    raw_salt = salt if salt is not None else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), raw_salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${raw_salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded_hash: str) -> bool:
    """Verify a password against a PBKDF2-HMAC-SHA256 hash in constant time."""
    if not password or not encoded_hash:
        return False
    try:
        algorithm, iter_str, salt_hex, digest_hex = encoded_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        raw_salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return False

    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), raw_salt, iterations)
    return hmac.compare_digest(actual, expected)


@dataclass(frozen=True)
class SessionPayload:
    user_id: str
    tenant_id: str
    email: str
    role: str
    exp: int


def create_session_token(
    *,
    user_id: str,
    tenant_id: str,
    email: str,
    role: str,
    secret: str,
    ttl_seconds: int = 7 * 24 * 3600,
) -> str:
    """Create a URL-safe HMAC-SHA256 signed session token."""
    payload = {
        "uid": str(user_id),
        "tid": str(tenant_id),
        "email": str(email),
        "role": str(role),
        "exp": int(time.time()) + ttl_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    body = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    sig = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=").decode("ascii")
    return f"{body}.{sig_b64}"


def verify_session_token(token: str, secret: str) -> SessionPayload | None:
    """Verify signature and expiration of a session token."""
    if not token or "." not in token:
        return None
    try:
        body, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).rstrip(b"=").decode("ascii")
        if not hmac.compare_digest(sig_b64, expected_b64):
            return None
        padded = body + "=" * (-len(body) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if int(data["exp"]) < int(time.time()):
            return None
        return SessionPayload(
            user_id=str(data["uid"]),
            tenant_id=str(data["tid"]),
            email=str(data["email"]),
            role=str(data.get("role", "owner")),
            exp=int(data["exp"]),
        )
    except Exception:
        return None


class SupabaseAuthClient:
    """Thin async client for Supabase GoTrue REST API (/auth/v1)."""

    def __init__(self, supabase_url: str, anon_key: str) -> None:
        self.base_url = supabase_url.rstrip("/")
        self.anon_key = anon_key

    def _headers(self, access_token: str | None = None) -> dict[str, str]:
        headers = {
            "apikey": self.anon_key,
            "Content-Type": "application/json",
        }
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        return headers

    async def sign_up(self, email: str, password: str, display_name: str) -> dict[str, Any]:
        import httpx

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/auth/v1/signup",
                headers=self._headers(),
                json={
                    "email": email,
                    "password": password,
                    "data": {"display_name": display_name},
                },
            )
            data = resp.json()
            if resp.status_code >= 400:
                msg = data.get("msg") or data.get("error_description") or data.get("message") or "Supabase signup failed"
                raise ValueError(msg)
            return data

    async def sign_in(self, email: str, password: str) -> dict[str, Any]:
        import httpx

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/auth/v1/token?grant_type=password",
                headers=self._headers(),
                json={"email": email, "password": password},
            )
            data = resp.json()
            if resp.status_code >= 400:
                msg = data.get("error_description") or data.get("msg") or "Invalid email or password"
                raise ValueError(msg)
            return data
