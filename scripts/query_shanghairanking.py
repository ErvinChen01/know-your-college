#!/usr/bin/env python3
"""
软科院校查询工具 v2
从 shanghairanking.cn/institution 查询院校详细信息。

数据源：
  1. 院校列表 payload.js → 基础信息（名称、省市、排名、标签等）
  2. 院校详情 payload.js → 满意度、优势专业、优势学科、校园环境等

用法:
  python scripts/query_shanghairanking.py --name 清华大学
  python scripts/query_shanghairanking.py --name 清华 --all
  python scripts/query_shanghairanking.py --name 北京大学 --format json
  python scripts/query_shanghairanking.py --name 清华 --refresh
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# ── 配置 ────────────────────────────────────────────────────────────────────
BASE_URL = "https://www.shanghairanking.cn"
INSTITUTION_URL = f"{BASE_URL}/institution"
BASE_DIR = Path(__file__).parent.parent
DEFAULT_CACHE_DIR = BASE_DIR / ".cache" / "shanghairanking"
CACHE_TTL = 86400  # 24 小时


class ShanghairankingError(RuntimeError):
    """Raised when remote Shanghairanking data cannot be fetched or parsed."""


# ── HTTP 下载（通过 Node.js）────────────────────────────────────────────────

def _fetch_js():
    """Node.js 下载脚本模板"""
    return r"""
const https = require('https');
const http = require('http');
const url = require('url');
const fs = require('fs');

const targetUrl = process.argv[2];
const referer = process.argv[3] || '';
const outputFile = process.argv[4] || '';
const parsed = url.parse(targetUrl);

const options = {
  hostname: parsed.hostname,
  path: parsed.path || '/',
  headers: {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept-Encoding': 'identity',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
  }
};
if (referer) options.headers['Referer'] = referer;

const doFetch = (fetchUrl, opts) => {
  return new Promise((resolve, reject) => {
    const mod = opts.protocol === 'http:' ? http : https;
    const reqOpts = Object.assign({}, opts);
    mod.get(reqOpts, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
        const redirectUrl = url.resolve(fetchUrl, res.headers.location);
        const parsed2 = url.parse(redirectUrl);
        const opts2 = Object.assign({}, opts, { hostname: parsed2.hostname, path: parsed2.path, protocol: parsed2.protocol });
        doFetch(redirectUrl, opts2).then(resolve).catch(reject);
        return;
      }
      const chunks = [];
      res.on('data', c => chunks.push(c));
      res.on('end', () => resolve(Buffer.concat(chunks)));
    }).on('error', reject);
  });
};

doFetch(targetUrl, options).then(buf => {
  if (outputFile) {
    fs.writeFileSync(outputFile, buf);
    process.exit(0);
  } else {
    process.stdout.write(buf.toString('base64'));
    process.exit(0);
  }
}).catch(e => {
  console.error('ERR:', e.message);
  process.exit(1);
});
"""


def fetch_url_via_node(url, referer=None):
    """用 Node.js 下载 URL 内容，返回 bytes"""
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".js", delete=False, prefix="sra_fetch_")
    tmp.write(_fetch_js())
    tmp.close()
    out_file = tempfile.mktemp(prefix="sra_dl_", suffix=".bin")
    try:
        cmd = ["node", tmp.name, url, referer or "", out_file]
        result = subprocess.run(cmd, capture_output=True, timeout=60)
        if result.returncode != 0:
            stderr = result.stderr.decode("utf-8", errors="replace").strip()
            raise ShanghairankingError(f"无法下载 {url}: {stderr or 'Node.js 请求失败'}")
        with open(out_file, "rb") as f:
            return f.read()
    except FileNotFoundError as exc:
        raise ShanghairankingError("未找到 node 命令，无法抓取软科 Nuxt payload") from exc
    except subprocess.TimeoutExpired as exc:
        raise ShanghairankingError(f"下载超时：{url}") from exc
    finally:
        os.unlink(tmp.name)
        if os.path.exists(out_file):
            os.unlink(out_file)


def extract_payload_url(html_bytes, path_prefix="institution"):
    """从页面 HTML 中提取 payload.js URL"""
    html = html_bytes.decode("utf-8", errors="replace")
    m = re.search(rf'(?:src|href)="(/_nuxt/static/\d+/{path_prefix}/[^"]*state\.js)"', html)
    if m:
        return BASE_URL + m.group(1).replace("/state.js", "/payload.js")
    return None


def parse_payload_via_node(payload_bytes):
    """用 Node.js 执行 Nuxt payload，返回解析后的数据"""
    tmp = tempfile.NamedTemporaryFile(mode="wb", suffix=".js", delete=False, prefix="sra_payload_")
    tmp.write(payload_bytes)
    tmp.close()
    node_script = r"""
var __captured;
var __NUXT_JSONP__ = function(p, fn) { __captured = fn; };
var fs = require('fs');
var src = fs.readFileSync(process.argv[2], 'utf8');
eval(src);
var d = __captured;
if (!d) { console.error('NO_DATA'); process.exit(1); }
console.log(JSON.stringify(d));
"""
    tmp_node = tempfile.NamedTemporaryFile(mode="w", suffix=".js", delete=False, prefix="sra_parse_")
    tmp_node.write(node_script)
    tmp_node.close()
    try:
        result = subprocess.run(
            ["node", tmp_node.name, tmp.name],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode != 0:
            return None
        return json.loads(result.stdout)
    finally:
        os.unlink(tmp.name)
        os.unlink(tmp_node.name)


# ── 数据加载 ────────────────────────────────────────────────────────────────

def download_list(cache_dir=DEFAULT_CACHE_DIR):
    """下载院校列表"""
    print("正在获取院校列表...", file=sys.stderr)
    html_bytes = fetch_url_via_node(INSTITUTION_URL)

    payload_url = extract_payload_url(html_bytes, "institution")
    if not payload_url:
        raise ShanghairankingError("无法从软科院校列表页提取 payload URL")

    payload_bytes = fetch_url_via_node(payload_url, referer=INSTITUTION_URL)
    if not payload_bytes or b"__NUXT_JSONP__" not in payload_bytes:
        raise ShanghairankingError("软科院校列表 payload.js 数据无效")

    parsed = parse_payload_via_node(payload_bytes)
    if not parsed:
        raise ShanghairankingError("软科院校列表 payload.js 数据解析失败")

    univ_list = parsed.get("data", [{}])[0].get("univList", [])

    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_data = {"cached_at": int(time.time()), "count": len(univ_list), "data": univ_list}
    with open(cache_dir / "institution_list.json", "w", encoding="utf-8") as f:
        json.dump(cache_data, f, ensure_ascii=False)

    print(f"已缓存 {len(univ_list)} 所院校", file=sys.stderr)
    return univ_list


def load_list(force_refresh=False, cache_dir=DEFAULT_CACHE_DIR):
    """加载院校列表（优先缓存）"""
    cache_file = Path(cache_dir) / "institution_list.json"
    if not force_refresh and cache_file.exists():
        age = int(time.time()) - int(cache_file.stat().st_mtime)
        if age < CACHE_TTL:
            with open(cache_file, "r", encoding="utf-8") as f:
                return json.load(f)["data"]
    return download_list(cache_dir=cache_dir)


def download_detail(up):
    """下载单个院校详情"""
    detail_url = f"{BASE_URL}/institution/{up}"
    html_bytes = fetch_url_via_node(detail_url)
    if not html_bytes:
        return None

    payload_url = extract_payload_url(html_bytes, f"institution/{up}")
    if not payload_url:
        # Try generic pattern
        html = html_bytes.decode("utf-8", errors="replace")
        m = re.search(r'src="(/_nuxt/static/\d+/institution/[^"]+/state\.js)"', html)
        if m:
            payload_url = BASE_URL + m.group(1).replace("/state.js", "/payload.js")
        else:
            return None

    payload_bytes = fetch_url_via_node(payload_url, referer=detail_url)
    if not payload_bytes or b"__NUXT_JSONP__" not in payload_bytes:
        return None

    parsed = parse_payload_via_node(payload_bytes)
    return parsed


def load_detail(up, force_refresh=False, cache_dir=DEFAULT_CACHE_DIR):
    """加载院校详情（优先缓存）"""
    detail_cache_dir = Path(cache_dir) / "details"
    detail_cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = detail_cache_dir / f"{up}.json"

    if not force_refresh and cache_file.exists():
        age = int(time.time()) - int(cache_file.stat().st_mtime)
        if age < CACHE_TTL:
            with open(cache_file, "r", encoding="utf-8") as f:
                return json.load(f)

    data = download_detail(up)
    if data:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    return data


# ── 搜索 ────────────────────────────────────────────────────────────────────

def search_institutions(data, keyword, exact=False):
    keyword = keyword.strip()
    results = []
    for u in data:
        name_cn = u.get("nameCn", "")
        name_en = u.get("nameEn", "")
        if exact:
            if keyword == name_cn or keyword.lower() == name_en.lower():
                results.append(u)
        else:
            if keyword in name_cn or keyword.lower() in name_en.lower():
                results.append(u)
    return results


# ── 格式化输出 ──────────────────────────────────────────────────────────────

def format_basic(u):
    """基础信息"""
    return {
        "学校名称": u.get("nameCn", ""),
        "英文名称": u.get("nameEn", ""),
        "所在省市": u.get("provinceShort", ""),
        "城市": u.get("cityName", ""),
        "办学类型": u.get("categoryName", ""),
        "办学层次": u.get("level", ""),
        "主管部门": u.get("adminType", ""),
        "软科排名": u.get("rankBcur", ""),
        "标签": u.get("tags") or [],
        "是否职业大学": u.get("isVocational", False),
        "院校代码": u.get("univCode", ""),
        "详情页": f"{BASE_URL}/institution/{u.get('up', '')}",
    }


def format_satisfaction(d):
    """满意度信息"""
    univ_sat = d.get("univSatis", {})
    satis_list = d.get("satisList", [])
    adva_data = d.get("advaData", [])

    # 优势项目（前10%）
    advantages = []
    for item in adva_data:
        advantages.append({
            "项目": item.get("name", ""),
            "满意度": item.get("satisRatio", ""),
            "排名": item.get("percentileOrder", ""),
        })

    # 分类满意度
    categories = []
    for cat in satis_list:
        cat_name = cat.get("name", "")
        details = cat.get("detail", [])
        # 跳过第一个汇总项（name 和 category 相同）
        items = []
        for item in details:
            if item.get("satisRatio"):
                items.append({
                    "项目": item.get("name", ""),
                    "满意度": item.get("satisRatio", ""),
                    "排名": item.get("percentileOrder", ""),
                })
        if items:
            categories.append({"分类": cat_name, "详情": items})

    title = univ_sat.get("title", "软科中国大学生满意度调查")
    return {
        "标题": title,
        "优势项目（前10%）": advantages,
        "分类满意度": categories,
    }


def format_majors(d):
    """软科中国大学专业排名"""
    bcmr = d.get("bcmrData", {})
    counts = bcmr.get("bcmrCount", [])
    count_map = {c.get("title", "").strip(): c.get("value", "") for c in counts}

    # 优势专业（A 级）
    major_adva = bcmr.get("majorAdva", [])
    advantages = []
    for m in major_adva:
        grade = m.get("grade", "")
        if not grade.startswith("A"):
            continue
        advantages.append({
            "专业名称": m.get("name", ""),
            "等级": m.get("grade", ""),
            "全国排名": m.get("ranking", ""),
        })

    # 全部上榜专业
    major_all = bcmr.get("majorAll", [])
    all_majors = []
    if major_all:
        # 第一个 category 是 "全部"
        for m in major_all[0].get("children", []):
            if m.get("grade"):
                all_majors.append({
                    "专业名称": m.get("name", ""),
                    "等级": m.get("grade", ""),
                    "全国排名": m.get("ranking", ""),
                })

    return {
        "统计": count_map,
        "优势专业（A级）": advantages,
        "全部上榜专业": all_majors,
    }


def format_subjects(d):
    """软科中国最好学科排名"""
    bcsr = d.get("bcsrData", {})
    counts = bcsr.get("bcsrCount", [])
    count_map = {c.get("title", "").strip().replace("\n", " "): c.get("value", "") for c in counts}

    # 优势学科
    subj_adva = bcsr.get("subjAdva", [])
    advantages = []
    for s in subj_adva:
        advantages.append({
            "学科名称": s.get("name", ""),
            "全国排名": s.get("ranking", ""),
            "层次": s.get("rankTopLevel", ""),
        })

    # 按学科门类分组
    subj_cat = bcsr.get("subjCategory", [])
    by_category = []
    for cat in subj_cat:
        subjects = []
        for s in cat.get("subj", []):
            subjects.append({
                "学科名称": s.get("name", ""),
                "全国排名": s.get("ranking", ""),
                "层次": s.get("rankTopLevel", ""),
            })
        if subjects:
            by_category.append({"学科门类": cat.get("name", ""), "学科": subjects})

    return {
        "统计": count_map,
        "优势学科": advantages,
        "按学科门类": by_category,
    }


def format_record(u, detail_data=None):
    """格式化完整记录"""
    result = format_basic(u)

    if detail_data:
        d = detail_data.get("data", [{}])[0] if detail_data.get("data") else {}
        result["院校满意度"] = format_satisfaction(d)
        result["软科专业排名"] = format_majors(d)
        result["软科学科排名"] = format_subjects(d)

    return result


# ── 表格打印 ────────────────────────────────────────────────────────────────

def print_basic_table(records):
    if not records:
        print("未找到匹配的院校")
        return
    headers = ["学校名称", "英文名称", "所在省市", "办学类型", "办学层次", "软科排名", "标签"]
    widths = {h: len(h) for h in headers}
    for r in records:
        for h in headers:
            val = r.get(h, "")
            if isinstance(val, list):
                val = " ".join(val)
            widths[h] = max(widths[h], len(str(val)))
    line = " | ".join(h.ljust(widths[h]) for h in headers)
    print(line)
    print("-" * len(line))
    for r in records:
        vals = []
        for h in headers:
            val = r.get(h, "")
            if isinstance(val, list):
                val = " ".join(val)
            vals.append(str(val).ljust(widths[h]))
        print(" | ".join(vals))
    print(f"\n共 {len(records)} 条结果")


def print_detail(record):
    """打印详细信息"""
    # 基础信息
    print("=" * 60)
    print(f"  {record['学校名称']} ({record['英文名称']})")
    print("=" * 60)
    print(f"  所在省市: {record['所在省市']} · {record['城市']}")
    print(f"  办学类型: {record['办学类型']}  |  办学层次: {record['办学层次']}")
    print(f"  主管部门: {record['主管部门']}")
    print(f"  软科排名: {record['软科排名']}")
    tags = record.get("标签", [])
    if tags:
        print(f"  标签: {' '.join(tags)}")
    print(f"  详情页: {record['详情页']}")

    # 满意度
    satis = record.get("院校满意度")
    if satis:
        print(f"\n{'─' * 60}")
        print(f"  📊 {satis.get('标题', '院校满意度')}")
        print(f"{'─' * 60}")

        adva = satis.get("优势项目（前10%）", [])
        if adva:
            print("\n  ★ 满意度优势项目（前10%）:")
            for item in adva:
                print(f"    · {item['项目']}  满意度: {item['满意度']}  排名: {item['排名']}")

        cats = satis.get("分类满意度", [])
        if cats:
            print("\n  分类满意度:")
            for cat in cats:
                print(f"\n    【{cat['分类']}】")
                for item in cat.get("详情", [])[:4]:  # 每类最多显示4项
                    print(f"      · {item['项目']}: {item['满意度']} ({item['排名']})")

    # 专业排名
    majors = record.get("软科专业排名")
    if majors:
        print(f"\n{'─' * 60}")
        print(f"  🎓 软科中国大学专业排名")
        print(f"{'─' * 60}")

        stats = majors.get("统计", {})
        if stats:
            parts = [f"{k}: {v}" for k, v in stats.items()]
            print(f"\n  {' | '.join(parts)}")

        adva_majors = majors.get("优势专业（A级）", [])
        if adva_majors:
            print(f"\n  ★ 优势专业（A级，共 {len(adva_majors)} 个）:")
            for m in adva_majors:
                print(f"    · {m['专业名称']}  等级: {m['等级']}  全国排名: {m['全国排名']}")

    # 学科排名
    subjects = record.get("软科学科排名")
    if subjects:
        print(f"\n{'─' * 60}")
        print(f"  📚 软科中国最好学科排名")
        print(f"{'─' * 60}")

        stats = subjects.get("统计", {})
        if stats:
            parts = [f"{k}: {v}" for k, v in stats.items()]
            print(f"\n  {' | '.join(parts)}")

        adva_subj = subjects.get("优势学科", [])
        if adva_subj:
            print(f"\n  ★ 上榜学科（共 {len(adva_subj)} 个）:")
            for s in adva_subj:
                print(f"    · {s['学科名称']}  排名: {s['全国排名']}  {s['层次']}")

    print(f"\n{'=' * 60}")


# ── 主函数 ──────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="软科院校查询工具 v2",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python scripts/query_shanghairanking.py --name 清华大学
  python scripts/query_shanghairanking.py --name 清华 --all
  python scripts/query_shanghairanking.py --name 北京大学 --format json
  python scripts/query_shanghairanking.py --name 清华大学 --no-detail    # 仅查基础信息
  python scripts/query_shanghairanking.py --refresh
        """
    )
    parser.add_argument("--name", "-n", help="院校名称（支持中英文，模糊匹配）")
    parser.add_argument("--exact", action="store_true", help="精确匹配")
    parser.add_argument("--all", action="store_true", dest="show_all", help="显示所有匹配结果")
    parser.add_argument("--format", "-f", choices=["table", "json", "detail"], default="detail",
                        help="输出格式：table(仅基础表格) / json / detail(详细文本，默认)")
    parser.add_argument("--no-detail", action="store_true", help="不拉取详情页数据（仅基础信息）")
    parser.add_argument("--refresh", action="store_true", help="强制刷新缓存")
    parser.add_argument("--cache-dir", default=str(DEFAULT_CACHE_DIR), help="缓存目录，默认使用仓库内 .cache/shanghairanking")
    args = parser.parse_args()

    if not args.name and not args.refresh:
        parser.print_help()
        sys.exit(0)

    try:
        data = load_list(force_refresh=args.refresh, cache_dir=args.cache_dir)
    except ShanghairankingError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        raise SystemExit(1)

    if args.refresh and not args.name:
        print(f"缓存已刷新，共 {len(data)} 所院校")
        return

    if not args.name:
        return

    results = search_institutions(data, args.name, exact=args.exact)

    if not results:
        print(f"未找到与「{args.name}」匹配的院校")
        return

    # 仅基础信息模式
    if args.no_detail or args.format == "table":
        formatted = [format_basic(u) for u in results]
        if args.format == "json":
            print(json.dumps(formatted, ensure_ascii=False, indent=2))
        else:
            if not args.show_all and len(formatted) > 10:
                print_basic_table(formatted[:10])
                print(f"\n... 还有 {len(formatted) - 10} 条结果，使用 --all 查看全部")
            else:
                print_basic_table(formatted)
        return

    # 详情模式：逐个拉取详情页
    for u in results:
        up = u.get("up", "")
        try:
            detail_data = load_detail(up, force_refresh=args.refresh, cache_dir=args.cache_dir) if not args.no_detail else None
        except ShanghairankingError as exc:
            print(f"错误: {exc}", file=sys.stderr)
            raise SystemExit(1)
        record = format_record(u, detail_data)

        if args.format == "json":
            print(json.dumps(record, ensure_ascii=False, indent=2))
        else:
            print_detail(record)


if __name__ == "__main__":
    main()
