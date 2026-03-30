#!/usr/bin/env bash
# ============================================================
#  Literature Scanner — Linux/macOS launcher
#  Called by cron (or run manually).
#
#  Credentials and config are read from:
#    ~/.local/share/literaturescanner/env.txt
#    ~/.local/share/literaturescanner/config.toml
#
#  Copy env.txt and config.toml from this directory to that
#  location and fill in your credentials before running.
#
#  Edit PYTHON below to point at your Python interpreter.
# ============================================================

# --- Path to your Python executable ---
#  Use `which python3` to find yours, or point at a conda/venv interpreter:
#    /home/yourname/miniconda3/envs/literaturescanner/bin/python
PYTHON=python3

# ============================================================
#  Do not edit below this line
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

cd "$SCRIPT_DIR"
"$PYTHON" literature_scanner.py >> "$SCRIPT_DIR/scanner.log" 2>&1
