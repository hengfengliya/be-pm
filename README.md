# be pm

> **AI-native product intelligence.** A daily multi-source radar for product people — papers, code, products, and China tech news, matched against your personal interest profile.

**Live demo:** [bepm.froge-ai.com](https://bepm.froge-ai.com) · **License:** MIT · **Community:** [LINUX DO](https://linux.do)

> 本项目在 [LINUX DO](https://linux.do) 社区首发分享，认可并感谢这个开放友好的开发者社区。

---

## Why

A product manager working on AI products needs four streams of signal every day:

| Question | Stream |
|---|---|
| What capabilities just changed? | Research papers |
| What new tools can I use? | Trending open source |
| What product forms are emerging? | New product launches |
| What is happening in the China market? | CN tech media |

Generic AI digests answer none of these *for you* — they summarize for everyone, which means they prioritize for no one. **be pm** takes a different position:

1. **Mark, never filter.** Every item fetched is shown. Items matching your interest profile are highlighted with a `MATCH` indicator and the name of the interest line they hit — so you know *why* something is relevant, and you never lose cross-domain serendipity to an algorithm's opinion.
2. **Your context is the moat.** The interest profile is a plain keyword config you own and edit — in the browser or in a file — not an opaque recommendation model.

## Features

- **4 built-in sources** — HuggingFace Daily Papers, GitHub Trending, Product Hunt, and Chinese tech media (QbitAI · 36Kr · ifanr), each rendered as its own tab
- **Interest Engine** — keyword-based interest lines; edit in the browser (instant re-match, persisted to localStorage) or in `config/keywords.json`; export from UI to sync back to file
- **Translation layer** — URL-keyed `translations.json` cache with an EN/ZH toggle; untranslated items gracefully fall back to the original text
- **Zero-build frontend** — one static HTML file; no framework, no bundler, no runtime dependency
- **Stdlib-only fetcher** — one Python script, no third-party packages, no API keys required
- **Layout controls** — 1/2/3-column grid, sticky control bar, expandable summaries

## Architecture

```
┌─ adapters ───────────────────────────────┐
│  hf_papers     HF Daily Papers JSON API  │
│  gh_trending   GitHub Trending (HTML)    │     unified schema
│  producthunt   Product Hunt Atom feed    │ ──────────────────▶  snapshot JSON
│  cn_news       CN tech RSS (multi-feed)  │                      public/data/
└──────────────────────────────────────────┘                           │
                                                                       ▼
        config/keywords.json  ──── interest matching ────▶   index.html (static)
        public/data/translations.json ─── zh overlay ────▶   tabs · match · i18n
```

Single-source failures never break the snapshot: errors are recorded per source and surfaced in the corresponding tab.

### Unified item schema

```json
{
  "source": "hf_papers",
  "title": "...",
  "url": "https://...",
  "score": 42,
  "summary": "...",
  "published_at": "YYYY-MM-DD",
  "hits": ["interest line names"],
  "title_zh": "(optional)",
  "summary_zh": "(optional)"
}
```

## Quick start

Requires Python 3.9+ only.

```bash
git clone https://github.com/hengfengliya/be-pm.git
cd be-pm
python3 scripts/fetch_all.py     # fetch all sources → public/data/latest.json
python3 -m http.server 8765      # serve the static site
open http://localhost:8765
```

## Configuration

### Interest lines

`config/keywords.json` defines interest lines — a name plus a list of keywords:

```json
{
  "lines": [
    { "name": "agent engineering", "terms": ["agent", "agentic", "mcp", "workflow"] },
    { "name": "video generation",  "terms": ["video generation", "digital human"] }
  ]
}
```

Matching rule: an item whose `title + summary` (lowercased) contains any term of a line is marked as hitting that line. Substring match, no scoring, no filtering.

You can also edit lines live in the UI (**⚙ INTERESTS** drawer → APPLY). Browser edits persist to localStorage and affect only your session; use **EXPORT JSON** to write them back to `config/keywords.json` so the fetcher uses the same profile.

### Adding a source

Add a function to `ADAPTERS` in `scripts/fetch_all.py` that returns a list of unified-schema items — that is the entire contract. For Chinese RSS sites, just append `(site_name, feed_url)` to `CN_FEEDS`.

### Translation layer

`public/data/translations.json` is a URL-keyed cache:

```json
{ "https://example.com/item": { "title_zh": "…", "summary_zh": "…" } }
```

The frontend overlays it onto the snapshot at load time. Generate entries with any LLM workflow you like — only new URLs need translating; the cache is append-only. The **中文译文** toggle switches between translated and original views.

## Deployment

The site is fully static — deploy `index.html` + `config/` + `public/` to any static host (GitHub Pages, Cloudflare Pages, nginx, …). Data refresh runs in GitHub Actions (`.github/workflows/daily-refresh.yml`): fetch all sources, translate new items via an OpenAI-compatible API (`SUBAPI_KEY` secret), and publish JSON to object storage (R2). The frontend reads data from the storage URL with an hourly cache-buster and falls back to local `public/data/` for development.

## Roadmap

- [x] Scheduled daily refresh: GitHub Actions cron (06:00 CST) — fetch, incremental translation, publish to R2
- [ ] Product Hunt GraphQL API for vote counts
- [ ] Click-through tracking to validate source quality (sources below threshold get demoted)
- [ ] Read-state and weekly review view

## 简体中文

**be pm** 是一个面向产品经理的每日多源信息雷达：论文（HF Daily Papers）、开源（GitHub Trending）、新品（Product Hunt）、国内科技媒体（量子位/36氪/爱范儿）四个 tab，按你的兴趣画像做**命中标记**。

设计原则：**只标记、不过滤**——所有抓到的条目全量展示，命中兴趣线的高亮并注明命中原因，跨界灵感不会被算法吃掉。兴趣画像是一份你自己掌控的关键词配置（页面内 ⚙ INTERESTS 可视化编辑，或直接改 `config/keywords.json`）。内置翻译层（译/原文一键切换），抓取脚本零依赖（Python 标准库），前端零构建（单 HTML 文件）。

## Community

This project is shared and discussed on [LINUX DO](https://linux.do) — an open, friendly developer community we're glad to be part of. 本项目在 [LINUX DO](https://linux.do) 社区分享与讨论，感谢佬友们的反馈。

## License

[MIT](LICENSE)
