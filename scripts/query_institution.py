#!/usr/bin/env python3
"""
Query the local institution view built from official Ministry of Education data.

Data source:
    Baseline: 全国高等学校名单（截至2025年6月20日）
    https://www.moe.gov.cn/jyb_xxgk/s5743/s5744/202506/t20250627_1195683.html
    Updates: references/institution-updates.csv

Usage:
    python3 query_institution.py --name 北京大学
    python3 query_institution.py --province 浙江省 --level 本科
    python3 query_institution.py --type 普通高等学校 --format json
"""

import argparse
import csv
import json
from pathlib import Path

DEFAULT_DATA = Path(__file__).parent.parent / "references" / "institutions.csv"
DEFAULT_UPDATES = Path(__file__).parent.parent / "references" / "institution-updates.csv"
SNAPSHOT_AS_OF_DATE = "2025-06-20"
SNAPSHOT_SOURCE_URLS = {
    "普通高等学校": "https://www.moe.gov.cn/jyb_xxgk/s5743/s5744/202506/W020250729615142156867.xls",
    "成人高等学校": "https://www.moe.gov.cn/jyb_xxgk/s5743/s5744/202506/W020250627301230143042.xls",
}

OFFICIAL_SNAPSHOT = "official_snapshot"
OFFICIAL_UPDATE = "official_update"


def load_rows(path):
    if not Path(path).exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def contains(value, query):
    return query in (value or "") if query else True


def normalize_snapshot(row):
    normalized = dict(row)
    as_of_date = row.get("as_of_date") or SNAPSHOT_AS_OF_DATE
    source_url = row.get("source_url") or SNAPSHOT_SOURCE_URLS.get(row.get("school_type", ""), "")
    normalized.update({
        "source_title": "教育部全国高等学校名单",
        "as_of_date": as_of_date,
        "source_url": source_url,
        "data_layer": OFFICIAL_SNAPSHOT,
        "verification_status": "official_verified",
        "effective_status": "active",
        "matched_name": row["name"],
        "aliases": "",
        "status_note": f"教育部年度名单快照记录，截至 {as_of_date}。",
    })
    return normalized


def normalize_update(row):
    name = row["new_name"] or row["old_name"]
    aliases = row["old_name"] if row["old_name"] and row["old_name"] != name else ""
    note = "教育部单项文件已确认。"
    if row["event_type"] == "rename" and row["old_name"] and row["new_name"]:
        note = f"{row['old_name']} 已更名为 {row['new_name']}；该变更来自教育部单项文件，可能尚未进入年度名单。"
    elif row["event_type"] in ("setup", "transfer") and row["old_name"] and row["new_name"]:
        note = f"{row['new_name']} 已由 {row['old_name']} 设置/转设而来；该变更来自教育部单项文件，可能尚未进入年度名单。"
    elif row["event_type"] == "setup" and row["new_name"]:
        note = f"{row['new_name']} 已获教育部同意设置；该变更来自教育部单项文件，可能尚未进入年度名单。"

    return {
        "school_type": row["school_type"],
        "province": row["province"],
        "sequence": "",
        "name": name,
        "institution_code": row["institution_code"],
        "competent_department": row["competent_department"],
        "location": row["location"],
        "education_level": row["education_level"],
        "remarks": row["remarks"],
        "as_of_date": row["event_date"],
        "source_url": row["source_url"],
        "source_title": row["source_title"],
        "data_layer": OFFICIAL_UPDATE,
        "verification_status": row["verification_status"],
        "effective_status": row["effective_status"],
        "matched_name": name,
        "aliases": aliases,
        "status_note": note,
    }


def build_current_view(snapshot_rows, update_rows, include_superseded=False):
    normalized_updates = [
        normalize_update(row)
        for row in update_rows
        if row.get("effective_status") == "active"
    ]
    updates_by_code = {
        row["institution_code"]: row
        for row in normalized_updates
        if row["institution_code"] and row["data_layer"] == OFFICIAL_UPDATE
    }
    superseded_names = set()
    for row in normalized_updates:
        for name in row.get("aliases", "").replace("、", ";").replace("，", ";").split(";"):
            name = name.strip()
            if name:
                superseded_names.add(name)
    used_update_codes = set()

    current = []
    for row in snapshot_rows:
        normalized = normalize_snapshot(row)
        update = updates_by_code.get(normalized["institution_code"])
        if update:
            update = dict(update)
            update["sequence"] = normalized["sequence"]
            current.append(update)
            used_update_codes.add(update["institution_code"])
        is_superseded = (
            normalized["institution_code"] in updates_by_code
            or normalized["name"] in superseded_names
        )
        if is_superseded and not include_superseded:
            continue
        if is_superseded:
            normalized["effective_status"] = "superseded"
            normalized["status_note"] = "该年度名单记录已被官方增量文件覆盖，仅作为历史快照参考。"
        current.append(normalized)

    for row in normalized_updates:
        if row["institution_code"] not in used_update_codes:
            current.append(row)
    return current


def filter_rows(rows, args):
    results = []
    for row in rows:
        if args.name and not (
            contains(row["name"], args.name)
            or contains(row.get("aliases", ""), args.name)
            or contains(row.get("matched_name", ""), args.name)
        ):
            continue
        if args.province and row["province"] != args.province:
            continue
        if args.location and row["location"] != args.location:
            continue
        if args.level and row["education_level"] != args.level:
            continue
        if args.type and row["school_type"] != args.type:
            continue
        if args.department and not contains(row["competent_department"], args.department):
            continue
        results.append(row)
    return results


def format_table(rows):
    if not rows:
        return "未找到匹配学校。"

    lines = []
    header = "| 类型 | 省份 | 学校名称 | 别名/原名 | 学校标识码 | 主管部门 | 所在地 | 办学层次 | 状态 | 说明 |"
    sep = "|---|---|---|---|---|---|---|---|---|---|"
    lines.append(header)
    lines.append(sep)
    for row in rows:
        lines.append(
            "| {school_type} | {province} | {name} | {aliases} | {institution_code} | "
            "{competent_department} | {location} | {education_level} | "
            "{verification_status}/{effective_status} | {status_note} |".format(**row)
        )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="查询教育部高校名单本地快照与官方增量视图")
    parser.add_argument("--name", "-n", help="学校名称，支持包含匹配")
    parser.add_argument("--province", "-p", help="省级行政区，精确匹配，如 浙江省")
    parser.add_argument("--location", "-l", help="所在地，精确匹配，如 杭州市")
    parser.add_argument("--level", choices=["本科", "专科"], help="办学层次，仅普通高校有该字段")
    parser.add_argument("--type", choices=["普通高等学校", "成人高等学校"], help="学校类型")
    parser.add_argument("--department", "-d", help="主管部门，支持包含匹配")
    parser.add_argument("--data", default=str(DEFAULT_DATA), help="教育部年度名单 CSV 路径")
    parser.add_argument("--updates", default=str(DEFAULT_UPDATES), help="官方增量 CSV 路径")
    parser.add_argument("--include-superseded", action="store_true", help="显示已被官方增量覆盖的年度名单旧记录")
    parser.add_argument("--verify-latest", action="store_true", help="提示需要联网核验最新官方文件；脚本默认不联网以保持快速")
    parser.add_argument("--format", "-f", choices=["table", "json"], default="table")
    parser.add_argument("--limit", type=int, default=50, help="最多显示多少条，默认 50；0 表示不限制")
    args = parser.parse_args()

    if not any([args.name, args.province, args.location, args.level, args.type, args.department]):
        parser.print_help()
        print("\n请至少指定一个查询条件。")
        raise SystemExit(1)

    snapshot_rows = load_rows(args.data)
    update_rows = load_rows(args.updates)
    rows = build_current_view(snapshot_rows, update_rows, args.include_superseded)

    rows = filter_rows(rows, args)
    limited = rows if args.limit == 0 else rows[:args.limit]

    if args.format == "json":
        print(json.dumps(limited, ensure_ascii=False, indent=2))
    else:
        print(format_table(limited))
        print(f"\n共匹配 {len(rows)} 条；当前显示 {len(limited)} 条")
        if limited:
            print("数据来源：教育部全国高等学校名单本地快照 + 教育部单项官方增量文件")
            source_urls = []
            for row in limited:
                if row.get("source_url") and row["source_url"] not in source_urls:
                    source_urls.append(row["source_url"])
            if source_urls:
                print("来源链接：")
                for url in source_urls:
                    print(f"- {url}")
        if args.verify_latest:
            print("最新性提示：如需确认 2026 年后新增、更名或撤销，请联网检索教育部/省级教育主管部门正式文件；本脚本默认不联网。")


if __name__ == "__main__":
    main()
