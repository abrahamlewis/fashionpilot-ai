# FashionPilot AI — 商家经营助手（Cloud Run + Supabase / Cloud SQL）

基于多租户 PostgreSQL 架构的服装商家 AI 经营工作台，支持网页注册/登录、7 大核心经营页面、Gemini AI 内容创作与一周营销计划。

## 包含页面
1. **首页 Dashboard**：本周进度、待审核/待发布、商品数、本月内容量与「+ AI 创建营销内容」入口。
2. **商品素材库 Products**：商品卡片、颜色尺码变体、真实材质记录、图片上传与 AI 识图填表。
3. **AI 内容创作中心 Content Studio**：自动融合品牌档案与商品资料，一次生成 3 个不同风格版本（含 TikTok 30s 脚本）。
4. **AI 一周营销计划 Weekly Plan**：一键生成周一至周五排期，支持审核批准与标记已发布。
5. **品牌设置 Brand Profile**：AI 长期记忆（目标客户、品牌风格、语言、内容禁区）。
6. **内容管理 Content Library**：多维度筛选历史内容与版本历史回滚。
7. **数据分析 Analytics**：手动记录曝光/点赞/询盘数据，自动生成经营洞察报告。

## Google Cloud Run + Supabase 部署步骤（无需本地安装 Docker）

1. **创建 Supabase 免费数据库**：
   - 前往 Supabase 新建项目（地区选 Singapore `ap-southeast-1`）。
   - 在 Supabase **SQL Editor** 中执行 [`sql/schema.sql`](sql/schema.sql)。
   - 在 **Connect → Connection String (Transaction pooler, 端口 6543)** 复制 `DATABASE_URL`。
2. **上传代码到 Google Cloud Shell（浏览器里直接运行，不占用本地电脑）**：
   - 打开 Google Cloud Console 右上角 **Activate Cloud Shell**。
   - 上传本项目文件夹或从 Git 克隆后进入目录：
     ```bash
     export GCP_PROJECT_ID="你的项目ID"
     export AUTH_SECRET="$(openssl rand -hex 32)"
     export DATABASE_URL="你的Supabase连接串"
     export GEMINI_API_KEY="你的Gemini密钥"   # 可选，不填也能先预览运行
     chmod +x deploy-cloudrun.sh
     ./deploy-cloudrun.sh
     ```
3. 部署完成后 Cloud Run 会返回一个 `https://fashionpilot-ai-xxxx.a.run.app` 公网 HTTPS 地址，打开即可直接注册新店铺或一键体验 `Luna Fashion` 演示店铺！
