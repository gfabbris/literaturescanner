# Literature Scanner — Setup & Usage

Fetches RSS feeds from journals and arXiv, scores each paper's abstract against
your interest profile using Claude, and produces an HTML digest file you can open
in any browser. Scoring runs concurrently for fast turnaround even with large
feed lists.

---

## Files

| File | Purpose |
|---|---|
| `config.toml` | Example config — copy to data directory and edit |
| `env.txt.example` | Example credentials — copy to data directory, rename to `env.txt`, and fill in |
| `requirements.txt` | Python dependencies |
| `literaturescanner/literature_scanner.py` | Main scanner script |
| `literaturescanner/web_app.py` | Web UI (Flask) — recommended for regular use |
| `literaturescanner/run_scanner.sh` | Linux/macOS launcher (for cron, if not using the web UI) |
| `literaturescanner/run_scanner.bat` | Windows launcher (for Task Scheduler, if not using the web UI) |
| `literaturescanner/templates/` | HTML templates for the web UI |

---

## 1. Install Python

Python 3.11+ is required. Download from https://www.python.org/downloads/
During install on Windows, **check "Add Python to PATH"**.

Verify:
```
python --version
```

---

## 2. Install dependencies

```
pip install -r requirements.txt
```

---

## 3. Set up the data directory

The scanner reads its configuration and credentials from a user-level directory
outside the repository, so credentials are never accidentally committed.

| Platform | Data directory |
|---|---|
| Linux / macOS | `~/.local/share/literaturescanner/` |
| Windows | `%APPDATA%\literaturescanner\` |

Create the directory and copy the example files:

**Linux/macOS:**
```bash
mkdir -p ~/.local/share/literaturescanner
cp config.toml      ~/.local/share/literaturescanner/
cp env.txt.example  ~/.local/share/literaturescanner/env.txt
```

**Windows** (in PowerShell):
```powershell
New-Item -ItemType Directory -Force "$env:APPDATA\literaturescanner"
Copy-Item config.toml     "$env:APPDATA\literaturescanner\"
Copy-Item env.txt.example "$env:APPDATA\literaturescanner\env.txt"
```

The scanner looks in the data directory first; if no config is found there it
falls back to the script directory (useful during development).

---

## 4. Set your credentials

Edit the `env.txt` you copied to the data directory:

```
ANTHROPIC_BASE_URL=https://your-work-server/api/
ANTHROPIC_API_KEY=your-key-or-token
```

If you are using the public Anthropic API without a custom endpoint, omit
`ANTHROPIC_BASE_URL`.

Shell environment variables always take precedence over `env.txt`.

---

## 5. Edit config.toml

Open the `config.toml` in your data directory and customize:

### `[interests]`

Four lists that define your scoring profile:

- **`materials_specific`** — Exact compounds you study (e.g. `"Cu2IrO3"`, `"MnTe"`).
  Papers directly involving these score highest (9–10).
- **`materials_topics`** — Broader material classes (e.g. `"altermagnets"`,
  `"honeycomb iridates"`). Papers on these themes score 7–9.
- **`techniques`** — X-ray and synchrotron techniques. Scored for **instrumentation
  and method development**, not routine use of a technique on an unrelated material.
- **`other`** — Miscellaneous topics (beamline hardware, control systems, etc.).

### `[journals]`

Maps feed labels to approximate journal impact factors. High-IF journals (> 15)
receive a modest relevance boost for borderline papers. Keys must match the labels
in `[feeds]` exactly; arXiv feeds are detected automatically.

### `[feeds]`

Label/URL pairs for RSS feeds. Labels appear as section headers in the digest.
arXiv category feeds update daily; journal feeds vary (see below).

> **Feed depth note:** arXiv RSS feeds contain only the latest submission batch
> (~1 day of papers). APS feeds carry ~100 entries; Nature-group feeds only ~8.
> Run at least weekly — daily is better for arXiv coverage.

### `[scoring]`

- `min_score` — Minimum score (1–10) to include a paper. Default: 7.
- `lookback_days` — Only score papers published within this many days.
  Match this to how often you run the scanner.

---

## 6. Run the scanner

There are two ways to run the scanner. The **web UI** is recommended for regular
use because it manages scheduling automatically and lets you trigger scans and
edit configuration from a browser.

---

### Option A — Web UI (recommended)

```bash
python literaturescanner/web_app.py
# then open http://localhost:5000
```

The web UI provides:

- **Digest browser** — the last 7 days of digests shown in tabs, served directly in the browser.
- **Run Scanner button** — triggers a scan immediately and streams log output live.
- **Settings form** — edit all `config.toml` values without touching the file directly.
- **Automatic daily runs** — the web app runs the scanner once per day at a
  configurable time, so no separate cron job or Task Scheduler entry is needed
  as long as the web UI is running.

#### Static index for cloud access

After every scan the scanner writes a static `index.html` into the digest output
directory (alongside the daily digest files). This page lists the latest 10
digests as plain HTML links, with no server required to view it.

If your digest output directory is on a synced cloud drive (Box,OneDrive, etc.), you can open `index.html` directly in any browser on any
device — even when the computer running the web UI is off or unreachable.

#### Configuring the schedule

By default the automatic run fires at **2 AM local time**. Change this with
`--schedule-hour`:

```bash
# Run automatically at 8 AM instead
python literaturescanner/web_app.py --schedule-hour 8

# Run automatically at midnight
python literaturescanner/web_app.py --schedule-hour 0

# Disable automatic runs entirely (manual trigger only)
python literaturescanner/web_app.py --no-schedule
```

The scheduler fires once per calendar day at the specified hour. If the web app
was not running at that hour, the automatic run is skipped for that day — use
the **Run Scanner** button to trigger a manual scan instead.

#### Additional options

```bash
# Listen on a different port or host
python literaturescanner/web_app.py --port 8080 --host 0.0.0.0
```

---

### Option B — Command line (no web UI)

If you prefer to run the scanner directly or integrate it with your own
scheduler:

**Linux/macOS** — open `literaturescanner/run_scanner.sh` and set `PYTHON`:
```bash
PYTHON=/path/to/miniconda3/envs/literaturescanner/bin/python
```

**Windows** — open `literaturescanner/run_scanner.bat` and set `PYTHON` and `SCRIPT_DIR`:
```bat
SET PYTHON=C:\Path\To\python.exe
SET SCRIPT_DIR=C:\Path\To\repo\literaturescanner
```

Then run directly:

**Linux/macOS:**
```bash
./literaturescanner/run_scanner.sh
```

**Windows:**
```
literaturescanner\run_scanner.bat
```

Check `literaturescanner/scanner.log` if anything goes wrong.
A file like `LiteratureDigest/digest_2026-03-30_v1.html` will appear when done.
Re-running on the same day produces `_v2`, `_v3`, etc. — existing digests are
never overwritten.

#### Scheduling with cron or Task Scheduler

Use this approach only if you are **not** running the web UI (which has
scheduling built in).

**Linux/macOS cron** — run `crontab -e` and add:
```
# Every Monday at 8am
0 8 * * 1 /path/to/repo/literaturescanner/run_scanner.sh
```

**Windows Task Scheduler:**
1. Open **Task Scheduler** → **Create Basic Task…**
2. Trigger: *Weekly* (or *Daily*)
3. Action: *Start a program* → browse to `literaturescanner\run_scanner.bat`
4. Start in: the `literaturescanner\` folder

---

## Understanding the digest

Each paper shows:
- Title (links to the paper)
- **Score badge** (dark green = 9–10, green = 7–8, amber = 5–6)
- Authors and publication date
- Truncated abstract
- 💡 One-sentence reason from Claude explaining the score

Papers are grouped by source feed and sorted by score within each group.

---

## Tuning tips

**Too many papers?** Raise `min_score` to 8 in `config.toml`.
**Missing relevant papers?** Add specific compound names to `materials_specific`,
or lower `min_score` to 6.
**Technique papers drowning out materials work?** The scoring prompt already
de-prioritizes routine technique application — but you can remove less-relevant
entries from `techniques` entirely.
**Irrelevant sources?** Comment out feeds with `#` in `config.toml`.
**API costs:** Each paper = one Claude API call. With ~20 feeds you might score
200–400 papers per run. At current Claude Sonnet pricing this is well under $1
per run.
