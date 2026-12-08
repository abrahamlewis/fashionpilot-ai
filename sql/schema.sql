-- FashionPilot AI — Multi-tenant PostgreSQL / Supabase Schema
-- Compatible with both Supabase PostgreSQL and Google Cloud SQL (PostgreSQL 15+)

DO $$
BEGIN
    CREATE EXTENSION IF NOT EXISTS pgcrypto;
EXCEPTION
    WHEN insufficient_privilege OR undefined_file THEN
        -- PostgreSQL 13+ provides built-in gen_random_uuid() without pgcrypto
        NULL;
END $$;

-- 1. 商家 (Tenants)
CREATE TABLE IF NOT EXISTS tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    slug TEXT UNIQUE NOT NULL,
    industry TEXT DEFAULT 'fashion_retail',
    timezone TEXT DEFAULT 'Asia/Singapore',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. 用户 (Users)
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT UNIQUE NOT NULL,
    display_name TEXT,
    password_hash TEXT,
    auth_provider TEXT DEFAULT 'local',
    external_uid TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 3. 商家员工和权限 (Memberships)
CREATE TABLE IF NOT EXISTS memberships (
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'owner' CHECK (role IN ('owner', 'admin', 'editor', 'viewer')),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (tenant_id, user_id)
);

-- 4. 品牌档案 (Brand Profiles - AI Long-term Memory)
CREATE TABLE IF NOT EXISTS brand_profiles (
    tenant_id UUID PRIMARY KEY REFERENCES tenants(id) ON DELETE CASCADE,
    brand_name TEXT NOT NULL,
    location TEXT DEFAULT 'Singapore',
    description TEXT DEFAULT '',
    target_audience TEXT DEFAULT '',
    main_products TEXT DEFAULT '',
    brand_tone TEXT DEFAULT '',
    languages JSONB DEFAULT '["en","zh-CN"]'::jsonb,
    social_channels JSONB DEFAULT '{}'::jsonb,
    content_preferences JSONB DEFAULT '[]'::jsonb,
    hashtag_rules JSONB DEFAULT '[]'::jsonb,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 5. 商品 (Products)
CREATE TABLE IF NOT EXISTS products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    category TEXT DEFAULT 'Women''s Apparel',
    price NUMERIC(10, 2) NOT NULL DEFAULT 0,
    currency CHAR(3) DEFAULT 'SGD',
    material TEXT DEFAULT '',
    description TEXT DEFAULT '',
    product_features JSONB DEFAULT '[]'::jsonb,
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'hot', 'promo', 'archived', 'active')),
    image_url TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 6. 商品颜色和尺码变体 (Product Variants)
CREATE TABLE IF NOT EXISTS product_variants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    sku TEXT,
    color TEXT DEFAULT '',
    size TEXT DEFAULT '',
    stock_quantity INTEGER DEFAULT 0,
    UNIQUE (tenant_id, sku)
);

-- 7. 图片和文件 (Assets)
CREATE TABLE IF NOT EXISTS assets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    product_id UUID REFERENCES products(id) ON DELETE SET NULL,
    storage_path TEXT NOT NULL,
    asset_type TEXT NOT NULL DEFAULT 'product_image',
    rights_confirmed BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 8. 营销活动 (Campaigns)
CREATE TABLE IF NOT EXISTS campaigns (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    objective TEXT NOT NULL DEFAULT 'new_arrival',
    start_date DATE,
    end_date DATE,
    status TEXT DEFAULT 'active' CHECK (status IN ('draft', 'active', 'completed', 'archived')),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 9. 内容主体 (Content Posts)
CREATE TABLE IF NOT EXISTS content_posts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    campaign_id UUID REFERENCES campaigns(id) ON DELETE SET NULL,
    product_id UUID REFERENCES products(id) ON DELETE SET NULL,
    title TEXT NOT NULL DEFAULT '',
    theme TEXT DEFAULT '',
    platform TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    content_type TEXT NOT NULL DEFAULT 'post',
    objective TEXT DEFAULT 'new_arrival',
    style_label TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'pending_review', 'approved', 'scheduled', 'published')),
    scheduled_at TIMESTAMPTZ,
    published_at TIMESTAMPTZ,
    published_url TEXT DEFAULT '',
    current_version INTEGER DEFAULT 1,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 10. 文案和历史版本 (Content Versions)
CREATE TABLE IF NOT EXISTS content_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    post_id UUID NOT NULL REFERENCES content_posts(id) ON DELETE CASCADE,
    headline TEXT DEFAULT '',
    caption TEXT NOT NULL DEFAULT '',
    hashtags JSONB DEFAULT '[]'::jsonb,
    call_to_action TEXT DEFAULT '',
    script JSONB DEFAULT '{}'::jsonb,
    version_number INTEGER NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (post_id, version_number)
);

-- 11. AI 调用记录 (AI Jobs - Audit & Cost Tracking)
CREATE TABLE IF NOT EXISTS ai_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    job_type TEXT NOT NULL,
    model TEXT DEFAULT 'gemini-2.5-flash',
    prompt_version TEXT DEFAULT 'v1.0',
    status TEXT DEFAULT 'completed',
    input JSONB DEFAULT '{}'::jsonb,
    output JSONB DEFAULT '{}'::jsonb,
    error_message TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 12. 发布后的表现 (Post Metrics)
CREATE TABLE IF NOT EXISTS post_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    post_id UUID NOT NULL REFERENCES content_posts(id) ON DELETE CASCADE,
    recorded_at DATE NOT NULL DEFAULT CURRENT_DATE,
    views INTEGER DEFAULT 0,
    likes INTEGER DEFAULT 0,
    comments INTEGER DEFAULT 0,
    shares INTEGER DEFAULT 0,
    saves INTEGER DEFAULT 0,
    inquiries INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Performance Indexes
CREATE INDEX IF NOT EXISTS idx_memberships_user ON memberships(user_id);
CREATE INDEX IF NOT EXISTS idx_products_tenant ON products(tenant_id);
CREATE INDEX IF NOT EXISTS idx_variants_product ON product_variants(product_id);
CREATE INDEX IF NOT EXISTS idx_assets_tenant_product ON assets(tenant_id, product_id);
CREATE INDEX IF NOT EXISTS idx_campaigns_tenant ON campaigns(tenant_id);
CREATE INDEX IF NOT EXISTS idx_posts_tenant_status ON content_posts(tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_posts_tenant_scheduled ON content_posts(tenant_id, scheduled_at);
CREATE INDEX IF NOT EXISTS idx_versions_post ON content_versions(post_id, version_number DESC);
CREATE INDEX IF NOT EXISTS idx_ai_jobs_tenant ON ai_jobs(tenant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_metrics_tenant_post ON post_metrics(tenant_id, post_id);

-- Row-Level Security (RLS) setup for Supabase
DO $$
BEGIN
    ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
    ALTER TABLE memberships ENABLE ROW LEVEL SECURITY;
    ALTER TABLE brand_profiles ENABLE ROW LEVEL SECURITY;
    ALTER TABLE products ENABLE ROW LEVEL SECURITY;
    ALTER TABLE product_variants ENABLE ROW LEVEL SECURITY;
    ALTER TABLE assets ENABLE ROW LEVEL SECURITY;
    ALTER TABLE campaigns ENABLE ROW LEVEL SECURITY;
    ALTER TABLE content_posts ENABLE ROW LEVEL SECURITY;
    ALTER TABLE content_versions ENABLE ROW LEVEL SECURITY;
    ALTER TABLE ai_jobs ENABLE ROW LEVEL SECURITY;
    ALTER TABLE post_metrics ENABLE ROW LEVEL SECURITY;
EXCEPTION
    WHEN insufficient_privilege THEN
        NULL;
END $$;

-- Note: When connecting from Cloud Run backend with the Supabase Postgres connection string
-- (postgres role / service role) or Cloud SQL owner, backend enforces tenant_id in every query.
-- For direct Supabase client-side JWT access (if ever enabled), policies below isolate by membership:
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE tablename = 'products' AND policyname = 'tenant_isolation_products'
    ) THEN
        CREATE POLICY tenant_isolation_products ON products
            USING (
                tenant_id IN (
                    SELECT m.tenant_id FROM memberships m
                    JOIN users u ON u.id = m.user_id
                    WHERE u.external_uid = auth.uid()::text
                )
            );
    END IF;
EXCEPTION
    WHEN undefined_function THEN
        -- Running on standard PostgreSQL / Cloud SQL without Supabase auth.uid()
        NULL;
END $$;
