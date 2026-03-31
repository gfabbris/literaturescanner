# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Literature Scanner** is a Python tool that fetches research papers from RSS feeds, scores them for relevance using Claude AI, and generates an HTML digest. It is designed for synchrotron researchers tracking publications in X-ray spectroscopy, magnetism, and related fields.

## Running the Tool

```bash
# Install dependencies
pip install -r requirements.txt

# Run the scanner (requires ANTHROPIC_API_KEY env var)
python literaturescanner/literature_scanner.py

# Or run the web UI
python literaturescanner/web_app.py  # opens http://localhost:5000
```

Output is written to `LiteratureDigest/digest_YYYY-MM-DD_vN.html` (relative
to the repo root; configured via `output.directory` in config.toml).

## Requirements

- Python 3.11+ (`tomllib` is used from stdlib)
- `ANTHROPIC_API_KEY` environment variable
- Optional: `ANTHROPIC_BASE_URL` for a custom Anthropic endpoint

## Repository Layout

```
literaturescanner/          # runnable scripts
  literature_scanner.py     # main scanner
  web_app.py                # Flask web UI
  run_scanner.sh / .bat     # cron/Task Scheduler launchers
  templates/index.html      # web UI template
tests/                      # pytest suite
config.toml                 # example config (copy to data dir)
env.txt                     # example credentials (copy to data dir)
requirements.txt            # runtime dependencies
```

## Architecture

`literaturescanner/literature_scanner.py` follows a linear pipeline:

1. **Config loading** — reads `config.toml` (interests, feeds, API model, scoring thresholds, output directory)
2. **Feed fetching** — `fetch_feed()` parses each RSS/Atom feed via `feedparser`, filters by `lookback_days`, returns `Paper` dataclass objects
3. **Deduplication** — papers deduplicated by SHA1 hash of URL (`paper_id`) within a single run
4. **Scoring** — `score_paper()` sends title + abstract to Claude, expects JSON `{"score": int, "reason": str}`
5. **Filtering** — papers below `min_score` are discarded
6. **HTML rendering** — `render_html()` groups papers by source feed, sorts by score, writes embedded CSS/HTML

## Configuration

All user-facing configuration is in `config.toml`:

- `[interests]` — scoring interest profile with four keys:
  - `materials_specific` — exact compounds (e.g. Cu2IrO3, MnTe); highest scoring priority (9–10 if directly studied)
  - `materials_topics` — broader material classes (e.g. altermagnets, honeycomb iridates); high priority (7–9)
  - `techniques` — X-ray techniques; scored for **instrumentation and method development**, not routine application to unrelated materials
  - `other` — miscellaneous topics (beamline instrumentation, control systems, etc.)
- `[journals]` — map of feed label → approximate impact factor; used to give a modest boost (+1) to high-IF journals (IF > 15) for borderline papers. Keys must match `[feeds]` labels exactly. arXiv feeds are detected by prefix and noted as preprints automatically.
- `[feeds]` — label/URL pairs for RSS feeds (arXiv categories, APS, Nature, etc.)
- `[scoring]` — `min_score` (1–10, default 7) and `lookback_days` (default 7)
- `[api]` — Claude model name
- `[output]` — directory for HTML digests

### Scoring prompt logic (`build_prompt`)

`build_prompt()` in `literaturescanner/literature_scanner.py` constructs the Claude prompt from config. It:
- Renders `materials_specific` and `materials_topics` as separate sections with explicit priority guidance
- Passes `paper.source` and the matching impact factor from `[journals]` (or "N/A (arXiv preprint)" / "unknown") so Claude can factor in journal prestige
- Instructs Claude to score technique matches only for papers advancing instrumentation or methodology, not routine usage

## Key Notes

- **No cross-run deduplication**: Despite README mentioning `seen_papers.json`, it is not implemented — papers are re-scored on every run.
- **Concurrent scoring**: Up to `MAX_CONCURRENT` (default 20) Claude API calls run in parallel via `asyncio` and `anthropic.AsyncAnthropic`. Feed fetching is also concurrent.
- **No HTML escaping**: Paper titles, authors, and abstracts are rendered as-is into HTML.
- Windows scheduling uses `literaturescanner/run_scanner.bat` with Task Scheduler; Linux/Mac use `literaturescanner/run_scanner.sh` with cron.
- **Web UI**: `literaturescanner/web_app.py` is a Flask app that serves digests in tabs and provides a settings form for editing config.toml. Run with `python literaturescanner/web_app.py`.
- **Scheduled runs**: The web app spawns a daemon thread (`_scheduler_loop`) that fires `_trigger_run("scheduled")` once per day at the configured hour (default 2 AM local time). Pass `--schedule-hour N` to change the hour or `--no-schedule` to disable. Both manual (Run Scanner button → `api_run()`) and scheduled runs share `_trigger_run(label)`, which prevents concurrent runs and logs the trigger source.
