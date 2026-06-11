#!/usr/bin/env python3
"""
Query China's 4th Round Discipline Evaluation data from cingta.com.
Data source: 教育部学位与研究生教育发展中心 (CDGDC)
URL: https://www.cingta.com/opendata/detail/191

Usage:
    python3 query_discipline.py --school <学校名称> [--subject <学科名称>]
    python3 query_discipline.py --subject <学科名称> [--top <N>]
    python3 query_discipline.py --list-subjects

Examples:
    python3 query_discipline.py --school 温州大学
    python3 query_discipline.py --school 温州大学 --subject 计算机科学与技术
    python3 query_discipline.py --subject 数学 --top 20
    python3 query_discipline.py --list-subjects
"""

import argparse
import json
import sys
import urllib.request
import urllib.error

API_URL = "https://www.cingta.com/api/grpc/query_component.Qc/Detail"
INDEX_ID = 191
PAGE_SIZE = 100  # Max per page

# All available disciplines from the 4th round evaluation
ALL_DISCIPLINES = {
    "哲学": ["哲学"],
    "经济学": ["理论经济学", "应用经济学"],
    "法学": ["法学", "政治学", "社会学", "民族学", "马克思主义理论"],
    "教育学": ["教育学", "心理学", "体育学"],
    "文学": ["中国语言文学", "外国语言文学", "新闻传播学"],
    "历史学": ["考古学", "中国史", "世界史"],
    "理学": ["数学", "物理学", "化学", "天文学", "地理学", "大气科学",
             "海洋科学", "地球物理学", "地质学", "生物学", "系统科学",
             "科学技术史", "生态学", "统计学"],
    "工学": ["力学", "机械工程", "光学工程", "仪器科学与技术", "材料科学与工程",
             "冶金工程", "动力工程及工程热物理", "电气工程", "电子科学与技术",
             "信息与通信工程", "控制科学与工程", "计算机科学与技术", "建筑学",
             "土木工程", "水利工程", "测绘科学与技术", "化学工程与技术",
             "地质资源与地质工程", "矿业工程", "石油与天然气工程", "纺织科学与工程",
             "轻工技术与工程", "交通运输工程", "船舶与海洋工程", "航空宇航科学与技术",
             "兵器科学与技术", "核科学与技术", "农业工程", "林业工程",
             "环境科学与工程", "生物医学工程", "食品科学与工程", "城乡规划学",
             "风景园林学", "软件工程", "安全科学与工程"],
    "农学": ["作物学", "园艺学", "农业资源与环境", "植物保护", "畜牧学",
             "兽医学", "林学", "水产", "草学"],
    "医学": ["基础医学", "临床医学", "口腔医学", "公共卫生与预防医学",
             "中医学", "中西医结合", "药学", "中药学", "护理学"],
    "管理学": ["管理科学与工程", "工商管理", "农林经济管理", "公共管理",
               "图书情报与档案管理"],
    "艺术学": ["艺术学理论", "音乐与舞蹈学", "戏剧与影视学", "美术学"],
    "交叉学科": ["设计学"],
}

# Flat mapping: subject name -> category name
SUBJECT_TO_CATEGORY = {}
for cat, subs in ALL_DISCIPLINES.items():
    for sub in subs:
        SUBJECT_TO_CATEGORY[sub] = cat


def api_call(params):
    """Call the cingta.com Detail API."""
    wrapped = {"json": json.dumps(params)}
    data = json.dumps(wrapped).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Referer": "https://www.cingta.com/opendata/detail/191",
        },
        method="POST",
    )
    resp = urllib.request.urlopen(req, timeout=15)
    return json.loads(resp.read())


def query_all_pages(subject=None):
    """Query all pages of results for a given subject (or all if None)."""
    all_rows = []
    page_no = 1
    total_num = None

    while True:
        params = {
            "pageNo": page_no,
            "pageSize": PAGE_SIZE,
            "indexid": INDEX_ID,
        }
        if subject:
            params["subject"] = subject

        result = api_call(params)
        rows = result.get("table", [])

        if total_num is None:
            total_num = result.get("totalNum", 0)

        all_rows.extend(rows)

        if len(all_rows) >= total_num or not rows:
            break

        page_no += 1

    return all_rows, total_num


def row_to_dict(row):
    """Convert a raw row to a dict using column definitions."""
    labels = ["seq", "entity", "subject", "placetext", "placerate"]
    d = {}
    for i, val in enumerate(row.get("linedata", [])):
        if i < len(labels):
            d[labels[i]] = val
    d["badge"] = row.get("badge", "")
    return d


def search_school(school_name, subject=None):
    """Search for a school's evaluation results."""
    if subject:
        rows, total = query_all_pages(subject)
    else:
        # Query all disciplines and filter by school
        rows, total = query_all_pages(None)

    results = []
    for row in rows:
        d = row_to_dict(row)
        if school_name in d.get("entity", ""):
            results.append(d)

    return results


def search_subject(subject, top=None):
    """Search for a discipline's evaluation results."""
    rows, total = query_all_pages(subject)
    results = [row_to_dict(r) for r in rows]

    if top:
        results = results[:top]

    return results, total


def format_results_table(results, title=""):
    """Format results as a readable table."""
    if not results:
        return "未找到匹配数据。"

    lines = []
    if title:
        lines.append(f"## {title}")
        lines.append("")

    # Header
    header = f"| {'序号':<4} | {'学校':<16} | {'学科':<16} | {'结果':<6} | {'排名占比':<12} |"
    sep = f"|{'-'*6}|{'-'*18}|{'-'*18}|{'-'*8}|{'-'*14}|"
    lines.append(header)
    lines.append(sep)

    for r in results:
        seq = r.get("seq", "")
        entity = r.get("entity", "")
        subject = r.get("subject", "")
        place = r.get("placetext", "")
        rate = r.get("placerate", "")
        lines.append(f"| {seq:<4} | {entity:<16} | {subject:<16} | {place:<6} | {rate:<12} |")

    return "\n".join(lines)


def list_subjects():
    """List all available disciplines."""
    lines = ["# 教育部第四轮学科评估 — 学科列表\n"]
    for category, subjects in ALL_DISCIPLINES.items():
        lines.append(f"### {category}")
        for s in subjects:
            lines.append(f"- {s}")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="查询教育部第四轮学科评估数据",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--school", "-s", help="学校名称（模糊匹配）")
    parser.add_argument("--subject", "-sub", help="学科名称（精确匹配，如'计算机科学与技术'）")
    parser.add_argument("--top", "-n", type=int, help="只显示前 N 名")
    parser.add_argument("--list-subjects", action="store_true", help="列出所有可查询的学科")
    parser.add_argument("--format", "-f", choices=["table", "json"], default="table",
                        help="输出格式：table（默认）/ json")
    parser.add_argument("--category", "-c", help="学科门类（如'工学'、'理学'），查询该门类下所有一级学科")

    args = parser.parse_args()

    if args.list_subjects:
        print(list_subjects())
        return

    if not args.school and not args.subject and not args.category:
        parser.print_help()
        print("\n请指定 --school、--subject 或 --category 参数。")
        sys.exit(1)

    # Handle category: expand to all subjects in the category
    if args.category:
        if args.category not in ALL_DISCIPLINES:
            print(f"未知的学科门类：{args.category}")
            print(f"可选：{', '.join(ALL_DISCIPLINES.keys())}")
            sys.exit(1)
        subjects = ALL_DISCIPLINES[args.category]
        all_results = []
        total_count = 0
        for subj in subjects:
            results, total = search_subject(subj)
            total_count += total
            if args.school:
                for r in results:
                    if args.school in r.get("entity", ""):
                        all_results.append(r)
            else:
                if args.top:
                    all_results.extend(results[:args.top])
                else:
                    all_results.extend(results)

        if args.school:
            title = f"{args.school} — {args.category} 学科评估结果"
        else:
            title = f"{args.category} 学科评估结果（共 {total_count} 条）"
    elif args.school and args.subject:
        results = search_school(args.school, args.subject)
        title = f"{args.school} — {args.subject} 评估结果"
        all_results = results
    elif args.school:
        results = search_school(args.school)
        title = f"{args.school} — 全部学科评估结果"
        all_results = results
    elif args.subject:
        all_results, total = search_subject(args.subject, args.top)
        title = f"{subject} 评估结果" if (subject := args.subject) else ""
        if args.top:
            title += f"（前 {args.top} 名 / 共 {total} 条）"
        else:
            title += f"（共 {total} 条）"

    if args.format == "json":
        print(json.dumps(all_results, ensure_ascii=False, indent=2))
    else:
        print(format_results_table(all_results, title))
        if all_results:
            print(f"\n共 {len(all_results)} 条结果")


if __name__ == "__main__":
    main()
