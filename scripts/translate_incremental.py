#!/usr/bin/env python3
"""增量翻译：只翻 translations.json 里没有的 url，调 OpenAI 兼容 API。

环境变量：
  SUBAPI_KEY    必填，API key
  SUBAPI_BASE   选填，默认 https://subapi.froge-ai.com
  SUBAPI_MODEL  选填，默认 gpt-5.5

流程：读本地 public/data/latest.json（fetch_all.py 刚产出）→ 拉 R2 上的现有
translations.json（数据真源在 R2，不在 git）→ 找出未翻译条目 → 分批翻译 →
合并写回本地 public/data/translations.json（由 publish_r2.py 上传）。
"""
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "public" / "data"
R2_TRANSLATIONS_URL = "https://znzmoimg.froge-ai.com/bepm-data/translations.json"
EN_SOURCES = ("hf_papers", "gh_trending", "producthunt")
BATCH = 15

KEY = os.environ.get("SUBAPI_KEY", "")
BASE = os.environ.get("SUBAPI_BASE", "https://subapi.froge-ai.com").rstrip("/")
MODEL = os.environ.get("SUBAPI_MODEL", "gpt-5.5")
# CF 会 403 掉 Python-urllib 默认 UA（实测），必须带正常 UA
UA = "Mozilla/5.0 (compatible; bepm-ci/1.0)"

PROMPT = """你是科技媒体译者。把下面 JSON 数组里每条的 title 和 summary 翻成简体中文。
要求：标题简洁有力（≤40 字）；摘要忠实原文、保留所有数字/百分比/基准名；专有名词
（模型名、产品名、公司名、"owner/repo" 形式的仓库名）保留英文，repo 名可在后面补一句中文定位语；
summary 为空则 summary_zh 返回空字符串；绝不编造。
只输出 JSON 数组，格式：[{"url":"原样带回","title_zh":"...","summary_zh":"..."}]，不要任何其他文字。

待翻译：
"""


def chat(prompt):
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(
        f"{BASE}/v1/chat/completions", data=body,
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json",
                 "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=300) as r:
        resp = json.load(r)
    return resp["choices"][0]["message"]["content"]


def extract_json_array(text):
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        raise ValueError(f"no JSON array in response: {text[:200]}")
    return json.loads(m.group(0))


def main():
    if not KEY:
        print("SUBAPI_KEY 未设置", file=sys.stderr)
        sys.exit(1)

    latest = json.loads((DATA / "latest.json").read_text(encoding="utf-8"))
    try:
        req = urllib.request.Request(R2_TRANSLATIONS_URL + "?t=ci", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            translations = json.load(r)
        print(f"R2 现有翻译 {len(translations)} 条", file=sys.stderr)
    except Exception as e:
        local = DATA / "translations.json"
        translations = json.loads(local.read_text(encoding="utf-8")) if local.exists() else {}
        print(f"R2 翻译拉取失败（{e}），用本地兜底 {len(translations)} 条", file=sys.stderr)

    todo = []
    for src in EN_SOURCES:
        for it in latest["sources"].get(src, []):
            if it["url"] not in translations:
                todo.append({"url": it["url"], "title": it["title"], "summary": it.get("summary", "")})
    print(f"待翻译 {len(todo)} 条", file=sys.stderr)

    done = failed = 0
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        payload = PROMPT + json.dumps(batch, ensure_ascii=False)
        for attempt in (1, 2):
            try:
                for t in extract_json_array(chat(payload)):
                    if t.get("url") and t.get("title_zh"):
                        translations[t["url"]] = {
                            "title_zh": t["title_zh"],
                            "summary_zh": t.get("summary_zh", ""),
                        }
                        done += 1
                break
            except Exception as e:
                print(f"batch {i//BATCH} attempt {attempt} failed: {e}", file=sys.stderr)
                if attempt == 2:
                    failed += len(batch)

    (DATA / "translations.json").write_text(
        json.dumps(translations, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"翻译完成 {done} 条，失败 {failed} 条，缓存总量 {len(translations)}")


if __name__ == "__main__":
    main()
