#!/usr/bin/env bash
# ============================================================
#  Literature Scanner — Linux/macOS launcher
#  Called by cron (or run manually).
#
#  Edit PYTHON below, then create a .env file in this directory
#  (it is gitignored) with your credentials:
#
#    ANTHROPIC_BASE_URL=https://your-work-server/api/
#    ANTHROPIC_API_KEY=your-key-here
# ============================================================

# --- Path to your Python executable ---
#  Use `which python3` to find yours, or point at a conda/venv interpreter:
#    /home/yourname/miniconda3/envs/litscanner/bin/python
PYTHON=python3

# ============================================================
#  Do not edit below this line
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Load credentials from .env if present
if [ -f "$SCRIPT_DIR/.env" ]; then
    set -a
    # shellcheck source=/dev/null
    source "$SCRIPT_DIR/.env"
    set +a
fi

cd "$SCRIPT_DIR"
"$PYTHON" literature_scanner.py >> "$SCRIPT_DIR/scanner.log" 2>&1
