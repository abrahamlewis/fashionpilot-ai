"""Unified database layer supporting PostgreSQL (Supabase / Cloud SQL) and SQLite fallback."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Iterator

from .config import Settings
from .security import hash_password


_SQLITE_SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT UNIQUE NOT NULL,
    industry TEXT DEFAULT 'fashion_retail',
    timezone TEXT DEFAULT 'Asia/Singapore',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    display_name TEXT,
    password_hash TEXT,
    auth_provider TEXT DEFAULT 'local',
    external_uid TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memberships (
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'owner',
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, user_id)
);

CREATE TABLE IF NOT EXISTS brand_profiles (
    tenant_id TEXT PRIMARY KEY REFERENCES tenants(id) ON DELETE CASCADE,
    brand_name TEXT NOT NULL,
    location TEXT DEFAULT 'Singapore',
    description TEXT DEFAULT '',
    target_audience TEXT DEFAULT '',
    main_products TEXT DEFAULT '',
    brand_tone TEXT DEFAULT '',
    languages TEXT DEFAULT '["en","zh-CN"]',
    social_channels TEXT DEFAULT '{}',
    content_preferences TEXT DEFAULT '[]',
    hashtag_rules TEXT DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    category TEXT DEFAULT 'Women''s Apparel',
    price REAL NOT NULL DEFAULT 0,
    currency TEXT DEFAULT 'SGD',
    material TEXT DEFAULT '',
    description TEXT DEFAULT '',
    product_features TEXT DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'new',
    image_url TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS product_variants (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    sku TEXT,
    color TEXT DEFAULT '',
    size TEXT DEFAULT '',
    stock_quantity INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    product_id TEXT REFERENCES products(id) ON DELETE SET NULL,
    storage_path TEXT NOT NULL,
    asset_type TEXT NOT NULL DEFAULT 'product_image',
    rights_confirmed INTEGER DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS campaigns (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    objective TEXT NOT NULL DEFAULT 'new_arrival',
    start_date TEXT,
    end_date TEXT,
    status TEXT DEFAULT 'active',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS content_posts (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    campaign_id TEXT REFERENCES campaigns(id) ON DELETE SET NULL,
    product_id TEXT REFERENCES products(id) ON DELETE SET NULL,
    title TEXT NOT NULL DEFAULT '',
    theme TEXT DEFAULT '',
    platform TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    content_type TEXT NOT NULL DEFAULT 'post',
    objective TEXT DEFAULT 'new_arrival',
    style_label TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft',
    scheduled_at TEXT,
    published_at TEXT,
    published_url TEXT DEFAULT '',
    current_version INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS content_versions (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    post_id TEXT NOT NULL REFERENCES content_posts(id) ON DELETE CASCADE,
    headline TEXT DEFAULT '',
    caption TEXT NOT NULL DEFAULT '',
    hashtags TEXT DEFAULT '[]',
    call_to_action TEXT DEFAULT '',
    script TEXT DEFAULT '{}',
    version_number INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (post_id, version_number)
);

CREATE TABLE IF NOT EXISTS ai_jobs (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    job_type TEXT NOT NULL,
    model TEXT DEFAULT 'gemini-2.5-flash',
    prompt_version TEXT DEFAULT 'v1.0',
    status TEXT DEFAULT 'completed',
    input TEXT DEFAULT '{}',
    output TEXT DEFAULT '{}',
    error_message TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS post_metrics (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    post_id TEXT NOT NULL REFERENCES content_posts(id) ON DELETE CASCADE,
    recorded_at TEXT NOT NULL,
    views INTEGER DEFAULT 0,
    likes INTEGER DEFAULT 0,
    comments INTEGER DEFAULT 0,
    shares INTEGER DEFAULT 0,
    saves INTEGER DEFAULT 0,
    inquiries INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


def slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "store"
    return f"{base[:36]}-{uuid.uuid4().hex[:6]}"


def decode_json_field(value: Any, default: Any) -> Any:
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return default
    return default


def _normalize_value(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def normalize_row(row: dict[str, Any]) -> dict[str, Any]:
    return {k: _normalize_value(v) for k, v in row.items()}


class Database:
    """Thin dual-driver database adapter (PostgreSQL via psycopg3 or SQLite)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.is_postgres = settings.is_postgres

    @contextmanager
    def connection(self) -> Iterator[Any]:
        if self.is_postgres:
            import psycopg
            from psycopg.rows import dict_row

            conn = psycopg.connect(
                self.settings.database_url,
                row_factory=dict_row,
                prepare_threshold=None,
                connect_timeout=10,
            )
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        else:
            parent = os.path.dirname(self.settings.sqlite_path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            conn = sqlite3.connect(self.settings.sqlite_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _sql(self, query: str) -> str:
        return query.replace("?", "%s") if self.is_postgres else query

    def execute(self, conn: Any, query: str, params: tuple[Any, ...] = ()) -> Any:
        sql = self._sql(query)
        if self.is_postgres:
            cur = conn.cursor()
            cur.execute(sql, params)
            return cur
        return conn.execute(sql, params)

    def fetch_one(self, conn: Any, query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        cur = self.execute(conn, query, params)
        row = cur.fetchone()
        if row is None:
            return None
        return normalize_row(dict(row))

    def fetch_all(self, conn: Any, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        cur = self.execute(conn, query, params)
        return [normalize_row(dict(r)) for r in cur.fetchall()]

    def init_schema(self) -> None:
        if self.is_postgres:
            schema_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sql", "schema.sql")
            with open(schema_path, "r", encoding="utf-8") as fh:
                schema_sql = fh.read()
            with self.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(schema_sql)
        else:
            with self.connection() as conn:
                conn.executescript(_SQLITE_SCHEMA)

    def ensure_demo_seed(self) -> None:
        """Seed the 'Luna Fashion' demo store if demo@lunafashion.sg does not exist yet."""
        demo_email = "demo@lunafashion.sg"
        with self.connection() as conn:
            existing = self.fetch_one(conn, "SELECT id FROM users WHERE email = ?", (demo_email,))
            if existing:
                return

            ts = now_iso()
            tenant_id = new_id()
            user_id = new_id()
            self.execute(
                conn,
                "INSERT INTO tenants (id, name, slug, industry, timezone, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (tenant_id, "Luna Fashion", "luna-fashion-demo", "fashion_retail", "Asia/Singapore", ts),
            )
            self.execute(
                conn,
                "INSERT INTO users (id, email, display_name, password_hash, auth_provider, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, demo_email, "Luna 店长", hash_password("luna123456"), "local", ts),
            )
            self.execute(
                conn,
                "INSERT INTO memberships (tenant_id, user_id, role, created_at) VALUES (?, ?, ?, ?)",
                (tenant_id, user_id, "owner", ts),
            )
            self.execute(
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
                    "Luna Fashion",
                    "Singapore",
                    "专注新加坡热带气候与职场日常的轻熟韩系女装买手店。",
                    "25-40岁新加坡职场及都市女性",
                    "韩系连衣裙、亚麻衬衫、通勤半身裙、轻盈日常穿搭",
                    "年轻、时尚、优雅、亲切",
                    json.dumps(["en", "zh-CN"]),
                    json.dumps({
                        "instagram": "@lunafashion.sg",
                        "facebook": "Luna Fashion Singapore",
                        "tiktok": "@lunafashion.sg",
                        "xiaohongshu": "Luna新加坡女装",
                    }),
                    json.dumps(["自然口语", "不要过度夸张", "不要强制推销", "保留真实材质与价格"]),
                    json.dumps(["#LunaFashionSG", "#OOTDSingapore", "#SGStyle"]),
                    ts,
                ),
            )

            # Seed sample products
            products_seed = [
                {
                    "id": new_id(),
                    "name": "Summer Floral Dress",
                    "category": "Women's Dress",
                    "price": 59.90,
                    "currency": "SGD",
                    "material": "Cotton Blend",
                    "description": "轻盈透气的夏日碎花连衣裙，适合新加坡周末约会与日常通勤。",
                    "features": ["适合日常穿着", "轻盈舒适", "适合夏季搭配", "A字显瘦版型"],
                    "status": "new",
                    "image_url": "https://images.unsplash.com/photo-1572804013309-59a88b7e92f1?auto=format&fit=crop&w=640&q=80",
                    "variants": [("Pink", "S", 8), ("Pink", "M", 12), ("Blue", "M", 10), ("Blue", "L", 6)],
                },
                {
                    "id": new_id(),
                    "name": "Seoul Linen Work Blazer",
                    "category": "Outerwear",
                    "price": 89.00,
                    "currency": "SGD",
                    "material": "Linen & Viscose",
                    "description": "冷气办公室必备薄款亚麻西装外套，微宽松剪裁不闷热。",
                    "features": ["透气亚麻混纺", "办公室空调百搭", "微落肩显气质"],
                    "status": "hot",
                    "image_url": "https://images.unsplash.com/photo-1591047139829-d91aecb6caea?auto=format&fit=crop&w=640&q=80",
                    "variants": [("Oatmeal", "S", 5), ("Oatmeal", "M", 9), ("Sage", "M", 7)],
                },
                {
                    "id": new_id(),
                    "name": "Breeze Satin Midi Skirt",
                    "category": "Skirts",
                    "price": 49.90,
                    "currency": "SGD",
                    "material": "Polyester Satin",
                    "description": "垂坠感优雅半身裙，搭T恤或衬衫都好看。",
                    "features": ["柔滑垂坠感", "松紧腰头舒适", "一衣多穿"],
                    "status": "promo",
                    "image_url": "https://images.unsplash.com/photo-1583496661160-fb5886a0aaaa?auto=format&fit=crop&w=640&q=80",
                    "variants": [("Champagne", "S", 11), ("Black", "M", 14)],
                },
                {
                    "id": new_id(),
                    "name": "Everyday Ribbed Knit Top",
                    "category": "Tops",
                    "price": 35.90,
                    "currency": "SGD",
                    "material": "Combed Cotton",
                    "description": "高弹力亲肤针织短袖，显瘦方领设计。",
                    "features": ["亲肤棉质", "耐洗不易变形", "日常基础百搭"],
                    "status": "hot",
                    "image_url": "https://images.unsplash.com/photo-1564257631407-4deb1f99d992?auto=format&fit=crop&w=640&q=80",
                    "variants": [("Ivory", "S", 15), ("Mocha", "M", 10), ("Black", "L", 8)],
                },
            ]

            for idx, p in enumerate(products_seed):
                self.execute(
                    conn,
                    """
                    INSERT INTO products (
                        id, tenant_id, name, category, price, currency, material,
                        description, product_features, status, image_url, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        p["id"],
                        tenant_id,
                        p["name"],
                        p["category"],
                        p["price"],
                        p["currency"],
                        p["material"],
                        p["description"],
                        json.dumps(p["features"]),
                        p["status"],
                        p["image_url"],
                        ts,
                        ts,
                    ),
                )
                for v_i, (color, size, qty) in enumerate(p["variants"]):
                    self.execute(
                        conn,
                        """
                        INSERT INTO product_variants (id, tenant_id, product_id, sku, color, size, stock_quantity)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (new_id(), tenant_id, p["id"], f"LF-{idx+1:02d}-{v_i+1:02d}", color, size, qty),
                    )

            # Seed campaign + weekly plan content posts + versions + metrics
            campaign_id = new_id()
            today = datetime.now(timezone.utc).date()
            monday = today - timedelta(days=today.weekday())
            self.execute(
                conn,
                """
                INSERT INTO campaigns (id, tenant_id, name, objective, start_date, end_date, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    campaign_id,
                    tenant_id,
                    "本周夏日韩系上新计划",
                    "new_arrival",
                    monday.isoformat(),
                    (monday + timedelta(days=6)).isoformat(),
                    "active",
                    ts,
                ),
            )

            weekly_posts = [
                {
                    "product_id": products_seed[0]["id"],
                    "title": "新款碎花连衣裙上市",
                    "theme": "新品上市 · Summer Floral Dress",
                    "platform": "Instagram",
                    "language": "en",
                    "content_type": "carousel",
                    "objective": "new_arrival",
                    "status": "approved",
                    "day_offset": 0,
                    "headline": "Effortless Weekend Mood in SG Weather",
                    "caption": "Just landed at Luna Fashion! Meet our Summer Floral Dress in breathable Cotton Blend (Pink & Blue, sizes S-L, S$59.90). Light, airy, and easy to throw on from brunch to Orchard strolls.",
                    "hashtags": ["#LunaFashionSG", "#SummerFloralDress", "#SGStyle", "#OOTDSingapore"],
                    "cta": "DM us 'FLORAL' or tap WhatsApp in bio to reserve your size!",
                    "views": 3240,
                    "likes": 248,
                    "comments": 19,
                    "shares": 24,
                    "saves": 62,
                    "inquiries": 14,
                },
                {
                    "product_id": products_seed[1]["id"],
                    "title": "冷气房 3 种亚麻西装穿搭技巧",
                    "theme": "穿搭建议 · 一衣三穿",
                    "platform": "Facebook",
                    "language": "zh-CN",
                    "content_type": "post",
                    "objective": "engagement",
                    "status": "pending_review",
                    "day_offset": 1,
                    "headline": "新加坡冷气房穿搭不出错：一件亚麻西装的 3 种穿法",
                    "caption": "很多姐妹问办公室冷气太强怎么穿才不会老气？我们店里的 Seoul Linen Work Blazer（亚麻混纺，S$89.00）搭吊带连衣裙、牛仔裤或缎面半裙都很利落透气。你们平时上班最常配哪一种？留言告诉我们！",
                    "hashtags": ["#新加坡穿搭", "#职场女装", "#LunaFashionSG"],
                    "cta": "欢迎留言分享你的通勤穿搭，或私信我们了解尺码。",
                    "views": 1850,
                    "likes": 112,
                    "comments": 28,
                    "shares": 15,
                    "saves": 31,
                    "inquiries": 8,
                },
                {
                    "product_id": products_seed[0]["id"],
                    "title": "新品 30 秒试穿短视频脚本",
                    "theme": "新品短视频脚本",
                    "platform": "TikTok",
                    "language": "en",
                    "content_type": "video_script",
                    "objective": "sales",
                    "status": "scheduled",
                    "day_offset": 2,
                    "headline": "30s Try-On: One Dress, Zero Effort (S$59.90)",
                    "caption": "0-5s Hook: Tired of dresses that stick in SG humidity? | 5-18s Show Pink & Blue Cotton Blend fabric movement + S/M/L fit | 18-30s Style with sandals + tote, price S$59.90.",
                    "hashtags": ["#TikTokFashionSG", "#SingaporeBoutique", "#SummerDress"],
                    "cta": "Comment your size (S/M/L) or WhatsApp us to check availability!",
                    "views": 6420,
                    "likes": 510,
                    "comments": 42,
                    "shares": 58,
                    "saves": 145,
                    "inquiries": 29,
                },
                {
                    "product_id": products_seed[2]["id"],
                    "title": "温柔风缎面半裙日常灵感",
                    "theme": "韩系日常搭配灵感",
                    "platform": "小红书",
                    "language": "zh-CN",
                    "content_type": "note",
                    "objective": "branding",
                    "status": "draft",
                    "day_offset": 3,
                    "headline": "新加坡日常穿搭｜一条自带柔光感的缎面半裙✨",
                    "caption": "不需要太复杂的单品，简单的棉质短袖配一条香槟色垂坠半裙（Breeze Satin Midi Skirt, S$49.90），松紧腰头吃饱也不勒～下班直接去喝咖啡也很合适。",
                    "hashtags": ["#新加坡买手店", "#韩系日常穿搭", "#半身裙搭配"],
                    "cta": "想看香槟色还是黑色上身图？评论区扣 1 安排实拍！",
                    "views": 2190,
                    "likes": 184,
                    "comments": 21,
                    "shares": 17,
                    "saves": 93,
                    "inquiries": 11,
                },
                {
                    "product_id": products_seed[3]["id"],
                    "title": "周末人气基础款推荐",
                    "theme": "周末热卖单品推荐",
                    "platform": "Instagram",
                    "language": "bilingual",
                    "content_type": "post",
                    "objective": "sales",
                    "status": "scheduled",
                    "day_offset": 4,
                    "headline": "Weekend Staple: Everyday Ribbed Knit Top (S$35.90)",
                    "caption": "Back in high demand! Soft Combed Cotton ribbed top in Ivory, Mocha & Black (S$35.90). 周末出门不知道穿什么？方领显瘦百搭，配半裙或西装裤都刚刚好。",
                    "hashtags": ["#LunaFashionSG", "#WeekendOOTD", "#DailyBasics"],
                    "cta": "Tap WhatsApp link in bio to reserve yours before weekend rush!",
                    "views": 2760,
                    "likes": 205,
                    "comments": 16,
                    "shares": 12,
                    "saves": 49,
                    "inquiries": 15,
                },
            ]

            for item in weekly_posts:
                post_id = new_id()
                sched_dt = datetime.combine(monday + timedelta(days=item["day_offset"]), datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=10)
                is_done = item["status"] in ("approved", "published")
                self.execute(
                    conn,
                    """
                    INSERT INTO content_posts (
                        id, tenant_id, campaign_id, product_id, title, theme, platform,
                        language, content_type, objective, style_label, status,
                        scheduled_at, published_at, current_version, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        post_id,
                        tenant_id,
                        campaign_id,
                        item["product_id"],
                        item["title"],
                        item["theme"],
                        item["platform"],
                        item["language"],
                        item["content_type"],
                        item["objective"],
                        "自然优雅",
                        item["status"],
                        sched_dt.isoformat(),
                        sched_dt.isoformat() if is_done else None,
                        1,
                        ts,
                        ts,
                    ),
                )
                self.execute(
                    conn,
                    """
                    INSERT INTO content_versions (
                        id, tenant_id, post_id, headline, caption, hashtags,
                        call_to_action, script, version_number, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_id(),
                        tenant_id,
                        post_id,
                        item["headline"],
                        item["caption"],
                        json.dumps(item["hashtags"]),
                        item["cta"],
                        json.dumps({"duration": "30s", "notes": item["caption"]} if item["platform"] == "TikTok" else {}),
                        1,
                        ts,
                    ),
                )
                self.execute(
                    conn,
                    """
                    INSERT INTO post_metrics (
                        id, tenant_id, post_id, recorded_at, views, likes,
                        comments, shares, saves, inquiries, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_id(),
                        tenant_id,
                        post_id,
                        (monday + timedelta(days=item["day_offset"])).isoformat(),
                        item["views"],
                        item["likes"],
                        item["comments"],
                        item["shares"],
                        item["saves"],
                        item["inquiries"],
                        ts,
                    ),
                )
