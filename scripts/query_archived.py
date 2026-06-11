#!/usr/bin/env python3
"""
Query archived college data from colleges.chat on-demand.
No local storage — fetches search index + page in real time.

Usage:
    python3 query_archived.py <school_name> [keyword]

Examples:
    python3 query_archived.py 宁波大学
    python3 query_archived.py 宁波大学 宿舍
    python3 query_archived.py 宁波大学 食堂
    python3 query_archived.py 宁波大学 全部
"""

import sys
import re
import json
import urllib.request
from typing import Optional

SEARCH_INDEX_URL = "https://colleges.chat/search/search_index.json"
BASE_URL = "https://colleges.chat"

# ─── 1. Fetch helpers ───────────────────────────────────────────────────

def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "know-your-college/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))

def fetch_html(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "know-your-college/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode("utf-8")

# ─── 2. School name → URL mapping ──────────────────────────────────────

def find_school_url(index: dict, school_name: str) -> Optional[str]:
    """Match school name against archived entries in the search index."""
    name = school_name.strip()
    for doc in index["docs"]:
        loc = doc["location"]
        if not loc.startswith("archived/universities/"):
            continue
        title = doc["title"].replace("（已归档）", "").replace("(已归档)", "").strip()
        if title == name:
            return BASE_URL + "/" + loc
    return None

# ─── 3. Parse Q&A from HTML ─────────────────────────────────────────────

def html_to_text(html: str) -> str:
    """Convert article HTML to structured plain text."""
    text = html
    # Remove h1 (school name — we get it from <title>)
    text = re.sub(r'<h1[^>]*>.*?</h1>', '', text, flags=re.DOTALL)
    # Mark h2 boundaries
    text = re.sub(r'<h2[^>]*>', '\n##H2##', text)
    text = re.sub(r'</h2>', '', text)
    # List items
    text = re.sub(r'<li[^>]*>', '\n- ', text)
    text = re.sub(r'</li>', '', text)
    text = re.sub(r'<ul[^>]*>', '\n', text)
    text = re.sub(r'</ul>', '\n', text)
    text = re.sub(r'<ol[^>]*>', '\n', text)
    text = re.sub(r'</ol>', '\n', text)
    # Paragraphs
    text = re.sub(r'<p[^>]*>', '\n', text)
    text = re.sub(r'</p>', '\n', text)
    # Blockquote / details / summary
    text = re.sub(r'<blockquote[^>]*>', '\n', text)
    text = re.sub(r'</blockquote>', '\n', text)
    text = re.sub(r'<details[^>]*>', '\n', text)
    text = re.sub(r'</details>', '\n', text)
    text = re.sub(r'<summary[^>]*>', '', text)
    text = re.sub(r'</summary>', '\n', text)
    # Remove all <a> tags (keep content)
    text = re.sub(r'<a[^>]*>', '', text)
    text = re.sub(r'</a>', '', text)
    # Remove any remaining tags
    text = re.sub(r'<[^>]+>', '', text)
    # HTML entities
    text = text.replace('&para;', '')
    text = text.replace('&amp;', '&')
    text = text.replace('&#160;', ' ')
    text = text.replace('&lt;', '<')
    text = text.replace('&gt;', '>')
    # Collapse blank lines
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text

def parse_qa_from_html(html: str) -> dict:
    """Extract structured Q&A from a colleges.chat archived page."""
    result = {
        "school_name": "",
        "questions": [],  # list of {"question": str, "answers": [{"id": str, "text": str}]}
    }

    # Extract school name from <title>
    title_match = re.search(r"<title>(.+?)</title>", html)
    if title_match:
        result["school_name"] = title_match.group(1).replace(" - 大学生活质量指北", "").strip()

    # Extract article content
    article_match = re.search(
        r'<article class="md-content__inner md-typeset">(.*?)</article>',
        html, re.DOTALL
    )
    if not article_match:
        return result

    text = html_to_text(article_match.group(1))
    lines = text.split('\n')

    current_question = None

    in_free_section = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        # Detect free section boundary
        if "自由补充" in stripped:
            in_free_section = True
            current_question = None
            continue

        # Detect question lines: ##H2##Q: ...?
        q_match = re.match(r'^##H2##Q:\s*(.+?)\?*$', stripped)
        if q_match:
            in_free_section = False
            question_text = q_match.group(1).strip()
            question_text = question_text.rstrip('？?').strip()
            current_question = {"question": question_text, "answers": []}
            result["questions"].append(current_question)
            continue

        # Detect answer lines: Axxxx: content (skip if in free section)
        if not in_free_section:
            a_match = re.match(r'^(A\d+):\s*(.*)', stripped)
            if a_match and current_question is not None:
                answer_id = a_match.group(1)
                answer_text = a_match.group(2).strip()
                if answer_text:
                    current_question["answers"].append({"id": answer_id, "text": answer_text})
                continue

    return result

# ─── 4. Format output ───────────────────────────────────────────────────

# Keyword → related question matching
KEYWORD_MAP = {
    "宿舍": ["宿舍是上床下桌", "宿舍限电", "宿舍楼有洗衣机", "宿舍晚上查寝"],
    "卫浴": ["独立卫浴", "独立浴室", "澡堂"],
    "空调": ["教室和宿舍有没有空调"],
    "食堂": ["食堂价格", "吃出异物"],
    "断电": ["每天断电断网"],
    "断网": ["每天断电断网", "校园网"],
    "网络": ["校园网", "每天断电断网"],
    "热水": ["洗澡热水供应"],
    "外卖": ["允许点外卖"],
    "交通": ["学校交通便利"],
    "门禁": ["门禁情况"],
    "自习": ["通宵自习", "早自习", "晚自习"],
    "跑步": ["跑步打卡", "晨跑"],
    "电脑": ["大一能带电脑"],
    "银行卡": ["给学生发银行卡", "用什么卡"],
    "超市": ["超市怎么样"],
    "快递": ["收发快递"],
    "共享单车": ["共享单车数目"],
    "电瓶车": ["骑电瓶车", "电池在哪能充电"],
    "寒暑假": ["寒暑假放多久"],
    "小学期": ["寒暑假放多久"],
}

def match_questions(questions: list, keyword: str) -> list:
    """Return questions matching the keyword."""
    matched = []
    # Check keyword map first
    for k, patterns in KEYWORD_MAP.items():
        if k in keyword or keyword in k:
            for q in questions:
                for pat in patterns:
                    if pat in q["question"] and q not in matched:
                        matched.append(q)
                        break

    # Direct substring match
    for q in questions:
        if keyword in q["question"] and q not in matched:
            matched.append(q)

    # If still no match, search in answer texts
    if not matched:
        for q in questions:
            for a in q["answers"]:
                if keyword in a["text"] and q not in matched:
                    matched.append(q)
                    break

    return matched

def format_output(data: dict, keyword: Optional[str] = None) -> str:
    """Format parsed data for display, optionally filtering by keyword."""
    lines = []
    lines.append(f"## {data['school_name']}")
    lines.append("")

    questions = data["questions"]

    if keyword and keyword != "全部":
        matched = match_questions(questions, keyword)
        if matched:
            lines.append(f"### 筛选关键词：「{keyword}」")
            lines.append("")
            for q in matched:
                lines.append(f"**Q: {q['question']}？**")
                for a in q["answers"]:
                    lines.append(f"- {a['id']}: {a['text']}")
                lines.append("")
        else:
            lines.append(f"未找到与「{keyword}」相关的问题。")
            lines.append("")
            lines.append("可用问题列表：")
            for q in questions:
                lines.append(f"- Q: {q['question']}？")
    else:
        for q in questions:
            lines.append(f"**Q: {q['question']}？**")
            for a in q["answers"]:
                lines.append(f"- {a['id']}: {a['text']}")
            lines.append("")

    lines.append("---")
    lines.append(f"数据来源：{data['school_name']}已归档页面（colleges.chat）")
    lines.append("⚠️ 内容来源于问卷收集，仅供参考，请自行核实。")

    return "\n".join(lines)

# ─── Main ───────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    school_name = sys.argv[1]
    keyword = sys.argv[2] if len(sys.argv) > 2 else None

    # Step 1: Fetch search index
    print(f"[1/3] 获取搜索索引...", file=sys.stderr)
    try:
        index = fetch_json(SEARCH_INDEX_URL)
    except Exception as e:
        print(f"❌ 获取搜索索引失败: {e}", file=sys.stderr)
        sys.exit(1)

    # Step 2: Find school URL
    print(f"[2/3] 查找学校：{school_name}...", file=sys.stderr)
    url = find_school_url(index, school_name)
    if not url:
        print(f"❌ 未找到学校「{school_name}」的已归档数据。", file=sys.stderr)
        print("提示：请确认学校名正确，且该学校已在 colleges.chat 归档。", file=sys.stderr)
        sys.exit(1)
    print(f"  → {url}", file=sys.stderr)

    # Step 3: Fetch & parse page
    print(f"[3/3] 抓取页面并解析...", file=sys.stderr)
    try:
        html = fetch_html(url)
    except Exception as e:
        print(f"❌ 抓取页面失败: {e}", file=sys.stderr)
        sys.exit(1)

    data = parse_qa_from_html(html)

    # Output
    output = format_output(data, keyword)
    print(output)

if __name__ == "__main__":
    main()
