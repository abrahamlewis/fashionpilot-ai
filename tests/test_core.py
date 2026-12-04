"""Zero-dependency unit tests for FashionPilot AI core logic."""

import asyncio
import os
import tempfile
import unittest

from app.ai_provider import AIProvider, build_generation_prompt
from app.analytics import build_analytics_report
from app.config import Settings
from app.db import Database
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
