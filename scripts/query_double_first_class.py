#!/usr/bin/env python3
"""
Query the local Double First-Class university and discipline list.

Data sources:
    第一轮：教育部 财政部 国家发展改革委关于公布世界一流大学和一流学科建设高校及建设学科名单的通知
        https://www.moe.gov.cn/srcsite/A22/moe_843/201709/t20170921_314942.html
    第二轮：教育部 财政部 国家发展改革委关于公布第二轮"双一流"建设高校及建设学科名单的通知
        https://www.moe.gov.cn/srcsite/A22/s7065/202202/t20220211_598710.html

Usage:
    python3 query_double_first_class.py --school 浙江大学
    python3 query_double_first_class.py --school 浙江大学 --round 第一轮
    python3 query_double_first_class.py --subject 计算机科学与技术
    python3 query_double_first_class.py --province 浙江省
    python3 query_double_first_class.py --round 第一轮 --province 上海市
"""

import argparse
import csv
import json
from pathlib import Path

DEFAULT_DATA = Path(__file__).parent.parent / "references" / "double-first-class.csv"
ROUND_SOURCE_DEFAULTS = {
    "第一轮": {
        "published_date": "2017-09-21",
        "source_title": "教育部 财政部 国家发展改革委关于公布世界一流大学和一流学科建设高校及建设学科名单的通知",
        "source_notice_url": "https://www.moe.gov.cn/srcsite/A22/moe_843/201709/t20170921_314942.html",
        "source_attachment_url": "https://www.moe.gov.cn/srcsite/A22/moe_843/201709/t20170921_314942.html",
    },
    "第二轮": {
        "published_date": "2022-02-14",
        "source_title": "第二轮“双一流”建设高校及建设学科名单",
        "source_notice_url": "https://www.moe.gov.cn/srcsite/A22/s7065/202202/t20220211_598710.html",
        "source_attachment_url": "https://www.moe.gov.cn/srcsite/A22/s7065/202202/W020220214318455516037.pdf",
    },
}


def load_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        defaults = ROUND_SOURCE_DEFAULTS.get(row.get("round", ""), {})
        for field, value in defaults.items():
            if not row.get(field):
                row[field] = value
    return rows


def contains(value, query):
    return query in (value or "") if query else True


def school_matches(row, query):
    if not query:
        return True
    return any(
        contains(row.get(field, ""), query)
        for field in ("school_name", "current_school_name", "aliases")
    )


def subject_matches(row, query):
    if not query:
        return True
    if row["is_self_determined"] == "1":
        return False
    return any(query in subject for subject in row["disciplines"].split(";") if subject)


def filter_rows(rows, args):
    results = []
    for row in rows:
        if args.round and row["round"] != args.round:
            continue
        if args.school and not school_matches(row, args.school):
            continue
        if args.subject and not subject_matches(row, args.subject):
            continue
        if args.province and row["province"] != args.province:
            continue
        if args.self_determined and row["is_self_determined"] != "1":
            continue
        results.append(row)
    return results


def display_disciplines(row):
    if row["is_self_determined"] == "1":
        return "自主确定建设学科并自行公布"
    return "、".join(s for s in row["disciplines"].split(";") if s)


def format_table(rows):
    if not rows:
        return "未找到匹配的“双一流”建设高校或建设学科。"

    round_label = rows[0].get("round", "") if rows else ""

    lines = [
        "| 批次 | 学校 | 名单原校名 | 省份 | 所在地 | 建设学科 | 学科数 | 备注 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            "| {round} | {current} | {source} | {province} | {location} | {disciplines} | {count} | {notes} |".format(
                round=row["round"],
                current=row["current_school_name"],
                source=row["school_name"],
                province=row["province"],
                location=row["location"],
                disciplines=display_disciplines(row),
                count=row["discipline_count"],
                notes=row["notes"],
            )
        )
    return "\n".join(lines)


def get_source_footer(rows):
    """Generate data source attribution based on which rounds are present."""
    rounds_present = sorted(set(r["round"] for r in rows))
    if not rounds_present:
        return ""

    lines = []
    for rnd in rounds_present:
        rnd_rows = [r for r in rows if r["round"] == rnd]
        if rnd_rows and rnd_rows[0].get("source_notice_url"):
            if rnd == "第一轮":
                lines.append(
                    "数据来源：教育部、财政部、国家发展改革委关于公布世界一流大学和一流学科建设高校及建设学科名单的通知"
                    "（教研函〔2017〕2号，2017-09-21）"
                )
            else:
                lines.append(
                    "数据来源：教育部、财政部、国家发展改革委第二轮“双一流”建设高校及建设学科名单（2022-02-14）"
                )
            lines.append(f"来源链接：{rnd_rows[0]['source_notice_url']}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="查询\u201c双一流\u201d建设高校及建设学科名单（第一轮和第二轮）"
    )
    parser.add_argument("--school", "-s", help="学校名称，支持现名、名单原校名和别名包含匹配")
    parser.add_argument("--subject", "-sub", help="建设学科名称，支持包含匹配")
    parser.add_argument("--province", "-p", help="省级行政区，精确匹配，如 浙江省")
    parser.add_argument("--round", "-r", choices=["第一轮", "第二轮"],
                        help="指定轮次，不指定则返回全部匹配")
    parser.add_argument("--self-determined", action="store_true",
                        help="只显示自主确定建设学科的高校")
    parser.add_argument("--data", default=str(DEFAULT_DATA), help="CSV 数据路径")
    parser.add_argument("--format", "-f", choices=["table", "json"], default="table")
    parser.add_argument("--limit", type=int, default=50,
                        help="最多显示多少条，默认 50；0 表示不限制")
    args = parser.parse_args()

    if not any([args.school, args.subject, args.province, args.self_determined]):
        parser.print_help()
        print("\n请至少指定一个查询条件。")
        raise SystemExit(1)

    rows = filter_rows(load_rows(args.data), args)
    limited = rows if args.limit == 0 else rows[:args.limit]

    if args.format == "json":
        print(json.dumps(limited, ensure_ascii=False, indent=2))
    else:
        print(format_table(limited))
        print(f"\n共匹配 {len(rows)} 条；当前显示 {len(limited)} 条")
        if limited:
            print(get_source_footer(limited))


if __name__ == "__main__":
    main()
