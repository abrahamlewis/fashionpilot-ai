"""AIProvider abstraction: Gemini API integration with strict prompt rules and smart fallback."""

from __future__ import annotations

import base64
import json
import re
from typing import Any

from .config import Settings


PROMPT_VERSION = "v1.2"

OBJECTIVE_LABELS = {
    "new_arrival": "新品上市（强调新品亮点与实穿卖点）",
    "engagement": "增加互动（穿搭建议、搭配提问引导评论）",
    "sales": "促进销售（购买引导与清晰行动号召，不编造虚构折扣）",
    "branding": "品牌建设（店铺风格故事、审美理念介绍）",
    "clearance": "清理库存（仅基于已有商品组合搭配推荐）",
}


def build_generation_prompt(
    *,
    brand: dict[str, Any],
    product: dict[str, Any] | None,
    variants: list[dict[str, Any]],
    platform: str,
    language: str,
    objective: str,
    style: str,
    extra_notes: str = "",
) -> str:
    """Build a structured, anti-hallucination prompt combining Brand Profile + Product Facts."""
    colors = sorted({v["color"] for v in variants if v.get("color")})
    sizes = sorted({v["size"] for v in variants if v.get("size")})
    features = product.get("product_features", []) if product else []
    product_block = (
        f"""商品名称：{product.get('name')}
类别：{product.get('category')}
售价：{product.get('currency', 'SGD')} {float(product.get('price', 0)):.2f}
材质：{product.get('material') or '未填写（严禁猜测或编造）'}
颜色：{', '.join(colors) if colors else '以店铺实物为准'}
尺码：{', '.join(sizes) if sizes else '以店铺实物为准'}
商品特点：{', '.join(features) if features else product.get('description', '日常实穿')}
补充描述：{product.get('description', '')}"""
        if product
        else f"主题商品：店主临时上传图片或店铺通用上新主题（补充说明：{extra_notes or '无'}）"
    )

    prefs = brand.get("content_preferences") or ["自然口语", "不要过度夸张", "不要强制推销"]
    if isinstance(prefs, str):
        prefs = [prefs]

    return f"""你是{brand.get('location', 'Singapore')}时尚零售行业的专业社交媒体营销编辑。
你的任务是为服装店生成高质量、可直接发布的社交媒体内容。

【品牌档案（长期记忆）】
- 店铺名称：{brand.get('brand_name', '时尚女装店')}
- 所在地区：{brand.get('location', 'Singapore')}
- 目标客户：{brand.get('target_audience', '25-40岁女性')}
- 主要商品：{brand.get('main_products', '女装日常穿搭')}
- 品牌风格：{brand.get('brand_tone', '年轻、时尚、优雅、亲切')}
- 常用语言：{brand.get('languages', ['en', 'zh-CN'])}
- 偏好要求：{', '.join(prefs)}

【商品真实资料】
{product_block}

【本次创作要求】
- 目标平台：{platform}
- 输出语言：{language}（如为 bilingual 请在同一版本内自然结合英文与简体中文）
- 营销目标：{OBJECTIVE_LABELS.get(objective, objective)}
- 期望内容风格：{style}
- 店主补充要求：{extra_notes or '无'}

【严格规则（必须 100% 遵守）】
- 不得虚构商品材质（例如未写真丝/羊绒就绝对不能写）。
- 不得虚构库存数量或制造虚假饥饿营销。
- 不得擅自编造折扣、满减或赠品。
- 不得编造虚假客户评价。
- 缺少的信息直接省略，不要自行补充。
- 必须一次提供 3 个明显不同切入角度/风格的版本，供老板挑选。

【输出格式】
严格输出合法 JSON（不要包含 Markdown 代码块之外的多余文字）：
{{
  "versions": [
    {{
      "version_label": "风格名称（例如：优雅日常风 / 实用穿搭干货 / 轻快种草风）",
      "headline": "吸睛标题",
      "caption": "完整正文文案（若目标平台为 TikTok，请写出分镜时间轴：0-5s Hook / 5-20s 展示 / 20-30s CTA）",
      "hashtags": ["#tag1", "#tag2", "#tag3"],
      "call_to_action": "清晰的购买咨询或互动 CTA",
      "tiktok_script": {{
        "hook_0_5s": "开场画面与台词",
        "body_5_20s": "核心卖点与材质/版型展示",
        "cta_20_30s": "结尾引导咨询"
      }},
      "fact_check_note": "一句话说明本次文案严格遵循了哪些真实商品参数"
    }}
  ]
}}"""


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


class AIProvider:
    """Modular AI provider wrapping Gemini API with structured fallback."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def is_live_gemini(self) -> bool:
        return bool(self.settings.gemini_api_key)

    async def _call_gemini(self, parts: list[dict[str, Any]]) -> str:
        import httpx

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.settings.gemini_model}:generateContent?key={self.settings.gemini_api_key}"
        )
        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "temperature": 0.75,
                "responseMimeType": "application/json",
            },
        }
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code >= 400:
                raise RuntimeError(f"Gemini API error ({resp.status_code}): {resp.text[:300]}")
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                raise RuntimeError("Gemini API returned no candidates")
            text_parts = candidates[0].get("content", {}).get("parts", [])
            return "".join(p.get("text", "") for p in text_parts)

    async def generate_content_versions(
        self,
        *,
        brand: dict[str, Any],
        product: dict[str, Any] | None,
        variants: list[dict[str, Any]],
        platform: str,
        language: str,
        objective: str,
        style: str,
        extra_notes: str = "",
        image_bytes: bytes | None = None,
        image_mime: str | None = None,
    ) -> dict[str, Any]:
        prompt = build_generation_prompt(
            brand=brand,
            product=product,
            variants=variants,
            platform=platform,
            language=language,
            objective=objective,
            style=style,
            extra_notes=extra_notes,
        )

        if self.is_live_gemini:
            parts: list[dict[str, Any]] = [{"text": prompt}]
            if image_bytes and image_mime:
                parts.append(
                    {
                        "inline_data": {
                            "mime_type": image_mime,
                            "data": base64.b64encode(image_bytes).decode("ascii"),
                        }
                    }
                )
            raw_text = await self._call_gemini(parts)
            parsed = _extract_json_object(raw_text)
            versions = parsed.get("versions") or []
            if not versions:
                raise RuntimeError("Gemini response missing versions array")
            return {
                "provider": "gemini",
                "model": self.settings.gemini_model,
                "prompt_version": PROMPT_VERSION,
                "versions": versions[:3],
            }

        # Structured local fallback when GEMINI_API_KEY is not configured yet
        return {
            "provider": "smart_template_fallback",
            "model": "preview-template-engine",
            "prompt_version": PROMPT_VERSION,
            "versions": self._fallback_versions(
                brand=brand,
                product=product,
                variants=variants,
                platform=platform,
                language=language,
                objective=objective,
                style=style,
                extra_notes=extra_notes,
            ),
        }

    async def analyze_product_image(self, image_bytes: bytes, mime_type: str, filename: str) -> dict[str, Any]:
        """Extract conservative product attributes from an uploaded photo without fabricating specs."""
        if self.is_live_gemini:
            prompt = """分析这张服装商品照片，提取客观可见的穿搭资料。
不要编造价格或成分（看不出具体材质时返回空字符串）。
严格返回 JSON：
{
  "suggested_name": "简短英文或中文商品名",
  "category": "Women's Dress / Tops / Skirts / Outerwear / Accessories",
  "colors": ["可见颜色"],
  "features": ["可见设计特点1", "可见设计特点2", "适合场景"],
  "description": "客观简洁的商品描述"
}"""
            parts = [
                {"text": prompt},
                {
                    "inline_data": {
                        "mime_type": mime_type,
                        "data": base64.b64encode(image_bytes).decode("ascii"),
                    }
                },
            ]
            raw = await self._call_gemini(parts)
            data = _extract_json_object(raw)
            data["provider"] = "gemini"
            return data

        clean_name = re.sub(r"[_-]+", " ", filename.rsplit(".", 1)[0]).strip().title() or "New Season Piece"
        return {
            "provider": "smart_template_fallback",
            "suggested_name": clean_name,
            "category": "Women's Dress",
            "colors": ["Natural Tone"],
            "features": ["日常实穿版型", "易搭配基础鞋包"],
            "description": "已保存图片素材。配置 GEMINI_API_KEY 后将自动识别服装款式与视觉细节。",
        }

    def _fallback_versions(
        self,
        *,
        brand: dict[str, Any],
        product: dict[str, Any] | None,
        variants: list[dict[str, Any]],
        platform: str,
        language: str,
        objective: str,
        style: str,
        extra_notes: str,
    ) -> list[dict[str, Any]]:
        store = brand.get("brand_name", "Luna Fashion")
        location = brand.get("location", "Singapore")
        p_name = product.get("name", "New Boutique Pick") if product else (extra_notes or "精选新品")
        price_str = (
            f"{product.get('currency', 'SGD')} {float(product.get('price', 0)):.2f}"
            if product and product.get("price")
            else ""
        )
        material = product.get("material", "") if product else ""
        colors = sorted({v["color"] for v in variants if v.get("color")})
        sizes = sorted({v["size"] for v in variants if v.get("size")})
        features = product.get("product_features", []) if product else []

        color_txt = f" ({'/'.join(colors)})" if colors else ""
        size_txt = f" Sizes: {'/'.join(sizes)}." if sizes else ""
        mat_txt = f" Crafted in {material}." if material else ""
        mat_zh = f"，采用{material}材质" if material else ""
        feat_zh = "、".join(features[:3]) if features else "日常好穿百搭"
        feat_en = ", ".join(features[:3]) if features else "easy everyday wear"

        is_zh = language in ("zh-CN", "zh", "中文", "简体中文")
        is_bi = language in ("bilingual", "中英双语")
        tag_base = re.sub(r"[^A-Za-z0-9]", "", store) or "FashionPilot"

        if is_zh:
            v1 = {
                "version_label": f"版本 A · {style or '自然优雅'}风格",
                "headline": f"{store} 上新｜{p_name}，把轻松感穿在身上",
                "caption": (
                    f"新到的 {p_name}{color_txt}{' ' + price_str if price_str else ''}{mat_zh}。"
                    f"这件最让人喜欢的是{feat_zh}，在{location}的天气里从白天通勤穿到傍晚聚会都很舒服。"
                    f"{' 尺码提供 ' + '/'.join(sizes) + '。' if sizes else ''}"
                    f"{'（备注：' + extra_notes + '）' if extra_notes else ''}"
                ),
                "hashtags": [f"#{tag_base}", "#新加坡穿搭", "#日常女装"],
                "call_to_action": "想看更多实拍细节或预留尺码，欢迎直接私信或 WhatsApp 联系我们。",
                "tiktok_script": {
                    "hook_0_5s": f"在{location}出门总觉得穿得太闷？看看这件 {p_name}",
                    "body_5_20s": f"近距离看细节：{feat_zh}{'，' + price_str if price_str else ''}",
                    "cta_20_30s": "评论区留下你的尺码，或者点击主页链接私信留货！",
                },
                "fact_check_note": f"严格基于档案：{p_name} / {price_str or '未设价'} / 材质：{material or '未指定'}。",
            }
            v2 = {
                "version_label": "版本 B · 穿搭建议互动风",
                "headline": f"一衣两穿怎么搭？今天主角是 {p_name}",
                "caption": (
                    f"很多女生来店里试穿 {p_name} 都会问怎么搭更显瘦：\n"
                    f"1️⃣ 通勤穿：外搭轻薄针织或西装外套，利落不累赘；\n"
                    f"2️⃣ 周末穿：配平底凉鞋和小挎包，刚好体现{feat_zh}。\n"
                    f"售价 {price_str or '欢迎询价'}，你会更喜欢哪种穿法？"
                ),
                "hashtags": [f"#{tag_base}", "#一衣多穿", "#OOTD灵感"],
                "call_to_action": "评论告诉我你平时偏好上班穿还是周末约会穿，我帮你推荐搭配单品！",
                "tiktok_script": {
                    "hook_0_5s": f"1 件 {p_name}，教你 2 套不费力的日常搭配",
                    "body_5_20s": "Look 1 通勤利落风 -> Look 2 周末松弛感，镜头展示版型垂感",
                    "cta_20_30s": "你投 Look 1 还是 Look 2？评论区告诉我！",
                },
                "fact_check_note": "无虚构折扣、无虚构库存，所有搭配均围绕真实款式特点。",
            }
            v3 = {
                "version_label": "版本 C · 清晰直给种草风",
                "headline": f"[{platform} 精选] {p_name} · 实穿参数一览",
                "caption": (
                    f"✨ 单品：{p_name}{color_txt}\n"
                    f"✨ 亮点：{feat_zh}{mat_zh}\n"
                    f"{'✨ 尺码：' + '/'.join(sizes) + chr(10) if sizes else ''}"
                    f"{'✨ 售价：' + price_str + chr(10) if price_str else ''}"
                    f"适合 {brand.get('target_audience', '都市日常女性')}，无需复杂打理也能穿出好气质。"
                ),
                "hashtags": [f"#{tag_base}", "#本周新品", "#质感穿搭"],
                "call_to_action": "截图保存发送给我们即可咨询现货尺码与试穿预约。",
                "tiktok_script": {
                    "hook_0_5s": "3 秒看懂为什么这件单品回头率这么高",
                    "body_5_20s": f"上身效果 + 颜色选择{'（' + '/'.join(colors) + '）' if colors else ''} + 价格标签",
                    "cta_20_30s": "点击主页联系方式即可查询你想要的尺码！",
                },
                "fact_check_note": "仅列出数据库内已登记的颜色、尺码与售价信息。",
            }
            return [v1, v2, v3]

        # English or Bilingual
        bi_line = f"\n\n中文简评：{p_name} 主打{feat_zh}，日常实穿好搭配。" if is_bi else ""
        return [
            {
                "version_label": f"Version A · {style or 'Effortless Chic'}",
                "headline": f"Meet Your New Go-To: {p_name}",
                "caption": (
                    f"Fresh at {store}: {p_name}{color_txt}"
                    f"{' (' + price_str + ')' if price_str else ''}.{mat_txt} "
                    f"Designed for {location} days with {feat_en}.{size_txt}{bi_line}"
                ),
                "hashtags": [f"#{tag_base}", "#SGStyle", "#OOTDSingapore"],
                "call_to_action": "DM us or message us on WhatsApp to reserve your size.",
                "tiktok_script": {
                    "hook_0_5s": f"Need an easy outfit for {location} weather? Try {p_name}.",
                    "body_5_20s": f"Show movement, colors ({'/'.join(colors) or 'in-store'}), and key traits: {feat_en}.",
                    "cta_20_30s": "DM or WhatsApp us to check your size today!",
                },
                "fact_check_note": f"Grounded strictly in {p_name} specs ({price_str or 'price omitted'}, {material or 'material omitted'}).",
            },
            {
                "version_label": "Version B · Styling & Engagement",
                "headline": f"2 Ways to Style {p_name} This Week",
                "caption": (
                    f"How would you wear {p_name}? 1) Pair with minimalist flats for coffee runs, "
                    f"or 2) layer a light blazer for office air-con.{mat_txt} "
                    f"{price_str + ' | ' if price_str else ''}{size_txt}{bi_line}"
                ),
                "hashtags": [f"#{tag_base}", "#WardrobeStaple", "#StylingTipsSG"],
                "call_to_action": "Drop a '1' or '2' in the comments for your favourite look!",
                "tiktok_script": {
                    "hook_0_5s": f"One {p_name}, two effortless {location} outfits.",
                    "body_5_20s": "Quick transition from casual daytime to smart workwear.",
                    "cta_20_30s": "Which look is your pick? Comment 1 or 2 below!",
                },
                "fact_check_note": "No invented promotions, no unverified fabric claims.",
            },
            {
                "version_label": "Version C · Crisp Product Spotlight",
                "headline": f"Spotlight: {p_name}{' · ' + price_str if price_str else ''}",
                "caption": (
                    f"Why our customers love {p_name}: {feat_en}.{mat_txt}{size_txt} "
                    f"Curated by {store} for effortless everyday confidence.{bi_line}"
                ),
                "hashtags": [f"#{tag_base}", "#BoutiqueFinds", "#DailyWearSG"],
                "call_to_action": "Save this post and message us to book a fitting or order.",
                "tiktok_script": {
                    "hook_0_5s": f"Closer look at {p_name} from {store}.",
                    "body_5_20s": f"Highlight {feat_en} and available sizing.",
                    "cta_20_30s": "Tap bio link or DM us to reserve yours.",
                },
                "fact_check_note": "Strictly aligned with store Brand Profile and product card data.",
            },
        ]
