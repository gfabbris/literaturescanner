"""
Literature Scanner - Fetches RSS feeds, scores papers with Claude, outputs
HTML digest. Papers already digested in a prior run are tracked in
`seen.json` (in the output directory) and skipped on subsequent runs, so
RSS publishing lag does not cause papers to be missed. Scoring runs
concurrently (up to MAX_CONCURRENT API calls).
"""

import html
import os
import sys
import json
import hashlib
import tomllib
import re
import asyncio
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from dataclasses import dataclass

import feedparser
import anthropic

MAX_CONCURRENT = 20  # simultaneous Claude API calls


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass
class Paper:
    title: str
    authors: str
    abstract: str
    url: str
    published: str  # raw string from feed (for display)
    published_dt: datetime  # parsed, timezone-aware (for filtering)
    source: str
    paper_id: str
    score: int = 0
    reason: str = ""


# ---------------------------------------------------------------------------
# Platform data directory and env loading
# ---------------------------------------------------------------------------


def get_data_dir():
    """Return the user-data directory for this app.

    - Linux / macOS : ~/.local/share/literaturescanner/
    - Windows       : %APPDATA%\\literaturescanner\\
    """
    if sys.platform == "win32":
        base = Path(
            os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")
        )
    else:
        base = Path(
            os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")
        )
    return base / "literaturescanner"


def load_env_file(path):
    """Load KEY=VALUE pairs from env.txt into os.environ.

    Skips blank lines and comments (#). Never overrides variables that are
    already set in the environment (shell exports take precedence).
    """
    if not path.exists():
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, _, value = line.partition("=")
                key = key.strip()
                if key and key not in os.environ:
                    os.environ[key] = value.strip()


# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------


def load_config(config_path):
    with open(config_path, "rb") as f:
        return tomllib.load(f)


# ---------------------------------------------------------------------------
# Date parsing
# ---------------------------------------------------------------------------


def parse_published(entry):
    """Try several feedparser date fields; return timezone-aware datetime."""
    for field in ("published_parsed", "updated_parsed"):
        t = entry.get(field)
        if t:
            try:
                return datetime(*t[:6], tzinfo=timezone.utc)
            except Exception:
                pass
    for field in ("published", "updated"):
        raw = entry.get(field, "")
        if raw:
            try:
                dt = parsedate_to_datetime(raw)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt
            except Exception:
                pass
    return None


# ---------------------------------------------------------------------------
# RSS fetching
# ---------------------------------------------------------------------------


def paper_id(url):
    return hashlib.sha1(url.encode()).hexdigest()[:16]


# Retention for the seen-set: paper_ids older than this are pruned on save.
SEEN_RETENTION_DAYS = 90


def load_seen(path):
    """Read seen.json into {paper_id: ISO timestamp}. Missing/bad file -> {}."""
    if not path.exists():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items()}
    except Exception:
        pass
    return {}


def prune_seen(seen, retention_days=SEEN_RETENTION_DAYS):
    """Drop entries whose timestamp is older than `retention_days` days."""
    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=retention_days)
    ).isoformat()
    return {k: v for k, v in seen.items() if v >= cutoff}


def save_seen(path, seen):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(seen, f, indent=2, sort_keys=True)


def fetch_feed(label, url):
    """Fetch feed and return (papers, total_entries_in_feed)."""
    feed = feedparser.parse(url)
    papers = []
    for entry in feed.entries:
        published_dt = parse_published(entry)

        title = entry.get("title", "").strip().replace("\n", " ")

        authors_raw = entry.get("author", "")
        if hasattr(entry, "authors"):
            authors_raw = ", ".join(
                a.get("name", "") for a in entry.authors if a.get("name")
            )

        abstract = entry.get("summary", "").strip()
        abstract = re.sub(r"<[^>]+>", "", abstract).strip()

        url_ = entry.get("link", "")

        if published_dt:
            published_str = published_dt.strftime("%Y-%m-%d")
        else:
            published_str = entry.get(
                "published", entry.get("updated", "unknown date")
            )

        papers.append(
            Paper(
                title=title,
                authors=authors_raw,
                abstract=abstract[:2000],
                url=url_,
                published=published_str,
                published_dt=published_dt or datetime.now(timezone.utc),
                source=label,
                paper_id=paper_id(url_),
            )
        )

    return papers, len(feed.entries)


async def fetch_feed_async(label, url, executor):
    """Run the blocking fetch_feed in a thread pool."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(executor, fetch_feed, label, url)


# ---------------------------------------------------------------------------
# Scoring with Claude
# ---------------------------------------------------------------------------

SCORE_PROMPT = """\
You are a scientific literature relevance evaluator for a researcher
at a synchrotron beamline.

## Researcher interest profile

### Specific materials (HIGHEST priority)
Papers directly studying any of these compounds should score 9–10 if relevant:
{materials_specific}

### Material topics (HIGH priority)
Papers on these broader themes should score 7–9 if clearly relevant:
{materials_topics}

### Techniques / methods of interest (instrumentation and development focus)
Prioritize papers that develop, improve, or characterize these techniques —
new instrumentation, methodological advances, or novel experimental capabilities.
Routine application of a technique to an unrelated material should NOT score high
on the basis of technique alone.
{techniques}

### Other topics of interest
{other}

## Journal context
Source: {journal}
Impact factor: {impact_factor}

High-impact journals (IF > 15) reflect greater expected significance; when a
paper's relevance to the researcher is borderline, a prestigious venue may
justify scoring 1 point higher. arXiv preprints are unreviewed but are often
the earliest and most cutting-edge reports — treat them on content merit alone.

## Task
Score the paper's importance to this specific researcher.
Respond with ONLY a JSON object in this exact format
(no markdown, no explanation):
{{"score": <integer 1-10>, "reason": "<one sentence explanation>"}}

Scoring guide:
  10 — directly studies a listed specific material using a listed technique
   9 — directly studies a listed specific material OR major instrumentation advance
   7–8 — clearly relevant material topic OR technique development paper
   5–6 — tangential connection to materials/techniques, or broad review
   1–4 — largely unrelated topic

## Paper
Title: {title}
Authors: {authors}
Abstract: {abstract}
"""


def build_interest_block(items):
    return "\n".join(f"- {item}" for item in items)


def build_prompt(paper, config):
    interests = config.get("interests", {})
    journals = config.get("journals", {})

    impact_factor = journals.get(paper.source)
    if impact_factor is not None:
        impact_factor_str = str(impact_factor)
    elif paper.source.startswith("arXiv"):
        impact_factor_str = "N/A (arXiv preprint)"
    else:
        impact_factor_str = "unknown"

    return SCORE_PROMPT.format(
        materials_specific=build_interest_block(
            interests.get("materials_specific", [])
        ),
        materials_topics=build_interest_block(
            interests.get("materials_topics", [])
        ),
        techniques=build_interest_block(interests.get("techniques", [])),
        other=build_interest_block(interests.get("other", [])),
        journal=paper.source,
        impact_factor=impact_factor_str,
        title=paper.title,
        authors=paper.authors,
        abstract=paper.abstract or "(no abstract available)",
    )


async def score_paper_async(
    client, paper, config, model, semaphore, counter, total
):
    """Score a single paper; bounded by semaphore. Updates paper in place."""
    async with semaphore:
        prompt = build_prompt(paper, config)
        try:
            response = await client.messages.create(
                model=model,
                max_tokens=200,
                messages=[{"role": "user", "content": prompt}],
            )
            raw = response.content[0].text.strip()
            raw = re.sub(r"^```[a-z]*\n?", "", raw)
            raw = re.sub(r"\n?```$", "", raw)
            data = json.loads(raw)
            paper.score = int(data["score"])
            paper.reason = str(data.get("reason", ""))
        except Exception as e:
            paper.score = 0
            paper.reason = f"Scoring error: {e}"

    n = counter["done"] = counter.get("done", 0) + 1
    print(f"  [{n}/{total}] {paper.score}/10  {paper.title[:70]}")


async def score_all(async_client, papers, config, model):
    """Score all papers concurrently, bounded to MAX_CONCURRENT requests."""
    semaphore = asyncio.Semaphore(MAX_CONCURRENT)
    counter = {}
    total = len(papers)
    tasks = [
        score_paper_async(
            async_client, p, config, model, semaphore, counter, total
        )
        for p in papers
    ]
    await asyncio.gather(*tasks)


# ---------------------------------------------------------------------------
# HTML output
# ---------------------------------------------------------------------------

HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🔬</text></svg>">
<title>Literature Digest — {date}</title>
<style>
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    max-width: 900px; margin: 40px auto; padding: 0 20px;
    background: #f6f8fa; color: #24292f;
  }}
  h1 {{
    font-size: 1.4em; border-bottom: 2px solid #d0d7de; padding-bottom: 8px;
  }}
  h2 {{
    font-size: 1.1em; margin-top: 2em; color: #57606a;
    border-bottom: 1px solid #d0d7de; padding-bottom: 4px;
  }}
  .paper {{
    background: white; border: 1px solid #d0d7de; border-radius: 6px;
    padding: 14px 18px; margin: 10px 0;
  }}
  .paper-title a {{
    font-weight: 600; color: #0969da; text-decoration: none; font-size: 1em;
  }}
  .paper-title a:hover {{ text-decoration: underline; }}
  .meta {{ font-size: 0.82em; color: #57606a; margin: 4px 0 8px 0; }}
  .abstract {{ font-size: 0.88em; line-height: 1.5; color: #24292f; }}
  .score-badge {{
    display: inline-block; padding: 2px 8px; border-radius: 12px;
    font-size: 0.78em; font-weight: 600; color: white; margin-left: 8px;
  }}
  .reason {{
    font-size: 0.82em; color: #57606a; margin-top: 6px; font-style: italic;
  }}
  .stats {{ font-size: 0.85em; color: #57606a; margin-bottom: 1.5em; }}
</style>
</head>
<body>
<h1>📄 Literature Digest &mdash; {date}</h1>
<p class="stats">{stats}</p>
{body}
</body>
</html>
"""

PAPER_TEMPLATE = """\
<div class="paper">
  <div class="paper-title">
    <a href="{url}" target="_blank">{title}</a>
    <span class="score-badge"
          style="background:{score_color};">{score}/10</span>
  </div>
  <div class="meta">{authors} &bull; {published}</div>
  <div class="abstract">{abstract}</div>
  <div class="reason">💡 {reason}</div>
</div>
"""


def score_color(score):
    if score >= 9:
        return "#1a7f37"
    if score >= 7:
        return "#2da44e"
    if score >= 5:
        return "#9a6700"
    return "#6e7781"


def render_html(papers_by_source, date_str, stats):
    body_parts = []
    for source, papers in sorted(papers_by_source.items()):
        body_parts.append(f"<h2>{source} ({len(papers)})</h2>")
        for p in papers:
            if len(p.abstract) > 500:
                abstract_short = p.abstract[:500] + "…"
            else:
                abstract_short = p.abstract
            body_parts.append(
                PAPER_TEMPLATE.format(
                    url=html.escape(p.url),
                    title=html.escape(p.title or "(no title)"),
                    score=p.score,
                    score_color=score_color(p.score),
                    authors=html.escape(p.authors or "Unknown authors"),
                    published=html.escape(p.published),
                    abstract=html.escape(abstract_short or "(no abstract)"),
                    reason=html.escape(p.reason),
                )
            )

    return HTML_TEMPLATE.format(
        date=date_str,
        stats=stats,
        body="\n".join(body_parts),
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


async def async_main():
    base_dir = Path(__file__).parent
    data_dir = get_data_dir()

    # Load credentials: system data dir → package dir → repo root
    load_env_file(data_dir / "env.txt")
    load_env_file(base_dir / "env.txt")
    load_env_file(base_dir.parent / "env.txt")

    # Load config: system data dir → package dir → repo root
    config_path = data_dir / "config.toml"
    if not config_path.exists():
        config_path = base_dir / "config.toml"
    if not config_path.exists():
        config_path = base_dir.parent / "config.toml"
    print(f"Config: {config_path}")

    config = load_config(config_path)

    scoring_cfg = config.get("scoring", {})
    min_score = scoring_cfg.get("min_score", 7)
    # NOTE: lookback_days is no longer used. Cross-run dedup via seen.json
    # makes a date-based cutoff unnecessary. The key is left in config so
    # web_app.py / templates/index.html keep working; remove in a follow-up.

    api_cfg = config.get("api", {})
    model = api_cfg.get("model", "claude-sonnet-4-5-20251001")

    output_cfg = config.get("output", {})
    output_dir = Path(output_cfg.get("directory", "digests"))
    if not output_dir.is_absolute():
        output_dir = base_dir.parent / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    seen_path = output_dir / "seen.json"
    seen = load_seen(seen_path)
    print(f"seen.json: {len(seen)} paper_ids (path: {seen_path})")

    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    base_url = os.environ.get("ANTHROPIC_BASE_URL", None)

    # --- Fetch all feeds concurrently ---
    feeds = config.get("feeds", {})
    print(f"Fetching {len(feeds)} feeds concurrently...")

    fetch_tasks = [
        fetch_feed_async(label, url, executor=None)
        for label, url in feeds.items()
    ]
    results = await asyncio.gather(*fetch_tasks, return_exceptions=True)

    all_papers = []
    total_feed_entries = 0
    for (label, url), result in zip(feeds.items(), results):
        if isinstance(result, Exception):
            print(f"  {label}: ERROR - {result}")
        else:
            papers, n_total = result
            print(f"  {label}: {n_total} entries")
            all_papers.extend(papers)
            total_feed_entries += n_total

    # --- Deduplicate by paper_id within this run ---
    seen_ids = set()
    unique_papers = []
    for p in all_papers:
        if p.paper_id not in seen_ids:
            seen_ids.add(p.paper_id)
            unique_papers.append(p)

    # --- Drop papers already digested in a prior run ---
    new_papers = [p for p in unique_papers if p.paper_id not in seen]
    already_seen_count = len(unique_papers) - len(new_papers)

    print(
        f"\n{len(unique_papers)} unique entries"
        f" ({already_seen_count} already in seen.json,"
        f" {len(new_papers)} new)."
        f" Scoring up to {MAX_CONCURRENT} concurrently..."
    )

    # --- Score papers concurrently ---
    async with anthropic.AsyncAnthropic(
        api_key=api_key, base_url=base_url
    ) as async_client:
        await score_all(async_client, new_papers, config, model)

    # --- Filter, group, sort ---
    included = [p for p in new_papers if p.score >= min_score]
    skipped = len(new_papers) - len(included)

    papers_by_source = {}
    for p in included:
        papers_by_source.setdefault(p.source, []).append(p)
    for src in papers_by_source:
        papers_by_source[src].sort(key=lambda p: p.score, reverse=True)

    # --- Render HTML ---
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    stats = (
        f"Scanned <b>{total_feed_entries}</b> entries across"
        f" <b>{len(feeds)}</b> feeds &mdash;"
        f" <b>{already_seen_count}</b> already digested,"
        f" <b>{len(new_papers)}</b> new &mdash;"
        f" <b>{len(included)}</b> above threshold,"
        f" <b>{skipped}</b> below."
    )
    html = render_html(papers_by_source, date_str, stats)

    date_slug = datetime.now().strftime("%Y-%m-%d")
    version = 1
    while True:
        out_file = output_dir / f"digest_{date_slug}_v{version}.html"
        if not out_file.exists():
            break
        version += 1
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(html)

    write_index(output_dir)

    # Mark every entry observed this run as seen, then prune + persist.
    now_iso = datetime.now(timezone.utc).isoformat()
    for p in unique_papers:
        seen.setdefault(p.paper_id, now_iso)
    seen = prune_seen(seen)
    save_seen(seen_path, seen)

    print(f"\nDone. {len(included)} papers included.")
    print(f"Output:   {out_file}")
    print(f"Index:    {output_dir / 'index.html'}")
    print(f"seen.json: {len(seen)} paper_ids tracked")


INDEX_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🔬</text></svg>">
<title>Literature Digest — Index</title>
<style>
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    max-width: 600px; margin: 40px auto; padding: 0 20px;
    background: #f6f8fa; color: #24292f;
  }}
  h1 {{ font-size: 1.4em; border-bottom: 2px solid #d0d7de;
        padding-bottom: 8px; }}
  ul {{ list-style: none; padding: 0; }}
  li {{ margin: 10px 0; }}
  a {{
    display: block; padding: 10px 14px;
    background: #fff; border: 1px solid #d0d7de; border-radius: 6px;
    color: #0969da; text-decoration: none; font-weight: 500;
  }}
  a:hover {{ background: #f0f6ff; border-color: #0969da; }}
  .meta {{ font-size: 0.85em; color: #57606a; font-weight: 400; }}
</style>
</head>
<body>
<h1>Literature Digest — Recent Issues</h1>
<ul>
{items}
</ul>
<p style="font-size:0.8em;color:#57606a">
  Generated {generated}
</p>
</body>
</html>
"""


def write_index(output_dir: Path, days: int = 10) -> None:
    """Write index.html listing the latest digest for each of the last N days."""
    import re as _re

    pattern = _re.compile(r"^digest_(\d{4}-\d{2}-\d{2})_v(\d+)\.html$")
    best: dict = {}
    for f in output_dir.iterdir():
        m = pattern.match(f.name)
        if not m:
            continue
        date_str, ver = m.group(1), int(m.group(2))
        if date_str not in best or ver > best[date_str][0]:
            best[date_str] = (ver, f.name)

    recent = sorted(best.items(), reverse=True)[:days]

    items = []
    for date_str, (ver, fname) in recent:
        items.append(
            f'  <li><a href="{fname}">'
            f"{date_str}"
            f' <span class="meta">v{ver}</span>'
            f"</a></li>"
        )

    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    index_html = INDEX_TEMPLATE.format(
        items="\n".join(items),
        generated=generated,
    )
    index_path = output_dir / "index.html"
    with open(index_path, "w", encoding="utf-8") as f:
        f.write(index_html)


def main():
    # Windows consoles default to cp1252; paper titles contain Unicode.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
