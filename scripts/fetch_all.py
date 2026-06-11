#!/usr/bin/env python3
"""info-radar 统一抓取器：三源 → 统一 schema → 快照 JSON。

源适配器（仿 TrendRadar / PrismFlowAgent 插件模式，每源一个函数，输出统一 item）：
  - hf_papers     HuggingFace Daily Papers（官方 JSON API）
  - gh_trending   GitHub Trending（页面解析，官方无 API）
  - producthunt   Product Hunt（公开 Atom feed，feed 无票数；升级路径=官方 GraphQL API）

统一 schema：
  {source, title, url, score, summary, published_at, hits[]}
  hits = 命中 config/keywords.json 的兴趣线名称列表（只标记，不过滤）

用法：python3 scripts/fetch_all.py   # 写 public/data/latest.json 和 snapshot-YYYYMMDD.json
"""
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}
CST = timezone(timedelta(hours=8))


def http_get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def load_keywords():
    path = ROOT / "config" / "keywords.json"
    return json.loads(path.read_text(encoding="utf-8"))["lines"]


def match_hits(text, lines):
    text = text.lower()
    hits = []
    for line in lines:
        if any(t.lower() in text for t in line["terms"]):
            hits.append(line["name"])
    return hits


def fetch_hf_papers(lines):
    data = json.loads(http_get("https://huggingface.co/api/daily_papers"))
    items = []
    for entry in data:
        p = entry.get("paper") or {}
        title = p.get("title") or entry.get("title") or ""
        if not title:
            continue
        summary = (p.get("summary") or "").replace("\n", " ").strip()
        items.append({
            "source": "hf_papers",
            "title": title.strip(),
            "url": f"https://huggingface.co/papers/{p.get('id', '')}",
            "score": p.get("upvotes") or 0,
            "summary": summary[:500],
            "published_at": (entry.get("publishedAt") or p.get("publishedAt") or "")[:10],
            "hits": match_hits(title + " " + summary, lines),
        })
    items.sort(key=lambda x: x["score"], reverse=True)
    return items


def fetch_gh_trending(lines):
    html = http_get("https://github.com/trending?since=daily")
    items = []
    # 每个仓库块：<article class="Box-row"> ... </article>
    for block in re.findall(r"<article class=\"Box-row\".*?</article>", html, re.S):
        m = re.search(r"<h2[^>]*>.*?href=\"/([^\"]+)\"", block, re.S)
        if not m:
            continue
        repo = m.group(1).strip()
        desc_m = re.search(r"<p class=\"col-9[^\"]*\">\s*(.*?)\s*</p>", block, re.S)
        desc = unescape(re.sub(r"<[^>]+>", "", desc_m.group(1)).strip()) if desc_m else ""
        stars_m = re.search(r"([\d,]+)\s+stars today", block)
        stars_today = int(stars_m.group(1).replace(",", "")) if stars_m else 0
        lang_m = re.search(r"itemprop=\"programmingLanguage\">([^<]+)<", block)
        lang = lang_m.group(1) if lang_m else ""
        summary = (f"[{lang}] " if lang else "") + desc
        items.append({
            "source": "gh_trending",
            "title": repo,
            "url": f"https://github.com/{repo}",
            "score": stars_today,
            "summary": summary[:500],
            "published_at": datetime.now(CST).strftime("%Y-%m-%d"),
            "hits": match_hits(repo + " " + desc, lines),
        })
    items.sort(key=lambda x: x["score"], reverse=True)
    return items


def fetch_producthunt(lines):
    xml_text = http_get("https://www.producthunt.com/feed")
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(xml_text)
    items = []
    for entry in root.findall("a:entry", ns):
        title = (entry.findtext("a:title", default="", namespaces=ns) or "").strip()
        link_el = entry.find("a:link", ns)
        url = link_el.get("href") if link_el is not None else ""
        content = entry.findtext("a:content", default="", namespaces=ns) or ""
        desc = unescape(re.sub(r"<[^>]+>", " ", content))
        desc = re.sub(r"\s+", " ", desc).strip()
        published = (entry.findtext("a:published", default="", namespaces=ns) or "")[:10]
        items.append({
            "source": "producthunt",
            "title": title,
            "url": url,
            "score": None,  # Atom feed 无票数；接官方 GraphQL API 后补
            "summary": desc[:500],
            "published_at": published,
            "hits": match_hits(title + " " + desc, lines),
        })
    return items


CN_FEEDS = [
    ("量子位", "https://www.qbitai.com/feed"),
    ("36氪", "https://36kr.com/feed"),
    ("爱范儿", "https://www.ifanr.com/feed"),
]


def _parse_rss_items(xml_text):
    """RSS 2.0 <item> 解析，返回 (title, link, desc, pubdate) 列表。坏 XML 清洗后重试一次。"""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        cleaned = re.sub(r"&(?!#?\w+;)", "&amp;", xml_text)
        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", cleaned)
        root = ET.fromstring(cleaned)
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = item.findtext("description") or ""
        desc = unescape(re.sub(r"<[^>]+>", " ", desc))
        desc = re.sub(r"\s+", " ", desc).strip()
        pub = item.findtext("pubDate") or ""
        out.append((title, link, desc, pub))
    return out


def fetch_cn_news(lines):
    """国内科技/AI 资讯：多个中文 RSS 合并，按发布时间倒序。单 feed 失败跳过。"""
    items = []
    for site, url in CN_FEEDS:
        try:
            for title, link, desc, pub in _parse_rss_items(http_get(url))[:15]:
                if not title:
                    continue
                try:
                    from email.utils import parsedate_to_datetime
                    dt = parsedate_to_datetime(pub).astimezone(CST)
                    published, sort_key = dt.strftime("%Y-%m-%d"), dt.isoformat()
                except Exception:
                    published, sort_key = "", ""
                items.append({
                    "source": "cn_news",
                    "title": f"[{site}] {title}",
                    "url": link,
                    "score": None,
                    "summary": desc[:300],
                    "published_at": published,
                    "hits": match_hits(title + " " + desc, lines),
                    "_sort": sort_key,
                })
        except Exception as e:
            print(f"[warn] cn feed {site}: {e}", file=sys.stderr)
    items.sort(key=lambda x: x.pop("_sort"), reverse=True)
    return items


ADAPTERS = {
    "hf_papers": fetch_hf_papers,
    "gh_trending": fetch_gh_trending,
    "producthunt": fetch_producthunt,
    "cn_news": fetch_cn_news,
}


def main():
    lines = load_keywords()
    snapshot = {
        "generated_at": datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S +0800"),
        "sources": {},
        "errors": {},
    }
    for name, fn in ADAPTERS.items():
        try:
            snapshot["sources"][name] = fn(lines)
            print(f"[ok] {name}: {len(snapshot['sources'][name])} items", file=sys.stderr)
        except Exception as e:  # 单源失败不拖垮整体，错误入快照便于前端提示
            snapshot["sources"][name] = []
            snapshot["errors"][name] = f"{type(e).__name__}: {e}"
            print(f"[fail] {name}: {e}", file=sys.stderr)

    out_dir = ROOT / "public" / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(snapshot, ensure_ascii=False, indent=1)
    (out_dir / "latest.json").write_text(payload, encoding="utf-8")
    day = datetime.now(CST).strftime("%Y%m%d")
    (out_dir / f"snapshot-{day}.json").write_text(payload, encoding="utf-8")
    total = sum(len(v) for v in snapshot["sources"].values())
    print(f"snapshot written: {total} items -> public/data/latest.json")


if __name__ == "__main__":
    main()
