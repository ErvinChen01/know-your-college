#!/usr/bin/env python3
"""
Compare schools using local official/structured data plus optional live
Shanghairanking auxiliary data.

It composes the current institution view, Double First-Class lists,
recommendation-qualification facts, and L3 Shanghairanking data when available.

Usage:
    python3 compare_schools.py --schools "武汉大学,华中科技大学"
    python3 compare_schools.py --schools "浙江大学,宁波大学" --focus-subject 计算机科学与技术
    python3 compare_schools.py --schools "浙江大学,宁波大学" --no-shanghairanking
"""

import argparse
import csv
import json
import sys
from pathlib import Path

from query_shanghairanking import (
    DEFAULT_CACHE_DIR as DEFAULT_SHANGHAIRANKING_CACHE,
    ShanghairankingError,
    format_record as format_shanghairanking_record,
    load_detail as load_shanghairanking_detail,
    load_list as load_shanghairanking_list,
    search_institutions as search_shanghairanking_institutions,
)

BASE_DIR = Path(__file__).parent.parent
DEFAULT_INSTITUTIONS = BASE_DIR / "references" / "institutions.csv"
DEFAULT_UPDATES = BASE_DIR / "references" / "institution-updates.csv"
DEFAULT_DFC = BASE_DIR / "references" / "double-first-class.csv"
DEFAULT_RECOMMENDATION = BASE_DIR / "references" / "postgraduate-recommendation-schools.csv"
SNAPSHOT_AS_OF_DATE = "2025-06-20"
SNAPSHOT_SOURCE_URLS = {
    "普通高等学校": "https://www.moe.gov.cn/jyb_xxgk/s5743/s5744/202506/W020250729615142156867.xls",
    "成人高等学校": "https://www.moe.gov.cn/jyb_xxgk/s5743/s5744/202506/W020250627301230143042.xls",
}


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
        "data_layer": "official_snapshot",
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
        note = f"{row['old_name']} 已更名为 {row['new_name']}。"
    elif row["event_type"] in ("setup", "transfer") and row["old_name"] and row["new_name"]:
        note = f"{row['new_name']} 已由 {row['old_name']} 设置/转设而来。"
    elif row["event_type"] == "setup" and row["new_name"]:
        note = f"{row['new_name']} 已获教育部同意设置。"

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
        "data_layer": "official_update",
        "verification_status": row["verification_status"],
        "effective_status": row["effective_status"],
        "matched_name": name,
        "aliases": aliases,
        "status_note": note,
    }


def build_current_institution_view(snapshot_rows, update_rows):
    normalized_updates = [
        normalize_update(row)
        for row in update_rows
        if row.get("effective_status") == "active"
    ]
    updates_by_code = {
        row["institution_code"]: row
        for row in normalized_updates
        if row.get("institution_code")
    }
    superseded_names = set()
    for row in normalized_updates:
        for name in row.get("aliases", "").replace("、", ";").replace("，", ";").split(";"):
            name = name.strip()
            if name:
                superseded_names.add(name)

    current = []
    used_update_codes = set()
    for row in snapshot_rows:
        normalized = normalize_snapshot(row)
        update = updates_by_code.get(normalized["institution_code"])
        if update:
            update = dict(update)
            update["sequence"] = normalized["sequence"]
            current.append(update)
            used_update_codes.add(update["institution_code"])
            continue
        if normalized["name"] in superseded_names:
            continue
        current.append(normalized)

    for row in normalized_updates:
        if row.get("institution_code") not in used_update_codes:
            current.append(row)
    return current


def aliases(row):
    return [name.strip() for name in (row.get("aliases") or "").replace("、", ";").replace("，", ";").split(";") if name.strip()]


def institution_score(row, query):
    names = [row.get("name", ""), row.get("matched_name", "")] + aliases(row)
    if query in names:
        return 0
    if any(name and (query == name or name == query) for name in names):
        return 1
    if any(name and (query in name or name in query) for name in names):
        return 2
    return 99


def find_institution(rows, query):
    matches = [row for row in rows if institution_score(row, query) < 99]
    matches.sort(key=lambda row: (institution_score(row, query), row.get("school_type") != "普通高等学校"))
    return matches[0] if matches else None


def find_dfc(rows, institution, query):
    """Find DFC data, preferring the second round (latest)."""
    if institution and institution.get("institution_code"):
        # Prefer second round first
        for row in rows:
            if row.get("institution_code") == institution["institution_code"] and row.get("round") == "第二轮":
                return row
        # Fallback: any round
        for row in rows:
            if row.get("institution_code") == institution["institution_code"]:
                return row
    for row in rows:
        names = [row.get("school_name", ""), row.get("current_school_name", "")]
        names.extend([name.strip() for name in (row.get("aliases") or "").split(";") if name.strip()])
        if any(query in name or name in query for name in names if name):
            return row
    return None


def dfc_disciplines(row):
    if not row:
        return ""
    if row.get("is_self_determined") == "1":
        return "自主确定建设学科并自行公布"
    return "、".join(subject for subject in row.get("disciplines", "").split(";") if subject)


def find_recommendation(rows, institution, query):
    if institution and institution.get("institution_code"):
        for row in rows:
            if row.get("institution_code") == institution["institution_code"]:
                return row
    for row in rows:
        name = row.get("school_name", "")
        if name and (query in name or name in query):
            return row
    return None


def find_shanghairanking_row(rows, institution, query):
    if not rows:
        return None
    candidates = []
    if institution:
        candidates.extend([
            institution.get("name", ""),
            institution.get("matched_name", ""),
        ])
        candidates.extend(aliases(institution))
    candidates.append(query)

    for candidate in candidates:
        if not candidate:
            continue
        exact = search_shanghairanking_institutions(rows, candidate, exact=True)
        if exact:
            return exact[0]
    for candidate in candidates:
        if not candidate:
            continue
        fuzzy = search_shanghairanking_institutions(rows, candidate, exact=False)
        if fuzzy:
            return fuzzy[0]
    return None


def truncate_items(items, limit=5):
    return items[:limit] if items else []


def shanghairanking_summary(record):
    if not record:
        return {"available": False, "note": "软科数据暂不可用", "source_level": "L3"}

    majors = record.get("软科专业排名") or {}
    subjects = record.get("软科学科排名") or {}
    satisfaction = record.get("院校满意度") or {}
    satis_adva = satisfaction.get("优势项目（前10%）") or []
    return {
        "available": True,
        "source_level": "L3",
        "rank": record.get("软科排名", ""),
        "tags": record.get("标签") or [],
        "category": record.get("办学类型", ""),
        "level": record.get("办学层次", ""),
        "major_rank_summary": majors.get("统计") or {},
        "top_majors": truncate_items(majors.get("优势专业（A级）") or []),
        "subject_rank_summary": subjects.get("统计") or {},
        "top_subjects": truncate_items(subjects.get("优势学科") or []),
        "satisfaction_summary": truncate_items(satis_adva, 3),
        "detail_url": record.get("详情页", ""),
    }


def load_shanghairanking_record(row, refresh=False, cache_dir=DEFAULT_SHANGHAIRANKING_CACHE):
    if not row:
        return None
    detail_data = load_shanghairanking_detail(
        row.get("up", ""),
        force_refresh=refresh,
        cache_dir=cache_dir,
    )
    return format_shanghairanking_record(row, detail_data)


def focus_subject_note(dfc_row, focus_subject):
    if not focus_subject:
        return "未指定关注学科"
    if not dfc_row:
        return "未命中双一流建设学科；需另查学科评估/本科专业数据"
    if dfc_row.get("is_self_determined") == "1":
        return "该校为自主确定建设学科；需查学校自行公布口径"
    disciplines = [subject for subject in dfc_row.get("disciplines", "").split(";") if subject]
    matches = [subject for subject in disciplines if focus_subject in subject or subject in focus_subject]
    if matches:
        return "命中双一流建设学科：" + "、".join(matches)
    return "未命中双一流建设学科；需另查学科评估/本科专业数据"


def recommendation_note(row):
    if not row:
        return "未命中本地推免资格年度快照"
    return f"是（{row.get('list_year', '2025')}，研招网名单年份快照）"


def format_rank_tags(shanghairanking):
    if not shanghairanking.get("available"):
        return shanghairanking.get("note", "软科数据暂不可用")
    parts = []
    if shanghairanking.get("rank"):
        parts.append(f"排名 {shanghairanking['rank']}")
    if shanghairanking.get("tags"):
        parts.append("标签：" + " ".join(shanghairanking["tags"]))
    if shanghairanking.get("category") or shanghairanking.get("level"):
        parts.append("；".join(v for v in [shanghairanking.get("category"), shanghairanking.get("level")] if v))
    return "；".join(parts) if parts else "软科未提供排名/标签"


def format_named_rank_items(items, name_key):
    if not items:
        return "软科无可展示条目"
    parts = []
    for item in items:
        name = item.get(name_key, "")
        grade = item.get("等级", "")
        ranking = item.get("全国排名", "")
        level = item.get("层次", "")
        extra = " ".join(v for v in [grade, f"排名{ranking}" if ranking else "", level] if v)
        parts.append(f"{name}（{extra}）" if extra else name)
    return "、".join(parts)


def format_satisfaction_items(items):
    if not items:
        return "软科无可展示满意度优势项"
    parts = []
    for item in items:
        name = item.get("项目", "")
        ratio = item.get("满意度", "")
        ranking = item.get("排名", "")
        extra = " ".join(v for v in [ratio, ranking] if v)
        parts.append(f"{name}（{extra}）" if extra else name)
    return "、".join(parts)


def compact_school_record(
    query,
    institution,
    dfc_row,
    recommendation_row,
    focus_subject,
    shanghairanking=None,
):
    shanghairanking = shanghairanking or shanghairanking_summary(None)
    return {
        "query": query,
        "matched": bool(institution),
        "name": institution.get("name", query) if institution else query,
        "province": institution.get("province", "") if institution else "",
        "location": institution.get("location", "") if institution else "",
        "institution_code": institution.get("institution_code", "") if institution else "",
        "department": institution.get("competent_department", "") if institution else "",
        "level": institution.get("education_level", "") if institution else "",
        "school_type": institution.get("school_type", "") if institution else "",
        "status_note": institution.get("status_note", "") if institution else "未在教育部本地当前视图中命中",
        "is_double_first_class": bool(dfc_row),
        "dfc_disciplines": dfc_disciplines(dfc_row) if dfc_row else "未命中双一流名单",
        "focus_subject_note": focus_subject_note(dfc_row, focus_subject),
        "recommendation": recommendation_note(recommendation_row),
        "degree_authorization": "需联网核验教育部/国务院学位委员会年度授权点名单",
        "shanghairanking": shanghairanking,
    }


def sanitize(value):
    return (value or "").replace("|", " ")


def format_markdown(records, focus_subject, include_shanghairanking=True):
    title = " vs ".join(record["name"] for record in records)
    lines = [f"## {title} 对比", ""]
    if focus_subject:
        lines.append(f"关注学科/专业：{focus_subject}")
        lines.append("")

    headers = ["指标"] + [record["name"] for record in records]
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("|" + "|".join(["---"] * len(headers)) + "|")

    rows = [
        ("官方匹配", lambda r: "是" if r["matched"] else "否"),
        ("所在地", lambda r: f"{r['province']}{r['location']}"),
        ("主管部门/层次", lambda r: f"{r['department']} / {r['level']}".strip(" /")),
        ("学校类型", lambda r: r["school_type"]),
        ("学校标识码", lambda r: r["institution_code"]),
        ("双一流", lambda r: "是" if r["is_double_first_class"] else "否"),
        ("建设学科", lambda r: r["dfc_disciplines"]),
    ]
    if include_shanghairanking:
        rows.extend([
            ("软科排名/标签", lambda r: format_rank_tags(r["shanghairanking"])),
            ("软科优势专业", lambda r: format_named_rank_items(r["shanghairanking"].get("top_majors"), "专业名称")),
            ("软科最好学科", lambda r: format_named_rank_items(r["shanghairanking"].get("top_subjects"), "学科名称")),
            ("软科满意度摘要", lambda r: format_satisfaction_items(r["shanghairanking"].get("satisfaction_summary"))),
        ])
    if focus_subject:
        rows.append(("关注学科判断", lambda r: r["focus_subject_note"]))
    rows.extend([
        ("推免资格", lambda r: r["recommendation"]),
        ("硕博授权点", lambda r: r["degree_authorization"]),
        ("身份说明", lambda r: r["status_note"]),
    ])

    for label, getter in rows:
        values = [label] + [sanitize(getter(record)) for record in records]
        lines.append("| " + " | ".join(values) + " |")

    lines.extend([
        "",
        "### 证据与限制",
        "- 学校身份、官方增量和双一流信息来自本地官方结构化数据（L1）。",
        "- 推免资格来自研招网名单年份快照；可作为学校层次扩展证据，不代表当前最新名单、推免率或保研去向。",
        "- 硕博授权点不使用本地快照；需要时应联网核验国务院学位委员会/教育部年度授权点审核、动态调整、撤销和增设名单。",
        "- 分数线、一分一段和投档线不由本对比脚本直接查询；涉及志愿参考时请按用户省份查询省考试院官方入口。",
        "- 就业质量报告、就业去向、城市环境和生活成本不使用本地线索表；需要时应联网核验实际来源。",
    ])
    if include_shanghairanking:
        lines.append("- 软科数据来自实时查询和仓库内缓存（L3），可辅助判断第三方排名、专业/学科表现和满意度样本；不可替代官方身份核验。")
    lines.append("- 该工具不查询远程学科评估接口；如需学科评估，继续使用 `query_discipline.py`。")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="使用本地官方结构化数据对比学校")
    parser.add_argument("--schools", required=True, help="逗号分隔的学校名称，至少 2 所")
    parser.add_argument("--focus-subject", "--focus", dest="focus_subject", help="重点关注的学科/专业名称")
    parser.add_argument("--institutions-data", default=str(DEFAULT_INSTITUTIONS), help="教育部年度名单 CSV 路径")
    parser.add_argument("--updates-data", default=str(DEFAULT_UPDATES), help="教育部官方增量 CSV 路径")
    parser.add_argument("--dfc-data", default=str(DEFAULT_DFC), help="双一流 CSV 路径")
    parser.add_argument("--recommendation-data", default=str(DEFAULT_RECOMMENDATION), help="推免资格高校名单 CSV 路径")
    parser.add_argument("--no-shanghairanking", action="store_true", help="不查询软科实时数据")
    parser.add_argument("--shanghairanking-cache-dir", default=str(DEFAULT_SHANGHAIRANKING_CACHE), help="软科缓存目录")
    parser.add_argument("--refresh-shanghairanking", action="store_true", help="强制刷新软科缓存")
    parser.add_argument("--format", "-f", choices=["markdown", "json"], default="markdown")
    args = parser.parse_args()

    targets = [school.strip() for school in args.schools.split(",") if school.strip()]
    if len(targets) < 2:
        print("至少需要 2 所学校进行对比。", file=sys.stderr)
        raise SystemExit(1)

    institutions = build_current_institution_view(
        load_rows(args.institutions_data),
        load_rows(args.updates_data),
    )
    dfc_rows = load_rows(args.dfc_data)
    recommendation_rows = load_rows(args.recommendation_data)
    shanghairanking_rows = []
    shanghairanking_error = ""
    if not args.no_shanghairanking:
        try:
            shanghairanking_rows = load_shanghairanking_list(
                force_refresh=args.refresh_shanghairanking,
                cache_dir=args.shanghairanking_cache_dir,
            )
        except ShanghairankingError as exc:
            shanghairanking_error = str(exc)

    records = []
    for target in targets:
        institution = find_institution(institutions, target)
        dfc_row = find_dfc(dfc_rows, institution, target)
        recommendation_row = find_recommendation(recommendation_rows, institution, target)
        shanghairanking = shanghairanking_summary(None)
        if shanghairanking_error:
            shanghairanking["note"] = f"软科数据暂不可用：{shanghairanking_error}"
        elif not args.no_shanghairanking:
            shanghairanking_row = find_shanghairanking_row(shanghairanking_rows, institution, target)
            try:
                shanghairanking = shanghairanking_summary(
                    load_shanghairanking_record(
                        shanghairanking_row,
                        refresh=args.refresh_shanghairanking,
                        cache_dir=args.shanghairanking_cache_dir,
                    )
                )
            except ShanghairankingError as exc:
                shanghairanking = shanghairanking_summary(None)
                shanghairanking["note"] = f"软科数据暂不可用：{exc}"
        records.append(compact_school_record(
            target,
            institution,
            dfc_row,
            recommendation_row,
            args.focus_subject,
            shanghairanking,
        ))

    if args.format == "json":
        print(json.dumps(records, ensure_ascii=False, indent=2))
        return

    print(format_markdown(records, args.focus_subject, not args.no_shanghairanking))


if __name__ == "__main__":
    main()
