#!/usr/bin/env python3
"""
Query postgraduate development reference data and official lookup routes.

The local tables only store annual, structured snapshots:
  - CHSI recommendation-qualification schools for the listed year

Degree authorization points, dynamic policy, admissions-directory, score-line,
and school portal content are not mirrored locally. This script prints official
lookup routes so the caller can do a fresh web lookup when needed. For current
or latest recommendation-qualification answers, verify the latest CHSI page.
"""

import argparse
import csv
import json
from pathlib import Path

DEFAULT_RECOMMENDATION_DATA = (
    Path(__file__).parent.parent
    / "references"
    / "postgraduate-recommendation-schools.csv"
)
RECOMMENDATION_SOURCE_DEFAULTS = {
    "source_url": "https://yz.chsi.com.cn/kyzx/kp/202509/20250918/2293427403.html",
    "source_title": "具有推荐优秀应届本科毕业生免试攻读硕士研究生资格院校名单",
    "source_date": "2025-09-18",
    "collected_date": "2026-06-04",
    "evidence_level": "L2",
    "notes": "研招网名单年份口径；仅表示该名单年份具有推免资格，不代表当前最新名单、推免率或保研去向。",
}

SEARCH_PORTALS = [
    {
        "title": "教育部推免政策检索",
        "url": "https://www.moe.gov.cn/srcsite/A15/moe_778/s3113/200607/t20060712_79975.html",
        "note": "推免制度口径入口；回答时应联网核验最新通知。",
    },
    {
        "title": "中国研究生招生信息网硕士专业目录",
        "url": "https://yzst.chsi.com.cn/zsml/",
        "note": "招生单位上报的硕士专业目录；动态查询，不本地镜像。",
    },
    {
        "title": "中国研究生招生信息网",
        "url": "https://yz.chsi.com.cn/",
        "note": "用于检索国家线、招生政策、院校公告和研招资讯。",
    },
    {
        "title": "教育部学位管理与研究生教育司",
        "url": "https://www.moe.gov.cn/s78/A22/",
        "note": "学位授权、研究生教育政策和通知入口。",
    },
]
DEGREE_AUTHORIZATION_PORTALS = [
    {
        "title": "教育部学位管理与研究生教育司",
        "url": "https://www.moe.gov.cn/s78/A22/",
        "note": "学位授权、研究生教育政策和通知入口。",
    },
    {
        "title": "教育部学位授权相关通知目录",
        "url": "https://www.moe.gov.cn/srcsite/A22/yjss_xwgl/moe_818/",
        "note": "检索年度学位授权审核、动态调整、撤销和增设名单。",
    },
    {
        "title": "2023年度审核增列学位授权点通知",
        "url": "https://www.moe.gov.cn/srcsite/A22/yjss_xwgl/moe_818/202411/t20241107_1161147.html",
        "note": "历史批次示例；使用时应继续检索后续年度通知。",
    },
    {
        "title": "2023年度动态调整学位授权点通知",
        "url": "https://www.moe.gov.cn/srcsite/A22/yjss_xwgl/moe_818/202411/t20241107_1161150.html",
        "note": "历史批次示例；使用时应继续检索后续年度通知。",
    },
]


def load_rows(path):
    if not Path(path).exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    filename = Path(path).name
    if filename == "postgraduate-recommendation-schools.csv":
        for row in rows:
            for field, value in RECOMMENDATION_SOURCE_DEFAULTS.items():
                if not row.get(field):
                    row[field] = value
    return rows


def contains(value, query):
    return query in (value or "") if query else True


def filter_recommendation_rows(rows, args):
    results = []
    for row in rows:
        if args.school and not contains(row.get("school_name", ""), args.school):
            continue
        if args.institution_code and row.get("institution_code") != args.institution_code:
            continue
        if args.province and row.get("province") != args.province:
            continue
        if args.has_recommendation and row.get("evidence_level") != "L2":
            continue
        results.append(row)
    return results


def sanitize(value):
    return (value or "").replace("|", " ")


def format_recommendations(rows):
    if not rows:
        return "未找到匹配的推免资格高校记录。"
    lines = [
        "| 学校 | 省份 | 名单年份 | 学校标识码 | 证据 | 说明 |",
        "|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            "| {school} | {province} | {year} | {code} | {evidence} | {notes} |".format(
                school=sanitize(row.get("school_name")),
                province=sanitize(row.get("province")),
                year=sanitize(row.get("list_year")),
                code=sanitize(row.get("institution_code")),
                evidence=sanitize(row.get("evidence_level")),
                notes=sanitize(row.get("notes")),
            )
        )
    return "\n".join(lines)


def build_degree_search_query(args):
    terms = [
        "site:moe.gov.cn/srcsite/A22/yjss_xwgl/moe_818/",
        "学位授权点",
    ]
    if args.school:
        terms.append(args.school)
    if args.point:
        terms.append(args.point)
    if args.degree_level:
        terms.append(args.degree_level)
    if args.action:
        action_terms = {
            "added_review": "审核增列",
            "added_review_needs_strengthening": "审核增列 需要加强建设",
            "added_dynamic": "动态调整 增列",
            "revoked_dynamic": "动态调整 撤销",
        }
        terms.append(action_terms.get(args.action, args.action))
    if args.needs_strengthening:
        terms.append("需要加强建设")
    return " ".join(terms)


def format_degree_lookup(args):
    lines = [
        "硕博学位授权点不再使用本地快照；请按以下官方入口联网核验。",
        "",
        "| 项目 | 内容 |",
        "|---|---|",
        f"| 推荐检索式 | `{build_degree_search_query(args)}` |",
        "| 核验口径 | 年度学位授权审核、动态调整、撤销和增设名单；只能说明授权点变化，不等同于招生计划或当年招生专业目录。 |",
    ]
    lines.append("")
    lines.append("| 官方入口 | URL | 用途 |")
    lines.append("|---|---|---|")
    for portal in DEGREE_AUTHORIZATION_PORTALS:
        lines.append(
            "| {title} | {url} | {note} |".format(
                title=portal["title"],
                url=portal["url"],
                note=portal["note"],
            )
        )
    return "\n".join(lines)


def format_portals():
    lines = [
        "| 信息源 | URL | 用途 |",
        "|---|---|---|",
    ]
    seen_urls = set()
    for portal in SEARCH_PORTALS:
        seen_urls.add(portal["url"])
        lines.append(
            "| {title} | {url} | {note} |".format(
                title=portal["title"],
                url=portal["url"],
                note=portal["note"],
            )
        )
    for portal in DEGREE_AUTHORIZATION_PORTALS:
        if portal["url"] in seen_urls:
            continue
        seen_urls.add(portal["url"])
        lines.append(
            "| {title} | {url} | {note} |".format(
                title=portal["title"],
                url=portal["url"],
                note=portal["note"],
            )
        )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="查询推免资格年度快照和研究生培养动态检索入口")
    parser.add_argument("--school", "-s", help="学校名称，支持包含匹配")
    parser.add_argument("--institution-code", help="学校标识码，精确匹配")
    parser.add_argument("--province", "-p", help="省级行政区，精确匹配")
    parser.add_argument("--point", help="硕博学位授权点名称，支持包含匹配")
    parser.add_argument("--degree-level", choices=["博士", "硕士"], help="学位层次")
    parser.add_argument(
        "--action",
        choices=[
            "added_review",
            "added_review_needs_strengthening",
            "added_dynamic",
            "revoked_dynamic",
        ],
        help="授权点动作",
    )
    parser.add_argument("--has-recommendation", action="store_true", help="只查询推免资格高校")
    parser.add_argument("--needs-strengthening", action="store_true", help="只显示需加强建设授权点")
    parser.add_argument("--portals", action="store_true", help="显示动态联网检索入口")
    parser.add_argument("--recommendation-data", default=str(DEFAULT_RECOMMENDATION_DATA))
    parser.add_argument("--format", "-f", choices=["table", "json"], default="table")
    parser.add_argument("--limit", type=int, default=50, help="每类最多显示多少条；0 表示不限制")
    args = parser.parse_args()

    if not any(
        [
            args.school,
            args.institution_code,
            args.province,
            args.point,
            args.degree_level,
            args.action,
            args.has_recommendation,
            args.needs_strengthening,
            args.portals,
        ]
    ):
        parser.print_help()
        print("\n请至少指定一个查询条件。")
        raise SystemExit(1)

    recommendation_rows = filter_recommendation_rows(load_rows(args.recommendation_data), args)

    if args.limit:
        recommendation_rows = recommendation_rows[: args.limit]

    if args.format == "json":
        print(
            json.dumps(
                {
                    "recommendation_schools": recommendation_rows,
                    "degree_authorization_lookup": {
                        "mode": "live_query",
                        "recommended_query": build_degree_search_query(args),
                        "official_portals": DEGREE_AUTHORIZATION_PORTALS,
                    },
                    "search_portals": SEARCH_PORTALS if args.portals else [],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return

    if not args.point and not args.degree_level and not args.action and not args.needs_strengthening:
        print("## 推免资格高校")
        print(format_recommendations(recommendation_rows))
        print()

    if not args.has_recommendation:
        print("## 硕博学位授权点联网核验")
        print(format_degree_lookup(args))
        print()

    if args.portals:
        print("## 动态联网检索入口")
        print(format_portals())
        print()

    print("说明：推免资格为本地年度快照；回答当前/最新推免资格时需联网核验研招网。硕博授权点、招生目录、国家线、政策正文和校方公告需按入口联网检索。")


if __name__ == "__main__":
    main()
