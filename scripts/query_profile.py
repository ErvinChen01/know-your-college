#!/usr/bin/env python3
"""
Query the user profile and preference sections from a case snapshot.

Usage:
    python3 scripts/query_profile.py --name 2026-江苏
"""

import argparse
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CASE_DIR = BASE_DIR / "cases"
PROFILE_SECTIONS = {"用户画像", "目标偏好"}


def matching_cases(case_dir, query):
    files = sorted(path for path in Path(case_dir).glob("*.md") if path.is_file())
    return [path for path in files if query in path.stem or query in path.name]


def parse_profile(path):
    data = {"file": str(path), "name": path.stem}
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            continue
        if current in PROFILE_SECTIONS and line.startswith("- ") and "：" in line:
            key, value = line[2:].split("：", 1)
            data[key.strip()] = value.strip()
    return data


def print_table(row):
    if not row:
        print("未找到画像。")
        return
    print("| 字段 | 内容 |")
    print("|---|---|")
    for key, value in row.items():
        if key in {"file", "name"}:
            continue
        print(f"| {key} | {(value or '').replace('|', ' ')} |")


def main():
    parser = argparse.ArgumentParser(description="查询选校案例中的用户画像和目标偏好")
    parser.add_argument("--name", required=True, help="按案例文件名包含匹配")
    parser.add_argument("--case-dir", default=str(DEFAULT_CASE_DIR), help="案例目录，默认 cases/")
    parser.add_argument("--format", "-f", choices=["table", "json"], default="table")
    args = parser.parse_args()

    matches = matching_cases(args.case_dir, args.name)
    if not matches:
        raise SystemExit("未找到匹配案例。")
    if len(matches) > 1:
        print("匹配到多个案例，请缩小 --name：")
        for path in matches:
            print(f"- {path}")
        raise SystemExit(1)

    profile = parse_profile(matches[0])
    if args.format == "json":
        print(json.dumps(profile, ensure_ascii=False, indent=2))
        return
    print_table(profile)


if __name__ == "__main__":
    main()
