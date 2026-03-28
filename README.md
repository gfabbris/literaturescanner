# Literature Scanner — Setup & Usage

Fetches RSS feeds from journals and arXiv, scores each paper's abstract against
your interest profile using Claude, and produces an HTML digest file you can open
in any browser.

---

## Files

| File | Purpose |
|---|---|
| `literature_scanner.py` | Main script |
| `config.toml` | Your interests, feeds, thresholds, output path |
| `requirements.txt` | Python dependencies |
| `run_scanner.bat` | Windows launcher (edit once, then use for Task Scheduler) |
| `seen_papers.json` | Auto-created; tracks scored papers across runs |
| `digests/` | Auto-created; HTML digest files written here (or your custom path) |

---

## 1. Install Python

Download Python 3.11+ from https://www.python.org/downloads/  
During install, **check "Add Python to PATH"**.

Verify in a Command Prompt:
```
python --version
```

---

## 2. Install dependencies

Open a Command Prompt, navigate to the folder, and run:

```
pip install -r requirements.txt
```

---

## 3. Edit config.toml

Open `config.toml` in any text editor (Notepad, VS Code, etc.).

- **`[interests]`** — Edit `materials`, `techniques`, and `other` lists to reflect
  your research. These are semantic descriptions fed to Claude, not exact keywords.
- **`[feeds]`** — Add or remove RSS feed URLs. Labels become section headers in the digest.
- **`[output]`** — Set `directory` to where you want HTML files written, e.g.:
  ```toml
  directory = "C:/Users/gilberto/Documents/LiteratureDigests"
  ```
- **`[scoring]`** — Adjust thresholds if you want more or fewer papers.

---

## 4. Edit run_scanner.bat

Open `run_scanner.bat` in a text editor and set:

```bat
SET PYTHON=C:\Path\To\python.exe
SET SCRIPT_DIR=C:\Path\To\literature_scanner
SET ANTHROPIC_BASE_URL=https://your-work-server/api/
SET ANTHROPIC_API_KEY=your-key-or-token
```

> **Security note:** The `.bat` file contains your API key in plain text.
> Keep it in a folder only you can access, or set the environment variables
> at the system level (Control Panel → System → Advanced → Environment Variables)
> and remove the SET lines from the .bat file.

---

## 5. Test run

Double-click `run_scanner.bat`, or run from Command Prompt:

```
run_scanner.bat
```

Check `scanner.log` in the same folder if anything goes wrong.
A file like `digests/digest_2025-06-01.html` should appear when done.

---

## 6. Schedule with Windows Task Scheduler

1. Open **Task Scheduler** (search in Start menu)
2. Click **Create Basic Task…** in the right panel
3. Give it a name, e.g. *Literature Scanner*
4. **Trigger**: choose *Weekly* (or *Daily* — arXiv updates daily, journals vary)
5. Set the day/time you prefer (e.g. Monday and Thursday mornings)
6. **Action**: choose *Start a program*
7. **Program/script**: browse to `run_scanner.bat`
8. **Start in**: the folder containing the script (same as `SCRIPT_DIR`)
9. Finish and save

To verify it works: right-click the task → **Run**, then check the `digests/` folder.

---

## Understanding the digest

Each paper shows:
- Title (links to the paper)
- **Score badge** (green = 9–10, teal = 7–8, amber = 5–6)
- Authors and publication date
- Truncated abstract
- 💡 One-sentence reason from Claude explaining the score

Papers with a **yellow left border** appeared in a previous run and were
re-included because their score was ≥ `min_score_repeat` (default 9).

---

## Tuning tips

**Too many papers?** Raise `min_score_new` to 8 in `config.toml`.  
**Missing relevant papers?** Add more specific terms to `[interests]`, or lower the threshold to 6.  
**Irrelevant sources?** Comment out feeds with `#` in `config.toml`.  
**API costs:** Each paper = one API call. With ~20 feeds you might get 200–400 papers per run.
At current Claude Sonnet pricing this is well under $1 per run. The `seen_papers.json`
file prevents re-scoring the same paper in future runs (unless it scores ≥ repeat threshold).

---

## Resetting seen papers

Delete `seen_papers.json` to treat all papers as new on the next run.
