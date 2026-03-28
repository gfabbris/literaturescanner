# Literature Scanner — Setup & Usage

Fetches RSS feeds from journals and arXiv, scores each paper's abstract against
your interest profile using Claude, and produces an HTML digest file you can open
in any browser. Scoring runs concurrently for fast turnaround even with large
feed lists.

---

## Files

| File | Purpose |
|---|---|
| `literature_scanner.py` | Main script |
| `config.toml` | Your interests, feeds, thresholds, output path |
| `requirements.txt` | Python dependencies |
| `run_scanner.bat` | Windows launcher (edit once, then use for Task Scheduler) |
| `run_scanner.sh` | Linux/macOS launcher (edit once, then use for cron) |
| `.env` | Your credentials — **create this yourself, never commit it** |
| `.env.example` | Template for `.env` |
| `digests/` | Auto-created; HTML digest files written here (or your custom path) |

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

## 3. Edit config.toml

- **`[interests]`** — Edit `materials`, `techniques`, and `other` lists to reflect
  your research. These are semantic descriptions fed to Claude, not exact keywords.
- **`[feeds]`** — Add or remove RSS feed URLs. Labels become section headers in the digest.
- **`[output]`** — Set `directory` to where you want HTML files written.
- **`[scoring]`** — Adjust `min_score` (1–10) and `lookback_days` as needed.

---

## 4. Create a .env file

Copy the example and fill in your credentials:

```bash
cp .env.example .env
```

Then edit `.env`:

```
ANTHROPIC_BASE_URL=https://your-work-server/api/
ANTHROPIC_API_KEY=your-key-or-token
```

The `.env` file is gitignored and will never be committed. If you are using the
public Anthropic API without a custom endpoint, you can omit `ANTHROPIC_BASE_URL`.

---

## 5. Configure the launcher

**Windows** — open `run_scanner.bat` and set:
```bat
SET PYTHON=C:\Path\To\python.exe
SET SCRIPT_DIR=C:\Path\To\literature_scanner
```

**Linux/macOS** — open `run_scanner.sh` and set:
```bash
PYTHON=python3   # or full path to your interpreter
```

---

## 6. Test run

**Windows:**
```
run_scanner.bat
```

**Linux/macOS:**
```bash
./run_scanner.sh
```

Check `scanner.log` in the same folder if anything goes wrong.
A file like `digests/digest_2025-06-01.html` should appear when done.

---

## 7. Schedule

**Windows Task Scheduler:**
1. Open **Task Scheduler** → **Create Basic Task…**
2. Trigger: *Weekly* (or *Daily*)
3. Action: *Start a program* → browse to `run_scanner.bat`
4. Start in: the folder containing the script

**Linux/macOS cron** — run `crontab -e` and add:
```
# Every Monday at 8am
0 8 * * 1 /path/to/literaturescanner/run_scanner.sh
```

---

## Understanding the digest

Each paper shows:
- Title (links to the paper)
- **Score badge** (dark green = 9–10, green = 7–8, amber = 5–6)
- Authors and publication date
- Truncated abstract
- 💡 One-sentence reason from Claude explaining the score

---

## Tuning tips

**Too many papers?** Raise `min_score` to 8 in `config.toml`.
**Missing relevant papers?** Add more specific terms to `[interests]`, or lower the threshold to 6.
**Irrelevant sources?** Comment out feeds with `#` in `config.toml`.
**API costs:** Each paper = one Claude API call. With ~20 feeds you might get 200–400 papers
per run. At current Claude Sonnet pricing this is well under $1 per run.
