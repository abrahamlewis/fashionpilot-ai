
-- ============================================================
-- FashionPilot AI
-- Google Cloud SQL PostgreSQL 15+
-- Database: fashionpilot
--
-- This version is adapted for standard PostgreSQL / Cloud SQL.
-- Supabase-specific auth.uid() and RLS policies are excluded.
-- Safe to re-run: CREATE TABLE / INDEX use IF NOT EXISTS.
-- ============================================================


-- ============================================================
-- 1. TENANTS: 商家
-- ============================================================

CREATE TABLE IF NOT EXISTS public.tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    slug TEXT UNIQUE NOT NULL,
    industry TEXT DEFAULT 'fashion_retail',
    timezone TEXT DEFAULT 'Asia/Singapore',
    created_at TIMESTAMPTZ DEFAULT NOW()
);


-- ============================================================
-- 2. USERS: 用户
-- ============================================================

CREATE TABLE IF NOT EXISTS public.users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT UNIQUE NOT NULL,
    display_name TEXT,
    password_hash TEXT,
    auth_provider TEXT DEFAULT 'local',
    external_uid TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);


-- ============================================================
-- 3. MEMBERSHIPS: 商家员工及权限
-- ============================================================

CREATE TABLE IF NOT EXISTS public.memberships (
    tenant_id UUID NOT NULL
        REFERENCES public.tenants(id) ON DELETE CASCADE,
    user_id UUID NOT NULL
        REFERENCES public.users(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'owner'
        CHECK (role IN ('owner', 'admin', 'editor', 'viewer')),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (tenant_id, user_id)
);


-- ============================================================
-- 4. BRAND PROFILES: 品牌档案 / AI 长期记忆
-- ============================================================

CREATE TABLE IF NOT EXISTS public.brand_profiles (
    tenant_id UUID PRIMARY KEY
        REFERENCES public.tenants(id) ON DELETE CASCADE,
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


-- ============================================================
-- 5. PRODUCTS: 商品
-- ============================================================

CREATE TABLE IF NOT EXISTS public.products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL
        REFERENCES public.tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    category TEXT DEFAULT 'Women''s Apparel',
    price NUMERIC(10, 2) NOT NULL DEFAULT 0,
    currency CHAR(3) DEFAULT 'SGD',
    material TEXT DEFAULT '',
    description TEXT DEFAULT '',
    product_features JSONB DEFAULT '[]'::jsonb,
    status TEXT NOT NULL DEFAULT 'new'
        CHECK (status IN ('new', 'hot', 'promo', 'archived', 'active')),
    image_url TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);


-- ============================================================
-- 6. PRODUCT VARIANTS: 商品颜色、尺码及库存
-- ============================================================

CREATE TABLE IF NOT EXISTS public.product_variants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL
        REFERENCES public.tenants(id) ON DELETE CASCADE,
    product_id UUID NOT NULL
        REFERENCES public.products(id) ON DELETE CASCADE,
    sku TEXT,
    color TEXT DEFAULT '',
    size TEXT DEFAULT '',
    stock_quantity INTEGER DEFAULT 0,
    UNIQUE (tenant_id, sku)
);


-- ============================================================
-- 7. ASSETS: 图片及文件
-- ============================================================

CREATE TABLE IF NOT EXISTS public.assets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL
        REFERENCES public.tenants(id) ON DELETE CASCADE,
    product_id UUID
        REFERENCES public.products(id) ON DELETE SET NULL,
    storage_path TEXT NOT NULL,
    asset_type TEXT NOT NULL DEFAULT 'product_image',
    rights_confirmed BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);


-- ============================================================
-- 8. CAMPAIGNS: 营销活动
-- ============================================================

CREATE TABLE IF NOT EXISTS public.campaigns (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL
        REFERENCES public.tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    objective TEXT NOT NULL DEFAULT 'new_arrival',
    start_date DATE,
    end_date DATE,
    status TEXT DEFAULT 'active'
        CHECK (status IN ('draft', 'active', 'completed', 'archived')),
    created_at TIMESTAMPTZ DEFAULT NOW()
);


-- ============================================================
-- 9. CONTENT POSTS: 营销内容主体
-- ============================================================

CREATE TABLE IF NOT EXISTS public.content_posts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL
        REFERENCES public.tenants(id) ON DELETE CASCADE,
    campaign_id UUID
        REFERENCES public.campaigns(id) ON DELETE SET NULL,
    product_id UUID
        REFERENCES public.products(id) ON DELETE SET NULL,
    title TEXT NOT NULL DEFAULT '',
    theme TEXT DEFAULT '',
    platform TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    content_type TEXT NOT NULL DEFAULT 'post',
    objective TEXT DEFAULT 'new_arrival',
    style_label TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'pending_review', 'approved', 'scheduled', 'published')),
    scheduled_at TIMESTAMPTZ,
    published_at TIMESTAMPTZ,
    published_url TEXT DEFAULT '',
    current_version INTEGER DEFAULT 1,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);


-- ============================================================
-- 10. CONTENT VERSIONS: 文案及历史版本
-- ============================================================

CREATE TABLE IF NOT EXISTS public.content_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL
        REFERENCES public.tenants(id) ON DELETE CASCADE,
    post_id UUID NOT NULL
        REFERENCES public.content_posts(id) ON DELETE CASCADE,
    headline TEXT DEFAULT '',
    caption TEXT NOT NULL DEFAULT '',
    hashtags JSONB DEFAULT '[]'::jsonb,
    call_to_action TEXT DEFAULT '',
    script JSONB DEFAULT '{}'::jsonb,
    version_number INTEGER NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (post_id, version_number)
);


-- ============================================================
-- 11. AI JOBS: AI 调用记录及成本追踪
-- ============================================================

CREATE TABLE IF NOT EXISTS public.ai_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL
        REFERENCES public.tenants(id) ON DELETE CASCADE,
    job_type TEXT NOT NULL,
    model TEXT DEFAULT 'gemini-2.5-flash',
    prompt_version TEXT DEFAULT 'v1.0',
    status TEXT DEFAULT 'completed',
    input JSONB DEFAULT '{}'::jsonb,
    output JSONB DEFAULT '{}'::jsonb,
    error_message TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW()
);


-- ============================================================
-- 12. POST METRICS: 内容发布表现及分析
-- ============================================================

CREATE TABLE IF NOT EXISTS public.post_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL
        REFERENCES public.tenants(id) ON DELETE CASCADE,
    post_id UUID NOT NULL
        REFERENCES public.content_posts(id) ON DELETE CASCADE,
    recorded_at DATE NOT NULL DEFAULT CURRENT_DATE,
    views INTEGER DEFAULT 0,
    likes INTEGER DEFAULT 0,
    comments INTEGER DEFAULT 0,
    shares INTEGER DEFAULT 0,
    saves INTEGER DEFAULT 0,
    inquiries INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW()
);


-- ============================================================
-- 13. PERFORMANCE INDEXES: 性能索引
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_memberships_user
    ON public.memberships(user_id);

CREATE INDEX IF NOT EXISTS idx_products_tenant
    ON public.products(tenant_id);

CREATE INDEX IF NOT EXISTS idx_variants_product
    ON public.product_variants(product_id);

CREATE INDEX IF NOT EXISTS idx_assets_tenant_product
    ON public.assets(tenant_id, product_id);

CREATE INDEX IF NOT EXISTS idx_campaigns_tenant
    ON public.campaigns(tenant_id);

CREATE INDEX IF NOT EXISTS idx_posts_tenant_status
    ON public.content_posts(tenant_id, status);

CREATE INDEX IF NOT EXISTS idx_posts_tenant_scheduled
    ON public.content_posts(tenant_id, scheduled_at);

CREATE INDEX IF NOT EXISTS idx_versions_post
    ON public.content_versions(post_id, version_number DESC);

CREATE INDEX IF NOT EXISTS idx_ai_jobs_tenant
    ON public.ai_jobs(tenant_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_metrics_tenant_post
    ON public.post_metrics(tenant_id, post_id);


-- ============================================================
-- 14. CLOUD SQL CONFIGURATION
-- Disable any previously enabled Supabase-specific RLS.
-- Application-level authorization must enforce tenant isolation.
-- ============================================================

ALTER TABLE public.tenants DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.users DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.memberships DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.brand_profiles DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.products DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.product_variants DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.assets DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.campaigns DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.content_posts DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.content_versions DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.ai_jobs DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.post_metrics DISABLE ROW LEVEL SECURITY;


-- ============================================================
-- 15. VERIFICATION: 检查创建结果
-- ============================================================

SELECT
    table_name,
    'CREATED' AS status
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_type = 'BASE TABLE'
ORDER BY table_name;
