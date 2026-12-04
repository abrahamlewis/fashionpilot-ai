"""Analytics aggregation and merchant-friendly performance insights."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


def build_analytics_report(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute summary KPIs, platform breakdown, category leaders, and plain-language insights."""
    totals = {
        "views": 0,
        "likes": 0,
        "comments": 0,
        "shares": 0,
        "saves": 0,
        "inquiries": 0,
        "records": len(rows),
    }

    by_platform: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"platform": "", "posts": 0, "views": 0, "engagements": 0, "inquiries": 0}
    )
    by_category: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"category": "", "posts": 0, "views": 0, "engagements": 0, "inquiries": 0}
    )
    video_stats = {"posts": 0, "views": 0, "inquiries": 0}
    non_video_stats = {"posts": 0, "views": 0, "inquiries": 0}

    for r in rows:
        views = int(r.get("views") or 0)
        likes = int(r.get("likes") or 0)
        comments = int(r.get("comments") or 0)
        shares = int(r.get("shares") or 0)
        saves = int(r.get("saves") or 0)
        inquiries = int(r.get("inquiries") or 0)
        engagements = likes + comments + shares + saves

        totals["views"] += views
        totals["likes"] += likes
        totals["comments"] += comments
        totals["shares"] += shares
        totals["saves"] += saves
        totals["inquiries"] += inquiries

        plat = r.get("platform") or "Instagram"
        p_entry = by_platform[plat]
        p_entry["platform"] = plat
        p_entry["posts"] += 1
        p_entry["views"] += views
        p_entry["engagements"] += engagements
        p_entry["inquiries"] += inquiries

        cat = r.get("product_category") or "店铺综合内容"
        c_entry = by_category[cat]
        c_entry["category"] = cat
        c_entry["posts"] += 1
        c_entry["views"] += views
        c_entry["engagements"] += engagements
        c_entry["inquiries"] += inquiries

        is_video = (r.get("content_type") == "video_script") or (plat == "TikTok")
        bucket = video_stats if is_video else non_video_stats
        bucket["posts"] += 1
        bucket["views"] += views
        bucket["inquiries"] += inquiries

    total_engagements = totals["likes"] + totals["comments"] + totals["shares"] + totals["saves"]
    engagement_rate = round((total_engagements / totals["views"]) * 100, 2) if totals["views"] > 0 else 0.0

    platform_list = sorted(by_platform.values(), key=lambda x: x["inquiries"], reverse=True)
    for item in platform_list:
        item["engagement_rate"] = round((item["engagements"] / item["views"]) * 100, 2) if item["views"] > 0 else 0.0

    category_list = sorted(by_category.values(), key=lambda x: x["engagements"], reverse=True)

    insights: list[str] = []
    if not rows:
        insights.append("还没有已登记的互动数据，发布帖子后在这里记录浏览量与 WhatsApp 询盘，AI 将自动生成优化建议。")
    else:
        if category_list:
            top_cat = category_list[0]
            insights.append(
                f"本月互动最好的商品类别是「{top_cat['category']}」，累计获得 {top_cat['engagements']} 次互动与 {top_cat['inquiries']} 次询盘。"
            )
        if video_stats["posts"] > 0 and non_video_stats["posts"] > 0:
            v_avg = video_stats["inquiries"] / video_stats["posts"]
            nv_avg = non_video_stats["inquiries"] / non_video_stats["posts"]
            if v_avg >= nv_avg:
                insights.append(
                    f"短视频脚本内容平均每篇带来 {v_avg:.1f} 次询盘，高于图文帖子的 {nv_avg:.1f} 次，建议下周多排 1-2 条 30 秒试穿短视频。"
                )
            else:
                insights.append(
                    f"图文笔记当前平均每篇带来 {nv_avg:.1f} 次询盘，转化稳定，可继续搭配穿搭对比图。"
                )
        elif video_stats["posts"] > 0:
            insights.append(
                f"视频内容已带来 {video_stats['inquiries']} 次咨询，转化效果突出。"
            )
        if platform_list:
            best_plat = platform_list[0]
            insights.append(
                f"询盘表现最强的平台是 {best_plat['platform']}（{best_plat['inquiries']} 次咨询，互动率 {best_plat['engagement_rate']}%）。"
            )

    return {
        "totals": {**totals, "engagements": total_engagements, "engagement_rate": engagement_rate},
        "by_platform": platform_list,
        "by_category": category_list,
        "insights": insights,
    }
