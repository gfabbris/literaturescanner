"""
Literature Scanner — Web UI

Run: python web_app.py [--port 5000] [--host 127.0.0.1]
Then open http://localhost:5000
"""

import argparse
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import tomlkit
from flask import (
    Flask,
    abort,
    jsonify,
    render_template,
    request,
    send_file,
)

app = Flask(__name__)
BASE_DIR = Path(__file__).parent

# Module-level scanner run state
_run_state: dict = {}


# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------


def get_data_dir():
    if sys.platform == "win32":
        base = Path(
            os.environ.get(
                "APPDATA",
                Path.home() / "AppData" / "Roaming",
            )
        )
    else:
        base = Path(
            os.environ.get(
                "XDG_DATA_HOME",
                Path.home() / ".local" / "share",
            )
        )
    return base / "literaturescanner"


def find_config_path():
    candidates = [
        get_data_dir() / "config.toml",
        BASE_DIR / "config.toml",
        BASE_DIR.parent / "config.toml",
    ]
    for p in candidates:
        if p.exists():
            return p
    return candidates[1]


def read_config():
    path = find_config_path()
    with open(path, encoding="utf-8") as f:
        return tomlkit.load(f), path


def _as_list(val):
    return list(val) if val else []


def config_to_dict(doc):
    interests = doc.get("interests", {})
    return {
        "interests": {
            "materials_specific": _as_list(interests.get("materials_specific")),
            "materials_topics": _as_list(interests.get("materials_topics")),
            "techniques": _as_list(interests.get("techniques")),
            "other": _as_list(interests.get("other")),
        },
        "journals": dict(doc.get("journals", {})),
        "feeds": dict(doc.get("feeds", {})),
        "scoring": {
            "min_score": int(doc.get("scoring", {}).get("min_score", 7)),
            "lookback_days": int(
                doc.get("scoring", {}).get("lookback_days", 7)
            ),
        },
        "api": {"model": str(doc.get("api", {}).get("model", ""))},
        "output": {
            "directory": str(doc.get("output", {}).get("directory", "digests"))
        },
    }


# ---------------------------------------------------------------------------
# Digest helpers
# ---------------------------------------------------------------------------

_DIGEST_RE = re.compile(r"^digest_(\d{4}-\d{2}-\d{2})_v(\d+)\.html$")


def find_digest_dir():
    doc, _ = read_config()
    raw = doc.get("output", {}).get("directory", "digests")
    path = Path(raw)
    if not path.is_absolute():
        path = BASE_DIR.parent / path
    return path


def find_digests():
    digest_dir = find_digest_dir()
    if not digest_dir.exists():
        return []
    by_date = {}
    for f in digest_dir.iterdir():
        m = _DIGEST_RE.match(f.name)
        if m:
            date, version = m.group(1), int(m.group(2))
            if date not in by_date or version > by_date[date][1]:
                by_date[date] = (f.name, version)
    sorted_dates = sorted(by_date.keys(), reverse=True)[:7]
    return [
        {
            "date": d,
            "filename": by_date[d][0],
            "version": by_date[d][1],
        }
        for d in sorted_dates
    ]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/digest/<path:filename>")
def serve_digest(filename):
    digest_dir = find_digest_dir().resolve()
    filepath = (digest_dir / filename).resolve()
    if not str(filepath).startswith(str(digest_dir)):
        abort(403)
    if not filepath.exists():
        abort(404)
    return send_file(filepath, mimetype="text/html")


@app.route("/api/digests")
def api_digests():
    return jsonify(find_digests())


@app.route("/api/config", methods=["GET"])
def api_config_get():
    doc, _ = read_config()
    return jsonify(config_to_dict(doc))


@app.route("/api/config", methods=["POST"])
def api_config_post():
    data = request.get_json(force=True)
    doc, path = read_config()

    # -- interests --
    interests = data.get("interests", {})
    for key in (
        "materials_specific",
        "materials_topics",
        "techniques",
        "other",
    ):
        if key in interests:
            doc["interests"][key] = interests[key]

    # -- journals --
    if "journals" in data:
        t = tomlkit.table()
        for label, value in data["journals"].items():
            t.add(label, float(value))
        doc["journals"] = t

    # -- feeds --
    if "feeds" in data:
        t = tomlkit.table()
        for label, url in data["feeds"].items():
            t.add(label, url)
        doc["feeds"] = t

    # -- scoring --
    scoring = data.get("scoring", {})
    if "min_score" in scoring:
        doc["scoring"]["min_score"] = int(scoring["min_score"])
    if "lookback_days" in scoring:
        doc["scoring"]["lookback_days"] = int(scoring["lookback_days"])

    # -- api --
    if "model" in data.get("api", {}):
        doc["api"]["model"] = data["api"]["model"]

    # -- output --
    if "directory" in data.get("output", {}):
        doc["output"]["directory"] = data["output"]["directory"]

    with open(path, "w", encoding="utf-8") as f:
        tomlkit.dump(doc, f)
    return jsonify({"status": "ok", "path": str(path)})


def _trigger_run(label: str = "manual") -> bool:
    """Launch the scanner subprocess. Returns False if already running."""
    proc = _run_state.get("process")
    if proc is not None and proc.poll() is None:
        return False

    log_path = BASE_DIR / "scanner.log"
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(
            f"\n{'=' * 60}\n"
            f"Run started at {time.strftime('%Y-%m-%d %H:%M:%S')}"
            f" ({label})\n"
            f"{'=' * 60}\n"
        )

    log_file = open(log_path, "a", encoding="utf-8")  # noqa: WPS515
    process = subprocess.Popen(
        [sys.executable, str(BASE_DIR / "literature_scanner.py")],
        cwd=str(BASE_DIR),
        stdout=log_file,
        stderr=log_file,
    )
    _run_state["process"] = process
    _run_state["log_file"] = log_file
    _run_state["start_time"] = time.time()
    return True


def _scheduler_loop(hour: int) -> None:
    """Daemon thread: fire the scanner once per day at the given hour."""
    last_run_date = None
    while True:
        now = datetime.now()
        if now.hour == hour and last_run_date != now.date():
            last_run_date = now.date()
            _trigger_run("scheduled")
        time.sleep(60)


@app.route("/api/run", methods=["POST"])
def api_run():
    if not _trigger_run("manual"):
        return jsonify({"status": "already_running"}), 409
    proc = _run_state["process"]
    return jsonify({"status": "started", "pid": proc.pid})


@app.route("/api/run/status")
def api_run_status():
    proc = _run_state.get("process")
    if proc is None:
        return jsonify({"status": "idle"})

    returncode = proc.poll()
    running = returncode is None
    elapsed = int(time.time() - _run_state.get("start_time", time.time()))

    log_path = BASE_DIR / "scanner.log"
    log_tail = ""
    if log_path.exists():
        with open(log_path, encoding="utf-8") as f:
            lines = f.readlines()
            log_tail = "".join(lines[-10:])

    if not running:
        lf = _run_state.pop("log_file", None)
        if lf:
            try:
                lf.close()
            except OSError:
                pass

    if running:
        return jsonify(
            {"status": "running", "elapsed": elapsed, "log": log_tail}
        )

    status = "done" if returncode == 0 else "error"
    return jsonify(
        {
            "status": status,
            "returncode": returncode,
            "elapsed": elapsed,
            "log": log_tail,
        }
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Literature Scanner Web UI")
    parser.add_argument(
        "--port", type=int, default=5000, help="Port to listen on"
    )
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind to")
    parser.add_argument(
        "--schedule-hour",
        type=int,
        default=2,
        help="Hour (0-23, local time) to run the scanner daily (default: 2)",
    )
    parser.add_argument(
        "--no-schedule",
        action="store_true",
        help="Disable the automatic daily run",
    )
    args = parser.parse_args()

    if not args.no_schedule:
        t = threading.Thread(
            target=_scheduler_loop,
            args=(args.schedule_hour,),
            daemon=True,
        )
        t.start()

    app.run(host=args.host, port=args.port, debug=False)
