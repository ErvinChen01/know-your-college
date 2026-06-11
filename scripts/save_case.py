#!/usr/bin/env python3
"""
Create a local college-selection case snapshot from the Markdown template.

Usage:
    python3 scripts/save_case.py --name 2026-江苏-580分-计算机 --province 江苏 --year 2026 --score 580 --major 计算机
    python3 scripts/save_case.py --name 测试案例 --case-dir /tmp/cases --force
"""

import argparse
from datetime import date
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CASE_DIR = BASE_DIR / "cases"
DEFAULT_TEMPLATE = DEFAULT_CASE_DIR / "选校状态模板.md"


def clean_filename(value):
    cleaned = (value or "").strip().replace(" ", "-")
    for char in '/\\:*?"<>|':
        cleaned = cleaned.replace(char, "-")
    return cleaned.strip(".-") or f"case-{date.today().isoformat()}"


def fill_template(text, args):
    today = date.today().isoformat()
    replacements = {
        "- 创建日期：": f"- 创建日期：{today}",
        "- 更新日期：": f"- 更新日期：{today}",
        "- 咨询目标：": f"- 咨询目标：{args.goal or ''}",
        "- 省份：": f"- 省份：{args.province or ''}",
        "- 年份：": f"- 年份：{args.year or ''}",
        "- 科类：": f"- 科类：{args.category or ''}",
        "- 批次：": f"- 批次：{args.batch or ''}",
        "- 分数：": f"- 分数：{args.score or ''}",
        "- 位次：": f"- 位次：{args.rank or ''}",
        "- 选科：": f"- 选科：{args.subjects or ''}",
        "- 城市偏好：": f"- 城市偏好：{args.city_preference or ''}",
        "- 专业方向：": f"- 专业方向：{args.major or ''}",
    }
    for old, new in replacements.items():
        text = text.replace(old, new, 1)
    return text


def main():
    parser = argparse.ArgumentParser(description="从模板创建选校状态快照")
    parser.add_argument("--name", required=True, help="案例文件名，不需要 .md 后缀")
    parser.add_argument("--goal", help="咨询目标")
    parser.add_argument("--province", help="省份")
    parser.add_argument("--year", help="年份")
    parser.add_argument("--category", help="科类，如 普通类、物理类、历史类")
    parser.add_argument("--batch", help="批次")
    parser.add_argument("--score", help="分数")
    parser.add_argument("--rank", help="位次")
    parser.add_argument("--subjects", help="选科")
    parser.add_argument("--city-preference", help="城市偏好")
    parser.add_argument("--major", help="专业方向")
    parser.add_argument("--case-dir", default=str(DEFAULT_CASE_DIR), help="案例目录，默认 cases/")
    parser.add_argument("--template", default=str(DEFAULT_TEMPLATE), help="模板路径")
    parser.add_argument("--force", action="store_true", help="允许覆盖同名案例")
    args = parser.parse_args()

    template_path = Path(args.template)
    if not template_path.exists():
        raise SystemExit(f"模板不存在：{template_path}")

    case_dir = Path(args.case_dir)
    case_dir.mkdir(parents=True, exist_ok=True)
    output_path = case_dir / f"{clean_filename(args.name)}.md"
    if output_path.exists() and not args.force:
        raise SystemExit(f"案例已存在：{output_path}；如需覆盖请加 --force")

    text = fill_template(template_path.read_text(encoding="utf-8"), args)
    output_path.write_text(text, encoding="utf-8")
    print(f"已创建：{output_path}")


if __name__ == "__main__":
    main()
