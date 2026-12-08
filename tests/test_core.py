"""Zero-dependency unit tests for FashionPilot AI core logic."""

import asyncio
import ast
from datetime import datetime, timezone
from decimal import Decimal
import os
import tempfile
import unittest
from unittest.mock import patch
import uuid

from app.ai_provider import AIProvider, build_generation_prompt
from app.analytics import build_analytics_report
from app.config import Settings, resolve_database_config
from app.db import Database, normalize_row
from app.security import create_session_token, hash_password, verify_password, verify_session_token


def make_test_settings(sqlite_path: str) -> Settings:
    return Settings(
        app_name="FashionPilot AI Test",
        environment="test",
        port=8080,
        auth_secret="test-secret-key-1234567890",
        session_ttl_seconds=3600,
        cookie_secure=False,
        database_url="",
        sqlite_path=sqlite_path,
        auth_mode="local",
        supabase_url="",
        supabase_anon_key="",
        supabase_storage_bucket="product-assets",
        gemini_api_key="",
        gemini_model="gemini-2.5-flash",
        upload_dir=tempfile.gettempdir(),
    )


class SecurityTests(unittest.TestCase):
    def test_password_hashing_and_verification(self) -> None:
        encoded = hash_password("mySecurePass99")
        self.assertTrue(encoded.startswith("pbkdf2_sha256$"))
        self.assertTrue(verify_password("mySecurePass99", encoded))
        self.assertFalse(verify_password("wrongPass", encoded))

    def test_session_token_roundtrip_and_tamper_detection(self) -> None:
        secret = "super-secret-signing-key"
        token = create_session_token(
            user_id="u1", tenant_id="t1", email="shop@example.com", role="owner", secret=secret, ttl_seconds=60
        )
        payload = verify_session_token(token, secret)
        self.assertIsNotNone(payload)
        assert payload is not None
        self.assertEqual(payload.user_id, "u1")
        self.assertEqual(payload.tenant_id, "t1")

        # Tampered token must fail verification
        body, sig = token.split(".", 1)
        tampered = f"{body}x.{sig}"
        self.assertIsNone(verify_session_token(tampered, secret))
        self.assertIsNone(verify_session_token(token, "wrong-secret"))


class DatabaseAndSeedTests(unittest.TestCase):
    def test_schema_init_and_idempotent_demo_seed(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            db = Database(make_test_settings(db_path))
            db.init_schema()
            db.ensure_demo_seed()
            db.ensure_demo_seed()  # Idempotent

            with db.connection() as conn:
                tenants = db.fetch_all(conn, "SELECT * FROM tenants")
                products = db.fetch_all(conn, "SELECT * FROM products")
                posts = db.fetch_all(conn, "SELECT * FROM content_posts")
                metrics = db.fetch_all(conn, "SELECT * FROM post_metrics")

            self.assertEqual(len(tenants), 1)
            self.assertEqual(tenants[0]["name"], "Luna Fashion")
            self.assertEqual(len(products), 4)
            self.assertEqual(len(posts), 5)
            self.assertEqual(len(metrics), 5)

    def test_normalize_row_converts_postgres_types(self) -> None:
        uid = uuid.uuid4()
        now = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
        row = normalize_row(
            {
                "id": uid,
                "price": Decimal("59.90"),
                "created_at": now,
                "name": "Floral Dress",
            }
        )
        self.assertEqual(row["id"], str(uid))
        self.assertEqual(row["price"], 59.9)
        self.assertEqual(row["created_at"], now.isoformat())
        self.assertEqual(row["name"], "Floral Dress")

    def test_session_token_accepts_uuid_objects(self) -> None:
        uid = uuid.uuid4()
        tid = uuid.uuid4()
        token = create_session_token(
            user_id=uid,  # type: ignore[arg-type]
            tenant_id=tid,  # type: ignore[arg-type]
            email="shop@example.com",
            role="owner",
            secret="test-secret",
        )
        payload = verify_session_token(token, "test-secret")
        self.assertIsNotNone(payload)
        assert payload is not None
        self.assertEqual(payload.user_id, str(uid))
        self.assertEqual(payload.tenant_id, str(tid))

    def test_resolve_database_config_variants(self) -> None:
        with patch.dict(
            os.environ,
            {"DATABASE_URL": '"postgresql+psycopg://u:p@db.example.com:6543/postgres"'},
            clear=True,
        ):
            url, source, _ = resolve_database_config("/nonexistent-cloudsql-dir")
            self.assertEqual(url, "postgresql://u:p@db.example.com:6543/postgres")
            self.assertEqual(source, "DATABASE_URL")

        with patch.dict(
            os.environ,
            {
                "CLOUD_SQL_CONNECTION_NAME": "proj:asia-southeast1:fp-db",
                "DB_USER": "postgres",
                "DB_PASSWORD": "p@ss/word",
                "DB_NAME": "fashionpilot",
            },
            clear=True,
        ):
            url, source, _ = resolve_database_config("/nonexistent-cloudsql-dir")
            self.assertEqual(
                url,
                "postgresql://postgres:p%40ss%2Fword@/fashionpilot?host=/cloudsql/proj:asia-southeast1:fp-db",
            )
            self.assertEqual(source, "CLOUD_SQL_VARS")

    def test_main_query_posts_has_no_bogus_self_param(self) -> None:
        main_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app", "main.py")
        with open(main_path, "r", encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=main_path)
        query_posts_funcs = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == "_query_posts"
        ]
        self.assertEqual(len(query_posts_funcs), 1)
        arg_names = [a.arg for a in query_posts_funcs[0].args.args]
        self.assertEqual(arg_names, ["conn", "tenant_id"])


class AIProviderAndAnalyticsTests(unittest.TestCase):
    def test_prompt_contains_brand_and_strict_rules(self) -> None:
        prompt = build_generation_prompt(
            brand={"brand_name": "Luna Fashion", "location": "Singapore", "brand_tone": "优雅自然"},
            product={"name": "Summer Floral Dress", "category": "Women's Dress", "price": 59.9, "currency": "SGD", "material": "Cotton Blend", "product_features": ["轻盈舒适"]},
            variants=[{"color": "Pink", "size": "M"}],
            platform="Instagram",
            language="en",
            objective="new_arrival",
            style="自然优雅",
        )
        self.assertIn("Luna Fashion", prompt)
        self.assertIn("Summer Floral Dress", prompt)
        self.assertIn("Cotton Blend", prompt)
        self.assertIn("不得虚构商品材质", prompt)

    def test_fallback_returns_three_distinct_versions(self) -> None:
        ai = AIProvider(make_test_settings(":memory:"))
        res = asyncio.run(
            ai.generate_content_versions(
                brand={"brand_name": "Mia Boutique", "location": "Singapore"},
                product={"name": "Linen Midi Dress", "price": 68.0, "currency": "SGD", "material": "Linen", "product_features": ["透气"]},
                variants=[{"color": "Ivory", "size": "S"}],
                platform="小红书",
                language="zh-CN",
                objective="new_arrival",
                style="亲切日常",
            )
        )
        self.assertEqual(res["provider"], "smart_template_fallback")
        self.assertEqual(len(res["versions"]), 3)
        self.assertTrue(all(v.get("caption") and v.get("headline") for v in res["versions"]))

    def test_analytics_report_insights(self) -> None:
        rows = [
            {"platform": "Instagram", "content_type": "post", "product_category": "Women's Dress", "views": 1000, "likes": 100, "comments": 10, "shares": 5, "saves": 25, "inquiries": 5},
            {"platform": "TikTok", "content_type": "video_script", "product_category": "Women's Dress", "views": 2000, "likes": 200, "comments": 20, "shares": 10, "saves": 50, "inquiries": 15},
        ]
        report = build_analytics_report(rows)
        self.assertEqual(report["totals"]["views"], 3000)
        self.assertEqual(report["totals"]["inquiries"], 20)
        self.assertEqual(report["by_platform"][0]["platform"], "TikTok")
        self.assertTrue(len(report["insights"]) >= 2)


if __name__ == "__main__":
    unittest.main()
