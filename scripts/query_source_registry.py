#!/usr/bin/env python3
"""
Query the know-your-college source registry.

The registry describes available, planned, and optional data sources. It does
not fetch remote data; it is a maintenance and planning aid for evidence-aware
analysis.

Usage:
    python3 query_source_registry.py --module employment
    python3 query_source_registry.py --status planned
    python3 query_source_registry.py --evidence L1
    python3 query_source_registry.py --script query_postgraduate_development
    python3 query_source_registry.py --module graduate_development
    python3 query_source_registry.py --check-links-missing
    python3 query_source_registry.py --source-id moe_institutions --format json
"""

import argparse
import csv
import json
from pathlib import Path

DEFAULT_DATA = Path(__file__).parent.parent / "references" / "source-registry.csv"


def load_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def contains(value, query):
    return query in (value or "") if query else True


def module_matches(value, query):
    if not query:
        return True
    modules = [item.strip() for item in (value or "").split(";")]
    return any(query == item or query in item for item in modules)


def semicolon_field_matches(value, query):
    if not query:
        return True
    items = [item.strip() for item in (value or "").split(";")]
    return any(query == item or query in item for item in items)


def link_or_license_missing(row):
    return not row.get("primary_url") or row.get("license_policy") == "unknown"


def filter_rows(rows, args):
    results = []
    for row in rows:
        if args.source_id and not contains(row.get("source_id", ""), args.source_id):
            continue
        if args.module and not module_matches(row.get("module", ""), args.module):
            continue
        if args.status and row.get("status") != args.status:
            continue
        if args.evidence and row.get("evidence_level") != args.evidence:
            continue
        if args.type and row.get("source_type") != args.type:
            continue
        if args.local_file and not semicolon_field_matches(row.get("local_files", ""), args.local_file):
            continue
        if args.script and not semicolon_field_matches(row.get("query_scripts", ""), args.script):
            continue
        if args.license_policy and row.get("license_policy") != args.license_policy:
            continue
        if args.check_links_missing and not link_or_license_missing(row):
            continue
        if args.query and not any(
            contains(row.get(field, ""), args.query)
            for field in ("source_id", "module", "title", "local_files", "query_scripts", "notes", "next_action")
        ):
            continue
        results.append(row)
    return results


def unique_values(rows, field):
    values = set()
    for row in rows:
        for item in (row.get(field, "") or "").split(";"):
            item = item.strip()
            if item:
                values.add(item)
    return sorted(values)


def sanitize(value):
    return (value or "").replace("|", " ")


def format_table(rows):
    if not rows:
        return "未找到匹配的数据源记录。"
    lines = [
        "| Source ID | 模块 | 来源 | 类型 | 证据 | 状态 | 本地覆盖 | 本地文件 | 查询脚本 | 授权 | 下一步 | 说明 |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            "| {source_id} | {module} | {title} | {source_type} | {evidence} | {status} | {coverage} | {local_files} | {query_scripts} | {license_policy} | {next_action} | {notes} |".format(
                source_id=sanitize(row.get("source_id")),
                module=sanitize(row.get("module")),
                title=sanitize(row.get("title")),
                source_type=sanitize(row.get("source_type")),
                evidence=sanitize(row.get("evidence_level")),
                status=sanitize(row.get("status")),
                coverage=sanitize(row.get("local_coverage")),
                local_files=sanitize(row.get("local_files")),
                query_scripts=sanitize(row.get("query_scripts")),
                license_policy=sanitize(row.get("license_policy")),
                next_action=sanitize(row.get("next_action")),
                notes=sanitize(row.get("notes")),
            )
        )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="查询 know-your-college 数据源注册表")
    parser.add_argument("--source-id", help="按 source_id 包含匹配")
    parser.add_argument("--module", help="按模块匹配，如 employment、city_context、major_strength")
    parser.add_argument("--status", choices=["implemented", "implemented_partial", "live_query", "planned", "optional"], help="按接入状态过滤")
    parser.add_argument("--evidence", choices=["L1", "L2", "L3", "L4", "L5", "L6"], help="按证据层级过滤")
    parser.add_argument("--type", help="按来源类型精确匹配，如 official_structured")
    parser.add_argument("--local-file", help="按 local_files 包含匹配，如 references/institutions.csv")
    parser.add_argument("--script", help="按 query_scripts 包含匹配，如 query_postgraduate_development")
    parser.add_argument("--license-policy", choices=["official_public", "third_party_restricted", "project_created", "unknown"], help="按授权策略过滤")
    parser.add_argument("--check-links-missing", action="store_true", help="列出缺 primary_url 或 license_policy=unknown 的来源")
    parser.add_argument("--query", "-q", help="在 source_id、module、title、notes 中做包含搜索")
    parser.add_argument("--list-modules", action="store_true", help="列出注册表中的模块")
    parser.add_argument("--list-statuses", action="store_true", help="列出注册表中的状态")
    parser.add_argument("--list-types", action="store_true", help="列出注册表中的来源类型")
    parser.add_argument("--data", default=str(DEFAULT_DATA), help="数据源注册表 CSV 路径")
    parser.add_argument("--format", "-f", choices=["table", "json"], default="table")
    parser.add_argument("--limit", type=int, default=50, help="最多显示多少条，默认 50；0 表示不限制")
    args = parser.parse_args()

    rows = load_rows(args.data)

    if args.list_modules:
        values = unique_values(rows, "module")
        print(json.dumps(values, ensure_ascii=False, indent=2) if args.format == "json" else "\n".join(values))
        return
    if args.list_statuses:
        values = unique_values(rows, "status")
        print(json.dumps(values, ensure_ascii=False, indent=2) if args.format == "json" else "\n".join(values))
        return
    if args.list_types:
        values = unique_values(rows, "source_type")
        print(json.dumps(values, ensure_ascii=False, indent=2) if args.format == "json" else "\n".join(values))
        return

    filtered = filter_rows(rows, args)
    limited = filtered if args.limit == 0 else filtered[:args.limit]

    if args.format == "json":
        print(json.dumps(limited, ensure_ascii=False, indent=2))
        return

    print(format_table(limited))
    print(f"\n共匹配 {len(filtered)} 条；当前显示 {len(limited)} 条")


if __name__ == "__main__":
    main()
