# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Literature Scanner** is a Python tool that fetches research papers from RSS feeds, scores them for relevance using Claude AI, and generates an HTML digest. It is designed for synchrotron researchers tracking publications in X-ray spectroscopy, magnetism, and related fields.

## Running the Tool

```bash
# Install dependencies
pip install -r requirements.txt

# Run the scanner (requires ANTHROPIC_API_KEY env var)
python literature_scanner.py
```

Output is written to `digests/digest_YYYY-MM-DD.html`.

## Requirements

- Python 3.11+ (`tomllib` is used from stdlib)
- `ANTHROPIC_API_KEY` environment variable
- Optional: `ANTHROPIC_BASE_URL` for a custom Anthropic endpoint

## Architecture

The entire application lives in a single file: [literature_scanner.py](literature_scanner.py). It follows a linear pipeline:

1. **Config loading** — reads `config.toml` (interests, feeds, API model, scoring thresholds, output directory)
2. **Feed fetching** — `fetch_feed()` parses each RSS/Atom feed via `feedparser`, filters by `lookback_days`, returns `Paper` dataclass objects
3. **Deduplication** — papers deduplicated by SHA1 hash of URL (`paper_id`) within a single run
4. **Scoring** — `score_paper()` sends title + abstract to Claude, expects JSON `{"score": int, "reason": str}`
5. **Filtering** — papers below `min_score` are discarded
6. **HTML rendering** — `render_html()` groups papers by source feed, sorts by score, writes embedded CSS/HTML

## Configuration

All user-facing configuration is in `config.toml`:
- `[interests]` — lists of materials, techniques, and topics used to build the Claude scoring prompt
- `[feeds]` — label/URL pairs for RSS feeds (arXiv categories, APS, Nature, etc.)
- `[scoring]` — `min_score` (1–10, default 7) and `lookback_days` (default 7)
- `[api]` — Claude model name
- `[output]` — directory for HTML digests

## Key Notes

- **No cross-run deduplication**: Despite README mentioning `seen_papers.json`, it is not implemented — papers are re-scored on every run.
- **Concurrent scoring**: Up to `MAX_CONCURRENT` (default 20) Claude API calls run in parallel via `asyncio` and `anthropic.AsyncAnthropic`. Feed fetching is also concurrent.
- **No HTML escaping**: Paper titles, authors, and abstracts are rendered as-is into HTML.
- Windows scheduling uses `run_scanner.bat` with Task Scheduler; Linux/Mac use cron.
