"""FashionPilot AI — FastAPI Backend & Multi-Tenant Merchant API."""

from __future__ import annotations

import json
import os
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .ai_provider import AIProvider, PROMPT_VERSION
from .analytics import build_analytics_report
from .config import Settings, get_settings
from .db import Database, decode_json_field, new_id, now_iso, slugify
from .security import (
    SESSION_COOKIE_NAME,
    SessionPayload,
    SupabaseAuthClient,
    create_session_token,
    hash_password,
    verify_password,
    verify_session_token,
)


class RegisterRequest(BaseModel):
    store_name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=6, max_length=128)
    display_name: str = Field(default="", max_length=120)
    location: str = Field(default="Singapore", max_length=120)
    industry: str = Field(default="fashion_retail", max_length=80)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=128)


class VariantInput(BaseModel):
    color: str = ""
    size: str = ""
    stock_quantity: int = 0
    sku: str | None = None


class ProductRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: str = "Women's Dress"
    price: float = 0.0
    currency: str = "SGD"
    material: str = ""
    description: str = ""
    product_features: list[str] = Field(default_factory=list)
    status: str = "new"
    image_url: str = ""
    variants: list[VariantInput] = Field(default_factory=list)


class GenerateContentRequest(BaseModel):
    product_id: str | None = None
    platform: str = "Instagram"
    language: str = "en"
    objective: str = "new_arrival"
    style: str = "自然优雅"
    extra_notes: str = ""


class SaveContentRequest(BaseModel):
    product_id: str | None = None
    title: str = ""
    theme: str = ""
    platform: str = "Instagram"
    language: str = "en"
    content_type: str = "post"
    objective: str = "new_arrival"
    style_label: str = ""
    status: str = "draft"
    scheduled_at: str | None = None
    headline: str = ""
    caption: str = ""
    hashtags: list[str] = Field(default_factory=list)
    call_to_action: str = ""
    script: dict[str, Any] = Field(default_factory=dict)


class UpdateContentRequest(BaseModel):
    title: str | None = None
    theme: str | None = None
    platform: str | None = None
    status: str | None = None
    scheduled_at: str | None = None
    headline: str | None = None
    caption: str | None = None
    hashtags: list[str] | None = None
    call_to_action: str | None = None
    script: dict[str, Any] | None = None


class BrandProfileRequest(BaseModel):
    brand_name: str = Field(min_length=1, max_length=120)
    location: str = "Singapore"
    description: str = ""
    target_audience: str = ""
    main_products: str = ""
    brand_tone: str = ""
    languages: list[str] = Field(default_factory=lambda: ["en", "zh-CN"])
    social_channels: dict[str, str] = Field(default_factory=dict)
    content_preferences: list[str] = Field(default_factory=list)
    hashtag_rules: list[str] = Field(default_factory=list)


class MetricCreateRequest(BaseModel):
    post_id: str
    recorded_at: str | None = None
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    inquiries: int = 0


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    settings = custom_settings or get_settings()
    db = Database(settings)
    ai = AIProvider(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        os.makedirs(settings.upload_dir, exist_ok=True)
        print(f"[FashionPilot] Database mode: {settings.database_hint}")
        db.init_schema()
        db.ensure_demo_seed()
        yield

    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    static_dir = os.path.join(os.path.dirname(__file__), "static")
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    def require_session(request: Request) -> SessionPayload:
        token = request.cookies.get(SESSION_COOKIE_NAME)
        if not token:
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header[7:].strip()
        payload = verify_session_token(token or "", settings.auth_secret)
        if not payload:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录商家账号")
        return payload

    # ---------- Health & SPA Shell ----------

    @app.get("/health")
    def healthcheck() -> dict[str, Any]:
        return {
            "status": "ok",
            "app": settings.app_name,
            "database": "postgresql" if settings.is_postgres else "sqlite_local",
            "database_source": settings.database_source,
            "database_hint": settings.database_hint,
            "cloudsql_sockets_detected": list(settings.cloudsql_sockets),
            "auth_provider": "supabase" if settings.use_supabase_auth else "local_cookie",
            "ai_provider": "gemini" if ai.is_live_gemini else "preview_fallback",
        }

    @app.get("/", response_class=HTMLResponse)
    def serve_index() -> FileResponse:
        return FileResponse(os.path.join(static_dir, "index.html"))

    @app.get("/uploads/{tenant_id}/{filename}")
    def serve_upload(tenant_id: str, filename: str, session: SessionPayload = Depends(require_session)) -> FileResponse:
        if tenant_id != session.tenant_id:
            raise HTTPException(status_code=403, detail="无权访问其他商家的文件")
        safe_name = os.path.basename(filename)
        path = os.path.join(settings.upload_dir, tenant_id, safe_name)
        if not os.path.isfile(path):
            raise HTTPException(status_code=404, detail="文件不存在")
        return FileResponse(path)

    # ---------- Auth Routes ----------

    @app.post("/api/auth/register")
    async def register(body: RegisterRequest, response: Response) -> dict[str, Any]:
        email = body.email.strip().lower()
        store_name = body.store_name.strip()
        display_name = body.display_name.strip() or f"{store_name} 店长"
        external_uid: str | None = None
        auth_provider = "local"
        pw_hash: str | None = hash_password(body.password)

        if settings.use_supabase_auth:
            supa = SupabaseAuthClient(settings.supabase_url, settings.supabase_anon_key)
            try:
                supa_data = await supa.sign_up(email, body.password, display_name)
                supa_user = supa_data.get("user") or supa_data
                external_uid = str(supa_user.get("id") or "") or None
                auth_provider = "supabase"
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        ts = now_iso()
        user_id = new_id()
        tenant_id = new_id()

        with db.connection() as conn:
            existing = db.fetch_one(conn, "SELECT id FROM users WHERE email = ?", (email,))
            if existing:
                raise HTTPException(status_code=409, detail="该邮箱已被注册，请直接登录")

            db.execute(
                conn,
                "INSERT INTO tenants (id, name, slug, industry, timezone, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (tenant_id, store_name, slugify(store_name), body.industry, "Asia/Singapore", ts),
            )
            db.execute(
                conn,
                """
                INSERT INTO users (id, email, display_name, password_hash, auth_provider, external_uid, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, email, display_name, pw_hash, auth_provider, external_uid, ts),
            )
            db.execute(
                conn,
                "INSERT INTO memberships (tenant_id, user_id, role, created_at) VALUES (?, ?, ?, ?)",
                (tenant_id, user_id, "owner", ts),
            )
            db.execute(
                conn,
                """
                INSERT INTO brand_profiles (
                    tenant_id, brand_name, location, description, target_audience,
                    main_products, brand_tone, languages, social_channels,
                    content_preferences, hashtag_rules, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tenant_id,
                    store_name,
                    body.location,
                    f"{store_name} 官方品牌档案",
                    "25-40岁都市消费者",
                    "女装、日常穿搭单品",
                    "自然、亲切、有质感",
                    json.dumps(["en", "zh-CN"]),
                    json.dumps({}),
                    json.dumps(["自然口语", "不要过度夸张", "不要强制推销"]),
                    json.dumps([]),
                    ts,
                ),
            )

        token = create_session_token(
            user_id=user_id,
            tenant_id=tenant_id,
            email=email,
            role="owner",
            secret=settings.auth_secret,
            ttl_seconds=settings.session_ttl_seconds,
        )
        _set_session_cookie(response, token, settings)
        return {
            "ok": True,
            "user": {"id": user_id, "email": email, "display_name": display_name},
            "tenant": {"id": tenant_id, "name": store_name, "role": "owner"},
        }

    @app.post("/api/auth/login")
    async def login(body: LoginRequest, response: Response) -> dict[str, Any]:
        email = body.email.strip().lower()

        if settings.use_supabase_auth:
            supa = SupabaseAuthClient(settings.supabase_url, settings.supabase_anon_key)
            try:
                await supa.sign_in(email, body.password)
            except ValueError as exc:
                # Fall back to local password check if user was seeded locally
                with db.connection() as conn:
                    local_u = db.fetch_one(conn, "SELECT password_hash FROM users WHERE email = ?", (email,))
                    if not local_u or not verify_password(body.password, local_u.get("password_hash") or ""):
                        raise HTTPException(status_code=401, detail=str(exc)) from exc

        with db.connection() as conn:
            user = db.fetch_one(conn, "SELECT * FROM users WHERE email = ?", (email,))
            if not user:
                raise HTTPException(status_code=401, detail="邮箱或密码错误")

            if not settings.use_supabase_auth:
                if not verify_password(body.password, user.get("password_hash") or ""):
                    raise HTTPException(status_code=401, detail="邮箱或密码错误")

            membership = db.fetch_one(
                conn,
                """
                SELECT m.tenant_id, m.role, t.name AS tenant_name
                FROM memberships m
                JOIN tenants t ON t.id = m.tenant_id
                WHERE m.user_id = ?
                ORDER BY m.created_at ASC
                LIMIT 1
                """,
                (user["id"],),
            )
            if not membership:
                raise HTTPException(status_code=403, detail="当前账号未关联任何店铺")

        token = create_session_token(
            user_id=user["id"],
            tenant_id=membership["tenant_id"],
            email=user["email"],
            role=membership["role"],
            secret=settings.auth_secret,
            ttl_seconds=settings.session_ttl_seconds,
        )
        _set_session_cookie(response, token, settings)
        return {
            "ok": True,
            "user": {"id": user["id"], "email": user["email"], "display_name": user["display_name"]},
            "tenant": {"id": membership["tenant_id"], "name": membership["tenant_name"], "role": membership["role"]},
        }

    @app.post("/api/auth/demo-login")
    def demo_login(response: Response) -> dict[str, Any]:
        db.ensure_demo_seed()
        with db.connection() as conn:
            row = db.fetch_one(
                conn,
                """
                SELECT u.id AS user_id, u.email, u.display_name, m.tenant_id, m.role, t.name AS tenant_name
                FROM users u
                JOIN memberships m ON m.user_id = u.id
                JOIN tenants t ON t.id = m.tenant_id
                WHERE u.email = ?
                LIMIT 1
                """,
                ("demo@lunafashion.sg",),
            )
            if not row:
                raise HTTPException(status_code=500, detail="演示账号初始化失败")

        token = create_session_token(
            user_id=row["user_id"],
            tenant_id=row["tenant_id"],
            email=row["email"],
            role=row["role"],
            secret=settings.auth_secret,
            ttl_seconds=settings.session_ttl_seconds,
        )
        _set_session_cookie(response, token, settings)
        return {
            "ok": True,
            "user": {"id": row["user_id"], "email": row["email"], "display_name": row["display_name"]},
            "tenant": {"id": row["tenant_id"], "name": row["tenant_name"], "role": row["role"]},
        }

    @app.post("/api/auth/logout")
    def logout(response: Response) -> dict[str, bool]:
        response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
        return {"ok": True}

    @app.get("/api/auth/me")
    def me(session: SessionPayload = Depends(require_session)) -> dict[str, Any]:
        with db.connection() as conn:
            user = db.fetch_one(conn, "SELECT id, email, display_name FROM users WHERE id = ?", (session.user_id,))
            tenant = db.fetch_one(conn, "SELECT id, name, slug, timezone FROM tenants WHERE id = ?", (session.tenant_id,))
            if not user or not tenant:
                raise HTTPException(status_code=401, detail="会话已失效，请重新登录")
        return {
            "user": user,
            "tenant": {**tenant, "role": session.role},
            "capabilities": {
                "database": f"PostgreSQL ({settings.database_source})" if settings.is_postgres else "SQLite 本地模式（未连接外部数据库）",
                "database_is_postgres": settings.is_postgres,
                "database_hint": settings.database_hint,
                "auth": "Supabase Auth" if settings.use_supabase_auth else "Cookie 安全认证",
                "ai": f"Gemini ({settings.gemini_model})" if ai.is_live_gemini else "智能模板预览模式（配置 GEMINI_API_KEY 后自动启用 Gemini）",
            },
        }

    # ---------- Dashboard ----------

    @app.get("/api/dashboard")
    def get_dashboard(session: SessionPayload = Depends(require_session)) -> dict[str, Any]:
        tid = session.tenant_id
        with db.connection() as conn:
            posts = db.fetch_all(
                conn,
                """
                SELECT cp.*, p.name AS product_name, p.image_url AS product_image
                FROM content_posts cp
                LEFT JOIN products p ON p.id = cp.product_id
                WHERE cp.tenant_id = ?
                ORDER BY cp.scheduled_at ASC, cp.created_at DESC
                """,
                (tid,),
            )
            products_count_row = db.fetch_one(
                conn, "SELECT COUNT(*) AS cnt FROM products WHERE tenant_id = ?", (tid,)
            )
            assets_count_row = db.fetch_one(
                conn, "SELECT COUNT(*) AS cnt FROM assets WHERE tenant_id = ?", (tid,)
            )

        products_count = int((products_count_row or {}).get("cnt") or 0)
        assets_count = int((assets_count_row or {}).get("cnt") or 0)
        weekly_completed = sum(1 for p in posts if p["status"] in ("approved", "published"))
        pending_review = sum(1 for p in posts if p["status"] == "pending_review")
        to_publish = sum(1 for p in posts if p["status"] in ("approved", "scheduled"))
        monthly_created = len(posts)

        return {
            "kpis": {
                "weekly_completed": weekly_completed,
                "weekly_target": max(5, len(posts[:5])),
                "pending_review": pending_review,
                "to_publish": to_publish,
                "products_count": products_count,
                "assets_count": max(products_count, assets_count),
                "monthly_created": monthly_created,
            },
            "weekly_schedule": posts[:7],
        }

    # ---------- Products & Assets ----------

    def _hydrate_products(conn: Any, tenant_id: str) -> list[dict[str, Any]]:
        products = db.fetch_all(
            conn,
            "SELECT * FROM products WHERE tenant_id = ? ORDER BY created_at DESC",
            (tenant_id,),
        )
        variants = db.fetch_all(
            conn,
            "SELECT * FROM product_variants WHERE tenant_id = ?",
            (tenant_id,),
        )
        by_prod: dict[str, list[dict[str, Any]]] = {}
        for v in variants:
            by_prod.setdefault(v["product_id"], []).append(v)

        for p in products:
            p["product_features"] = decode_json_field(p.get("product_features"), [])
            p["variants"] = by_prod.get(p["id"], [])
            p["colors"] = sorted({v["color"] for v in p["variants"] if v.get("color")})
            p["sizes"] = sorted({v["size"] for v in p["variants"] if v.get("size")})
        return products

    @app.get("/api/products")
    def list_products(session: SessionPayload = Depends(require_session)) -> dict[str, Any]:
        with db.connection() as conn:
            items = _hydrate_products(conn, session.tenant_id)
        return {"items": items}

    @app.post("/api/products")
    def create_product(body: ProductRequest, session: SessionPayload = Depends(require_session)) -> dict[str, Any]:
        tid = session.tenant_id
        pid = new_id()
        ts = now_iso()
        with db.connection() as conn:
            db.execute(
                conn,
                """
                INSERT INTO products (
                    id, tenant_id, name, category, price, currency, material,
                    description, product_features, status, image_url, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    tid,
                    body.name.strip(),
                    body.category.strip(),
                    body.price,
                    body.currency.strip().upper()[:3] or "SGD",
                    body.material.strip(),
                    body.description.strip(),
                    json.dumps(body.product_features),
                    body.status,
                    body.image_url.strip(),
                    ts,
                    ts,
                ),
            )
            for idx, v in enumerate(body.variants):
                sku = (v.sku or f"{pid[:6]}-{idx + 1}").upper()
                db.execute(
                    conn,
                    """
                    INSERT INTO product_variants (id, tenant_id, product_id, sku, color, size, stock_quantity)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (new_id(), tid, pid, sku, v.color.strip(), v.size.strip(), v.stock_quantity),
                )
            if body.image_url.strip():
                db.execute(
                    conn,
                    """
                    INSERT INTO assets (id, tenant_id, product_id, storage_path, asset_type, rights_confirmed, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (new_id(), tid, pid, body.image_url.strip(), "product_image", True if db.is_postgres else 1, ts),
                )
            items = [p for p in _hydrate_products(conn, tid) if p["id"] == pid]
        return {"item": items[0]}

    @app.patch("/api/products/{product_id}")
    def update_product(
        product_id: str, body: ProductRequest, session: SessionPayload = Depends(require_session)
    ) -> dict[str, Any]:
        tid = session.tenant_id
        ts = now_iso()
        with db.connection() as conn:
            existing = db.fetch_one(
                conn, "SELECT id FROM products WHERE id = ? AND tenant_id = ?", (product_id, tid)
            )
            if not existing:
                raise HTTPException(status_code=404, detail="商品不存在")
            db.execute(
                conn,
                """
                UPDATE products
                SET name = ?, category = ?, price = ?, currency = ?, material = ?,
                    description = ?, product_features = ?, status = ?, image_url = ?, updated_at = ?
                WHERE id = ? AND tenant_id = ?
                """,
                (
                    body.name.strip(),
                    body.category.strip(),
                    body.price,
                    body.currency.strip().upper()[:3] or "SGD",
                    body.material.strip(),
                    body.description.strip(),
                    json.dumps(body.product_features),
                    body.status,
                    body.image_url.strip(),
                    ts,
                    product_id,
                    tid,
                ),
            )
            db.execute(
                conn, "DELETE FROM product_variants WHERE product_id = ? AND tenant_id = ?", (product_id, tid)
            )
            for idx, v in enumerate(body.variants):
                sku = (v.sku or f"{product_id[:6]}-{idx + 1}").upper()
                db.execute(
                    conn,
                    """
                    INSERT INTO product_variants (id, tenant_id, product_id, sku, color, size, stock_quantity)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (new_id(), tid, product_id, sku, v.color.strip(), v.size.strip(), v.stock_quantity),
                )
            items = [p for p in _hydrate_products(conn, tid) if p["id"] == product_id]
        return {"item": items[0]}

    @app.delete("/api/products/{product_id}")
    def delete_product(product_id: str, session: SessionPayload = Depends(require_session)) -> dict[str, bool]:
        with db.connection() as conn:
            existing = db.fetch_one(
                conn, "SELECT id FROM products WHERE id = ? AND tenant_id = ?", (product_id, session.tenant_id)
            )
            if not existing:
                raise HTTPException(status_code=404, detail="商品不存在")
            db.execute(conn, "DELETE FROM products WHERE id = ? AND tenant_id = ?", (product_id, session.tenant_id))
        return {"ok": True}

    @app.post("/api/assets/upload")
    async def upload_asset(
        file: UploadFile = File(...),
        product_id: str | None = Form(default=None),
        session: SessionPayload = Depends(require_session),
    ) -> dict[str, Any]:
        tid = session.tenant_id
        raw = await file.read()
        if len(raw) > 8 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="图片大小不能超过 8MB")

        ext = os.path.splitext(file.filename or "image.jpg")[1].lower() or ".jpg"
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
            ext = ".jpg"
        safe_filename = f"{uuid.uuid4().hex}{ext}"

        public_url = ""
        # Optional upload to Supabase Storage when configured
        if settings.supabase_url and settings.supabase_anon_key:
            object_path = f"{tid}/{safe_filename}"
            upload_endpoint = (
                f"{settings.supabase_url}/storage/v1/object/{settings.supabase_storage_bucket}/{object_path}"
            )
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    resp = await client.post(
                        upload_endpoint,
                        headers={
                            "apikey": settings.supabase_anon_key,
                            "Authorization": f"Bearer {settings.supabase_anon_key}",
                            "Content-Type": file.content_type or "image/jpeg",
                        },
                        content=raw,
                    )
                    if resp.status_code < 300:
                        public_url = (
                            f"{settings.supabase_url}/storage/v1/object/public/"
                            f"{settings.supabase_storage_bucket}/{object_path}"
                        )
            except Exception:
                public_url = ""

        if not public_url:
            tenant_dir = os.path.join(settings.upload_dir, tid)
            os.makedirs(tenant_dir, exist_ok=True)
            dest = os.path.join(tenant_dir, safe_filename)
            with open(dest, "wb") as fh:
                fh.write(raw)
            public_url = f"/uploads/{tid}/{safe_filename}"

        asset_id = new_id()
        with db.connection() as conn:
            db.execute(
                conn,
                """
                INSERT INTO assets (id, tenant_id, product_id, storage_path, asset_type, rights_confirmed, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (asset_id, tid, product_id or None, public_url, "product_image", True if db.is_postgres else 1, now_iso()),
            )
        return {"asset_id": asset_id, "url": public_url}

    # ---------- Brand Profile ----------

    def _ensure_brand_profile(conn: Any, tenant_id: str) -> dict[str, Any] | None:
        bp = db.fetch_one(conn, "SELECT * FROM brand_profiles WHERE tenant_id = ?", (tenant_id,))
        if bp:
            return bp
        tenant = db.fetch_one(conn, "SELECT id, name FROM tenants WHERE id = ?", (tenant_id,))
        if not tenant:
            return None
        store_name = tenant.get("name") or "Fashion Store"
        ts = now_iso()
        db.execute(
            conn,
            """
            INSERT INTO brand_profiles (
                tenant_id, brand_name, location, description, target_audience,
                main_products, brand_tone, languages, social_channels,
                content_preferences, hashtag_rules, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (tenant_id) DO NOTHING
            """,
            (
                tenant_id,
                store_name,
                "Singapore",
                f"{store_name} 官方品牌档案",
                "25-40岁都市消费者",
                "女装、日常穿搭单品",
                "自然、亲切、有质感",
                json.dumps(["en", "zh-CN"]),
                json.dumps({}),
                json.dumps(["自然口语", "不要过度夸张", "不要强制推销"]),
                json.dumps([]),
                ts,
            ),
        )
        return db.fetch_one(conn, "SELECT * FROM brand_profiles WHERE tenant_id = ?", (tenant_id,))

    @app.get("/api/brand-profile")
    def get_brand_profile(session: SessionPayload = Depends(require_session)) -> dict[str, Any]:
        with db.connection() as conn:
            bp = _ensure_brand_profile(conn, session.tenant_id)
        if not bp:
            raise HTTPException(status_code=404, detail="品牌档案不存在")
        bp["languages"] = decode_json_field(bp.get("languages"), ["en", "zh-CN"])
        bp["social_channels"] = decode_json_field(bp.get("social_channels"), {})
        bp["content_preferences"] = decode_json_field(bp.get("content_preferences"), [])
        bp["hashtag_rules"] = decode_json_field(bp.get("hashtag_rules"), [])
        return {"profile": bp}

    @app.put("/api/brand-profile")
    def update_brand_profile(
        body: BrandProfileRequest, session: SessionPayload = Depends(require_session)
    ) -> dict[str, Any]:
        ts = now_iso()
        with db.connection() as conn:
            db.execute(
                conn,
                """
                INSERT INTO brand_profiles (
                    tenant_id, brand_name, location, description, target_audience,
                    main_products, brand_tone, languages, social_channels,
                    content_preferences, hashtag_rules, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (tenant_id) DO UPDATE SET
                    brand_name = EXCLUDED.brand_name,
                    location = EXCLUDED.location,
                    description = EXCLUDED.description,
                    target_audience = EXCLUDED.target_audience,
                    main_products = EXCLUDED.main_products,
                    brand_tone = EXCLUDED.brand_tone,
                    languages = EXCLUDED.languages,
                    social_channels = EXCLUDED.social_channels,
                    content_preferences = EXCLUDED.content_preferences,
                    hashtag_rules = EXCLUDED.hashtag_rules,
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    session.tenant_id,
                    body.brand_name.strip(),
                    body.location.strip(),
                    body.description.strip(),
                    body.target_audience.strip(),
                    body.main_products.strip(),
                    body.brand_tone.strip(),
                    json.dumps(body.languages),
                    json.dumps(body.social_channels),
                    json.dumps(body.content_preferences),
                    json.dumps(body.hashtag_rules),
                    ts,
                ),
            )
            db.execute(
                conn,
                "UPDATE tenants SET name = ? WHERE id = ?",
                (body.brand_name.strip(), session.tenant_id),
            )
        return get_brand_profile(session)

    # ---------- AI Studio & Weekly Plan ----------

    @app.post("/api/ai/analyze-product")
    async def analyze_product(
        file: UploadFile = File(...), session: SessionPayload = Depends(require_session)
    ) -> dict[str, Any]:
        raw = await file.read()
        if len(raw) > 8 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="图片大小不能超过 8MB")
        result = await ai.analyze_product_image(raw, file.content_type or "image/jpeg", file.filename or "product.jpg")
        with db.connection() as conn:
            db.execute(
                conn,
                """
                INSERT INTO ai_jobs (id, tenant_id, job_type, model, prompt_version, status, input, output, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id(),
                    session.tenant_id,
                    "analyze_product",
                    settings.gemini_model if ai.is_live_gemini else "preview-template-engine",
                    PROMPT_VERSION,
                    "completed",
                    json.dumps({"filename": file.filename}),
                    json.dumps(result),
                    now_iso(),
                ),
            )
        return result

    @app.post("/api/ai/generate-content")
    async def generate_content(
        body: GenerateContentRequest, session: SessionPayload = Depends(require_session)
    ) -> dict[str, Any]:
        tid = session.tenant_id
        with db.connection() as conn:
            brand = _ensure_brand_profile(conn, tid) or {}
            brand["languages"] = decode_json_field(brand.get("languages"), ["en", "zh-CN"])
            brand["content_preferences"] = decode_json_field(brand.get("content_preferences"), [])

            product: dict[str, Any] | None = None
            variants: list[dict[str, Any]] = []
            if body.product_id:
                product = db.fetch_one(
                    conn, "SELECT * FROM products WHERE id = ? AND tenant_id = ?", (body.product_id, tid)
                )
                if not product:
                    raise HTTPException(status_code=404, detail="所选商品不存在")
                product["product_features"] = decode_json_field(product.get("product_features"), [])
                variants = db.fetch_all(
                    conn,
                    "SELECT * FROM product_variants WHERE product_id = ? AND tenant_id = ?",
                    (body.product_id, tid),
                )

        job_id = new_id()
        try:
            result = await ai.generate_content_versions(
                brand=brand,
                product=product,
                variants=variants,
                platform=body.platform,
                language=body.language,
                objective=body.objective,
                style=body.style,
                extra_notes=body.extra_notes,
            )
            status_val = "completed"
            err_msg = ""
        except Exception as exc:
            status_val = "failed"
            err_msg = str(exc)
            raise HTTPException(status_code=502, detail=f"AI 生成失败: {err_msg}") from exc
        finally:
            with db.connection() as conn:
                db.execute(
                    conn,
                    """
                    INSERT INTO ai_jobs (
                        id, tenant_id, job_type, model, prompt_version, status, input, output, error_message, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        tid,
                        "generate_content",
                        settings.gemini_model if ai.is_live_gemini else "preview-template-engine",
                        PROMPT_VERSION,
                        status_val,
                        json.dumps(body.model_dump()),
                        json.dumps(result if status_val == "completed" else {}),
                        err_msg,
                        now_iso(),
                    ),
                )

        return {"job_id": job_id, **result}

    @app.post("/api/ai/generate-weekly-plan")
    async def generate_weekly_plan(session: SessionPayload = Depends(require_session)) -> dict[str, Any]:
        tid = session.tenant_id
        with db.connection() as conn:
            brand = _ensure_brand_profile(conn, tid) or {}
            brand["languages"] = decode_json_field(brand.get("languages"), ["en", "zh-CN"])
            brand["content_preferences"] = decode_json_field(brand.get("content_preferences"), [])
            products = _hydrate_products(conn, tid)

        today = datetime.now(timezone.utc).date()
        monday = today - timedelta(days=today.weekday())
        plan_slots = [
            ("周一上新推荐", "Instagram", "en", "new_arrival", "carousel", 0),
            ("周二穿搭技巧互动", "Facebook", "zh-CN", "engagement", "post", 1),
            ("周三 30秒试穿脚本", "TikTok", "en", "sales", "video_script", 2),
            ("周四单品风格灵感", "小红书", "zh-CN", "branding", "note", 3),
            ("周末热卖单品精选", "Instagram", "bilingual", "sales", "post", 4),
        ]

        created_posts: list[dict[str, Any]] = []
        campaign_id = new_id()
        ts = now_iso()

        with db.connection() as conn:
            db.execute(
                conn,
                "INSERT INTO campaigns (id, tenant_id, name, objective, start_date, end_date, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (campaign_id, tid, f"AI 周计划 ({monday.isoformat()})", "weekly_mix", monday.isoformat(), (monday + timedelta(days=6)).isoformat(), "active", ts),
            )

        for idx, (theme, platform, lang, obj, ctype, offset) in enumerate(plan_slots):
            prod = products[idx % len(products)] if products else None
            variants = prod.get("variants", []) if prod else []
            gen = await ai.generate_content_versions(
                brand=brand,
                product=prod,
                variants=variants,
                platform=platform,
                language=lang,
                objective=obj,
                style=brand.get("brand_tone") or "自然优雅",
                extra_notes=theme,
            )
            chosen = gen["versions"][0]
            post_id = new_id()
            sched = (
                datetime.combine(monday + timedelta(days=offset), datetime.min.time(), tzinfo=timezone.utc)
                + timedelta(hours=10)
            ).isoformat()
            title = f"{theme} · {prod['name']}" if prod else theme

            with db.connection() as conn:
                db.execute(
                    conn,
                    """
                    INSERT INTO content_posts (
                        id, tenant_id, campaign_id, product_id, title, theme, platform,
                        language, content_type, objective, style_label, status,
                        scheduled_at, current_version, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        post_id,
                        tid,
                        campaign_id,
                        prod["id"] if prod else None,
                        title,
                        theme,
                        platform,
                        lang,
                        ctype,
                        obj,
                        chosen.get("version_label", ""),
                        "pending_review",
                        sched,
                        1,
                        ts,
                        ts,
                    ),
                )
                db.execute(
                    conn,
                    """
                    INSERT INTO content_versions (
                        id, tenant_id, post_id, headline, caption, hashtags,
                        call_to_action, script, version_number, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_id(),
                        tid,
                        post_id,
                        chosen.get("headline", ""),
                        chosen.get("caption", ""),
                        json.dumps(chosen.get("hashtags", [])),
                        chosen.get("call_to_action", ""),
                        json.dumps(chosen.get("tiktok_script", {})),
                        1,
                        ts,
                    ),
                )
            created_posts.append({"id": post_id, "title": title, "platform": platform, "scheduled_at": sched})

        return {"campaign_id": campaign_id, "created": created_posts}

    # ---------- Calendar & Content Library ----------

    def _query_posts(
        conn: Any,
        tenant_id: str,
        *,
        platform: str | None = None,
        status_filter: str | None = None,
        product_id: str | None = None,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = ["cp.tenant_id = ?"]
        params: list[Any] = [tenant_id]
        if platform:
            clauses.append("cp.platform = ?")
            params.append(platform)
        if status_filter:
            clauses.append("cp.status = ?")
            params.append(status_filter)
        if product_id:
            clauses.append("cp.product_id = ?")
            params.append(product_id)

        where_sql = " AND ".join(clauses)
        rows = db.fetch_all(
            conn,
            f"""
            SELECT cp.*, p.name AS product_name, p.category AS product_category,
                   p.image_url AS product_image,
                   cv.headline, cv.caption, cv.hashtags, cv.call_to_action, cv.script
            FROM content_posts cp
            LEFT JOIN products p ON p.id = cp.product_id
            LEFT JOIN content_versions cv
              ON cv.post_id = cp.id AND cv.version_number = cp.current_version
            WHERE {where_sql}
            ORDER BY COALESCE(cp.scheduled_at, cp.created_at) ASC
            """,
            tuple(params),
        )
        q = (search or "").strip().lower()
        results: list[dict[str, Any]] = []
        for r in rows:
            r["hashtags"] = decode_json_field(r.get("hashtags"), [])
            r["script"] = decode_json_field(r.get("script"), {})
            if q:
                hay = " ".join(
                    [
                        str(r.get("title") or ""),
                        str(r.get("theme") or ""),
                        str(r.get("headline") or ""),
                        str(r.get("caption") or ""),
                        str(r.get("product_name") or ""),
                    ]
                ).lower()
                if q not in hay:
                    continue
            results.append(r)
        return results

    @app.get("/api/calendar")
    def get_calendar(session: SessionPayload = Depends(require_session)) -> dict[str, Any]:
        with db.connection() as conn:
            items = _query_posts(conn, session.tenant_id)
        return {"items": items}

    @app.get("/api/content")
    def list_content(
        platform: str | None = None,
        status: str | None = None,
        product_id: str | None = None,
        search: str | None = None,
        session: SessionPayload = Depends(require_session),
    ) -> dict[str, Any]:
        with db.connection() as conn:
            items = _query_posts(
                conn,
                session.tenant_id,
                platform=platform or None,
                status_filter=status or None,
                product_id=product_id or None,
                search=search or None,
            )
        return {"items": items}

    @app.post("/api/content")
    def create_content(body: SaveContentRequest, session: SessionPayload = Depends(require_session)) -> dict[str, Any]:
        tid = session.tenant_id
        post_id = new_id()
        ts = now_iso()
        title = body.title.strip() or body.headline.strip() or f"{body.platform} 营销内容"
        with db.connection() as conn:
            if body.product_id:
                prod = db.fetch_one(
                    conn, "SELECT id FROM products WHERE id = ? AND tenant_id = ?", (body.product_id, tid)
                )
                if not prod:
                    raise HTTPException(status_code=404, detail="关联商品不存在")

            db.execute(
                conn,
                """
                INSERT INTO content_posts (
                    id, tenant_id, product_id, title, theme, platform, language,
                    content_type, objective, style_label, status, scheduled_at,
                    current_version, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    post_id,
                    tid,
                    body.product_id or None,
                    title,
                    body.theme.strip() or body.objective,
                    body.platform,
                    body.language,
                    body.content_type,
                    body.objective,
                    body.style_label,
                    body.status,
                    body.scheduled_at,
                    1,
                    ts,
                    ts,
                ),
            )
            db.execute(
                conn,
                """
                INSERT INTO content_versions (
                    id, tenant_id, post_id, headline, caption, hashtags,
                    call_to_action, script, version_number, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id(),
                    tid,
                    post_id,
                    body.headline,
                    body.caption,
                    json.dumps(body.hashtags),
                    body.call_to_action,
                    json.dumps(body.script),
                    1,
                    ts,
                ),
            )
            items = [x for x in _query_posts(conn, tid) if x["id"] == post_id]
        return {"item": items[0]}

    @app.get("/api/content/{post_id}/versions")
    def get_content_versions(post_id: str, session: SessionPayload = Depends(require_session)) -> dict[str, Any]:
        with db.connection() as conn:
            versions = db.fetch_all(
                conn,
                """
                SELECT * FROM content_versions
                WHERE post_id = ? AND tenant_id = ?
                ORDER BY version_number DESC
                """,
                (post_id, session.tenant_id),
            )
        for v in versions:
            v["hashtags"] = decode_json_field(v.get("hashtags"), [])
            v["script"] = decode_json_field(v.get("script"), {})
        return {"versions": versions}

    @app.patch("/api/content/{post_id}")
    def update_content(
        post_id: str, body: UpdateContentRequest, session: SessionPayload = Depends(require_session)
    ) -> dict[str, Any]:
        tid = session.tenant_id
        ts = now_iso()
        with db.connection() as conn:
            post = db.fetch_one(
                conn, "SELECT * FROM content_posts WHERE id = ? AND tenant_id = ?", (post_id, tid)
            )
            if not post:
                raise HTTPException(status_code=404, detail="内容不存在")

            cur_ver = db.fetch_one(
                conn,
                "SELECT * FROM content_versions WHERE post_id = ? AND version_number = ?",
                (post_id, post["current_version"]),
            )
            new_ver_num = int(post["current_version"])
            text_changed = any(
                x is not None for x in (body.headline, body.caption, body.hashtags, body.call_to_action, body.script)
            )
            if text_changed:
                new_ver_num += 1
                db.execute(
                    conn,
                    """
                    INSERT INTO content_versions (
                        id, tenant_id, post_id, headline, caption, hashtags,
                        call_to_action, script, version_number, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_id(),
                        tid,
                        post_id,
                        body.headline if body.headline is not None else (cur_ver or {}).get("headline", ""),
                        body.caption if body.caption is not None else (cur_ver or {}).get("caption", ""),
                        json.dumps(
                            body.hashtags
                            if body.hashtags is not None
                            else decode_json_field((cur_ver or {}).get("hashtags"), [])
                        ),
                        body.call_to_action
                        if body.call_to_action is not None
                        else (cur_ver or {}).get("call_to_action", ""),
                        json.dumps(
                            body.script
                            if body.script is not None
                            else decode_json_field((cur_ver or {}).get("script"), {})
                        ),
                        new_ver_num,
                        ts,
                    ),
                )

            db.execute(
                conn,
                """
                UPDATE content_posts
                SET title = ?, theme = ?, platform = ?, status = ?, scheduled_at = ?,
                    current_version = ?, updated_at = ?
                WHERE id = ? AND tenant_id = ?
                """,
                (
                    body.title if body.title is not None else post["title"],
                    body.theme if body.theme is not None else post["theme"],
                    body.platform if body.platform is not None else post["platform"],
                    body.status if body.status is not None else post["status"],
                    body.scheduled_at if body.scheduled_at is not None else post["scheduled_at"],
                    new_ver_num,
                    ts,
                    post_id,
                    tid,
                ),
            )
            items = [x for x in _query_posts(conn, tid) if x["id"] == post_id]
        return {"item": items[0]}

    @app.post("/api/content/{post_id}/restore/{version_number}")
    def restore_content_version(
        post_id: str, version_number: int, session: SessionPayload = Depends(require_session)
    ) -> dict[str, Any]:
        tid = session.tenant_id
        ts = now_iso()
        with db.connection() as conn:
            post = db.fetch_one(
                conn, "SELECT * FROM content_posts WHERE id = ? AND tenant_id = ?", (post_id, tid)
            )
            target = db.fetch_one(
                conn,
                "SELECT * FROM content_versions WHERE post_id = ? AND tenant_id = ? AND version_number = ?",
                (post_id, tid, version_number),
            )
            if not post or not target:
                raise HTTPException(status_code=404, detail="历史版本不存在")

            new_ver = int(post["current_version"]) + 1
            db.execute(
                conn,
                """
                INSERT INTO content_versions (
                    id, tenant_id, post_id, headline, caption, hashtags,
                    call_to_action, script, version_number, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id(),
                    tid,
                    post_id,
                    target["headline"],
                    target["caption"],
                    target["hashtags"] if isinstance(target["hashtags"], str) else json.dumps(target["hashtags"]),
                    target["call_to_action"],
                    target["script"] if isinstance(target["script"], str) else json.dumps(target["script"]),
                    new_ver,
                    ts,
                ),
            )
            db.execute(
                conn,
                "UPDATE content_posts SET current_version = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
                (new_ver, ts, post_id, tid),
            )
            items = [x for x in _query_posts(conn, tid) if x["id"] == post_id]
        return {"item": items[0]}

    @app.post("/api/content/{post_id}/approve")
    def approve_content(post_id: str, session: SessionPayload = Depends(require_session)) -> dict[str, Any]:
        with db.connection() as conn:
            existing = db.fetch_one(
                conn, "SELECT id FROM content_posts WHERE id = ? AND tenant_id = ?", (post_id, session.tenant_id)
            )
            if not existing:
                raise HTTPException(status_code=404, detail="内容不存在")
            db.execute(
                conn,
                "UPDATE content_posts SET status = 'approved', updated_at = ? WHERE id = ? AND tenant_id = ?",
                (now_iso(), post_id, session.tenant_id),
            )
        return {"ok": True}

    @app.post("/api/content/{post_id}/published")
    def publish_content(post_id: str, session: SessionPayload = Depends(require_session)) -> dict[str, Any]:
        ts = now_iso()
        with db.connection() as conn:
            existing = db.fetch_one(
                conn, "SELECT id FROM content_posts WHERE id = ? AND tenant_id = ?", (post_id, session.tenant_id)
            )
            if not existing:
                raise HTTPException(status_code=404, detail="内容不存在")
            db.execute(
                conn,
                "UPDATE content_posts SET status = 'published', published_at = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
                (ts, ts, post_id, session.tenant_id),
            )
        return {"ok": True}

    @app.delete("/api/content/{post_id}")
    def delete_content(post_id: str, session: SessionPayload = Depends(require_session)) -> dict[str, bool]:
        with db.connection() as conn:
            existing = db.fetch_one(
                conn, "SELECT id FROM content_posts WHERE id = ? AND tenant_id = ?", (post_id, session.tenant_id)
            )
            if not existing:
                raise HTTPException(status_code=404, detail="内容不存在")
            db.execute(
                conn, "DELETE FROM content_posts WHERE id = ? AND tenant_id = ?", (post_id, session.tenant_id)
            )
        return {"ok": True}

    # ---------- Analytics ----------

    @app.get("/api/metrics")
    def get_metrics(session: SessionPayload = Depends(require_session)) -> dict[str, Any]:
        with db.connection() as conn:
            rows = db.fetch_all(
                conn,
                """
                SELECT m.*, cp.title AS post_title, cp.platform, cp.content_type,
                       p.name AS product_name, p.category AS product_category
                FROM post_metrics m
                JOIN content_posts cp ON cp.id = m.post_id
                LEFT JOIN products p ON p.id = cp.product_id
                WHERE m.tenant_id = ?
                ORDER BY m.recorded_at DESC, m.created_at DESC
                """,
                (session.tenant_id,),
            )
        report = build_analytics_report(rows)
        return {"records": rows, "report": report}

    @app.post("/api/metrics")
    def create_metric(body: MetricCreateRequest, session: SessionPayload = Depends(require_session)) -> dict[str, Any]:
        tid = session.tenant_id
        mid = new_id()
        rec_date = body.recorded_at or datetime.now(timezone.utc).date().isoformat()
        with db.connection() as conn:
            post = db.fetch_one(
                conn, "SELECT id FROM content_posts WHERE id = ? AND tenant_id = ?", (body.post_id, tid)
            )
            if not post:
                raise HTTPException(status_code=404, detail="关联内容不存在")
            db.execute(
                conn,
                """
                INSERT INTO post_metrics (
                    id, tenant_id, post_id, recorded_at, views, likes,
                    comments, shares, saves, inquiries, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mid,
                    tid,
                    body.post_id,
                    rec_date,
                    body.views,
                    body.likes,
                    body.comments,
                    body.shares,
                    body.saves,
                    body.inquiries,
                    now_iso(),
                ),
            )
        return {"id": mid, "ok": True}

    return app


app = create_app()
