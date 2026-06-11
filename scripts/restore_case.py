#!/usr/bin/env python3
"""
List or print local college-selection case snapshots.

Usage:
    python3 scripts/restore_case.py --list
    python3 scripts/restore_case.py --name 2026-江苏
"""

import argparse
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CASE_DIR = BASE_DIR / "cases"


def case_files(case_dir):
    return sorted(path for path in Path(case_dir).glob("*.md") if path.is_file())


def matching_cases(case_dir, query):
    files = case_files(case_dir)
    if not query:
        return files
    return [path for path in files if query in path.stem or query in path.name]


def summarize(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    summary = {"file": str(path), "name": path.stem}
    for line in lines:
        if line.startswith("- 咨询目标："):
            summary["goal"] = line.split("：", 1)[1].strip()
        elif line.startswith("- 省份："):
            summary["province"] = line.split("：", 1)[1].strip()
        elif line.startswith("- 年份："):
            summary["year"] = line.split("：", 1)[1].strip()
        elif line.startswith("- 科类："):
            summary["category"] = line.split("：", 1)[1].strip()
        elif line.startswith("- 分数："):
            summary["score"] = line.split("：", 1)[1].strip()
        elif line.startswith("- 位次："):
            summary["rank"] = line.split("：", 1)[1].strip()
    return summary


def print_table(rows):
    if not rows:
        print("未找到案例。")
        return
    print("| 案例 | 省份 | 年份 | 科类 | 分数 | 位次 | 目标 |")
    print("|---|---|---|---|---|---|---|")
    for row in rows:
        print(
            "| {name} | {province} | {year} | {category} | {score} | {rank} | {goal} |".format(
                name=row.get("name", ""),
                province=row.get("province", ""),
                year=row.get("year", ""),
                category=row.get("category", ""),
                score=row.get("score", ""),
                rank=row.get("rank", ""),
                goal=(row.get("goal", "") or "").replace("|", " "),
            )
        )


def main():
    parser = argparse.ArgumentParser(description="恢复或列出选校状态快照")
    parser.add_argument("--name", help="按案例文件名包含匹配")
    parser.add_argument("--list", action="store_true", help="只列出案例摘要")
    parser.add_argument("--case-dir", default=str(DEFAULT_CASE_DIR), help="案例目录，默认 cases/")
    parser.add_argument("--format", "-f", choices=["table", "json", "markdown"], default="markdown")
    args = parser.parse_args()

    matches = matching_cases(args.case_dir, args.name)
    if args.list or not args.name:
        rows = [summarize(path) for path in matches]
        if args.format == "json":
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            print_table(rows)
        return

    if not matches:
        raise SystemExit("未找到匹配案例。")
    if len(matches) > 1:
        print("匹配到多个案例，请缩小 --name：")
        print_table([summarize(path) for path in matches])
        raise SystemExit(1)

    path = matches[0]
    if args.format == "json":
        print(json.dumps({"file": str(path), "content": path.read_text(encoding="utf-8")}, ensure_ascii=False, indent=2))
        return
    print(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
