#!/usr/bin/env python3
"""
Query local entry links for 2025 provincial admission line sources.

This covers detailed admission/toudang line entry points, such as batch
投档线、投档最低分、调档线、院校专业组投档情况. It is separate from the
score-segment/一分一段入口表.

Usage:
    python3 query_provincial_admission_line_links.py --province 广东
    python3 query_provincial_admission_line_links.py --status exact_official
    python3 query_provincial_admission_line_links.py --query 本科批
"""

import argparse
import csv
import json
from pathlib import Path

DEFAULT_DATA = Path(__file__).parent.parent / "references" / "provincial-2025-admission-line-links.csv"


def load_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def normalize_province(value):
    value = (value or "").strip()
    for suffix in ("维吾尔自治区", "回族自治区", "壮族自治区", "自治区", "省", "市"):
        value = value.removesuffix(suffix)
    return value


def province_matches(row, query):
    if not query:
        return True
    province = row.get("province", "")
    authority = row.get("authority_name", "")
    normalized_query = normalize_province(query)
    normalized_province = normalize_province(province)
    return (
        query in province
        or province in query
        or normalized_query == normalized_province
        or normalized_query in normalized_province
        or query in authority
    )


def contains(value, query):
    return query in (value or "") if query else True


def filter_rows(rows, args):
    results = []
    for row in rows:
        if args.province and not province_matches(row, args.province):
            continue
        if args.status and row.get("status") != args.status:
            continue
        if args.evidence and row.get("evidence_level") != args.evidence:
            continue
        if args.query and not any(
            contains(row.get(field, ""), args.query)
            for field in (
                "province",
                "authority_name",
                "source_title",
                "coverage",
                "granularity",
                "batch_scope",
                "status",
                "notes",
            )
        ):
            continue
        results.append(row)
    return results


def unique_values(rows, field):
    return sorted({row.get(field, "") for row in rows if row.get(field, "")})


def sanitize(value):
    return (value or "").replace("|", " ")


def format_table(rows):
    if not rows:
        return "未找到匹配的投档线入口。"
    lines = [
        "| 省份 | 考试院/招生机构 | 年份 | 来源标题 | 覆盖口径 | 粒度 | 批次 | 状态 | 证据 | URL | 说明 |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            "| {province} | {authority} | {year} | {title} | {coverage} | {granularity} | {batch_scope} | {status} | {evidence} | {url} | {notes} |".format(
                province=sanitize(row.get("province")),
                authority=sanitize(row.get("authority_name")),
                year=sanitize(row.get("year")),
                title=sanitize(row.get("source_title")),
                coverage=sanitize(row.get("coverage")),
                granularity=sanitize(row.get("granularity")),
                batch_scope=sanitize(row.get("batch_scope")),
                status=sanitize(row.get("status")),
                evidence=sanitize(row.get("evidence_level")),
                url=sanitize(row.get("admission_line_url")),
                notes=sanitize(row.get("notes")),
            )
        )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="查询各省 2025 年考试院投档线入口链接")
    parser.add_argument("--province", "-p", help="省份，支持简称，如 江苏、广东、内蒙古")
    parser.add_argument("--status", help="按核验状态过滤，如 exact_official、official_portal_todo")
    parser.add_argument("--evidence", choices=["L1", "L2", "L3", "L4", "L5", "L6"], help="按证据层级过滤")
    parser.add_argument("--query", "-q", help="在省份、机构、标题、口径、批次、说明中搜索")
    parser.add_argument("--list-statuses", action="store_true", help="列出入口文件中的状态值")
    parser.add_argument("--data", default=str(DEFAULT_DATA), help="投档线入口 CSV 路径")
    parser.add_argument("--format", "-f", choices=["table", "json"], default="table")
    parser.add_argument("--limit", type=int, default=50, help="最多显示多少条，默认 50；0 表示不限制")
    args = parser.parse_args()

    rows = load_rows(args.data)

    if args.list_statuses:
        values = unique_values(rows, "status")
        print(json.dumps(values, ensure_ascii=False, indent=2) if args.format == "json" else "\n".join(values))
        return

    if not any([args.province, args.status, args.evidence, args.query]):
        parser.print_help()
        print("\n请至少指定一个查询条件。")
        raise SystemExit(1)

    filtered = filter_rows(rows, args)
    limited = filtered if args.limit == 0 else filtered[: args.limit]

    if args.format == "json":
        print(json.dumps(limited, ensure_ascii=False, indent=2))
        return

    print(format_table(limited))
    print(f"\n共匹配 {len(filtered)} 条；当前显示 {len(limited)} 条")
    if limited:
        print("说明：入口文件只保存官方入口链接和核验状态；投档线解读仍需联网核验实际页面、批次、科类和专业组口径。")


if __name__ == "__main__":
    main()
