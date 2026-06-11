#!/usr/bin/env python3
"""
Generate a compact handoff report from a college-selection case snapshot.

Usage:
    python3 scripts/report_case.py --name 2026-江苏
"""

import argparse
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CASE_DIR = BASE_DIR / "cases"


REPORT_SECTIONS = [
    "基本信息",
    "用户画像",
    "目标偏好",
    "候选学校",
    "证据快照",
    "风险假设",
    "下一步",
]


def matching_cases(case_dir, query):
    files = sorted(path for path in Path(case_dir).glob("*.md") if path.is_file())
    if not query:
        return files
    return [path for path in files if query in path.stem or query in path.name]


def extract_sections(text):
    sections = {}
    current = None
    buffer = []
    for line in text.splitlines():
        if line.startswith("## "):
            if current:
                sections[current] = "\n".join(buffer).strip()
            current = line[3:].strip()
            buffer = []
        elif current:
            buffer.append(line)
    if current:
        sections[current] = "\n".join(buffer).strip()
    return sections


def render_report(path):
    sections = extract_sections(path.read_text(encoding="utf-8"))
    lines = [
        f"# 选校咨询报告：{path.stem}",
        "",
        "说明：本报告由本地案例快照整理生成；案例内容只记录用户偏好、已查证据和待核验项，不替代官方事实来源。",
    ]
    for title in REPORT_SECTIONS:
        content = sections.get(title, "")
        if content:
            lines.extend(["", f"## {title}", "", content])
    return "\n".join(lines).rstrip() + "\n"


def main():
    parser = argparse.ArgumentParser(description="从选校状态快照生成交付报告")
    parser.add_argument("--name", required=True, help="按案例文件名包含匹配")
    parser.add_argument("--case-dir", default=str(DEFAULT_CASE_DIR), help="案例目录，默认 cases/")
    args = parser.parse_args()

    matches = matching_cases(args.case_dir, args.name)
    if not matches:
        raise SystemExit("未找到匹配案例。")
    if len(matches) > 1:
        print("匹配到多个案例，请缩小 --name：")
        for path in matches:
            print(f"- {path}")
        raise SystemExit(1)

    print(render_report(matches[0]))


if __name__ == "__main__":
    main()
