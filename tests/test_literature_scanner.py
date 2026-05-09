"""
Tests for literature_scanner.py.

Covers pure-Python functions only — no network calls, no Claude API.
"""

import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "literaturescanner"))
import literature_scanner as ls  # noqa: E402

# ---------------------------------------------------------------------------
# paper_id
# ---------------------------------------------------------------------------


def test_paper_id_length():
    assert len(ls.paper_id("https://arxiv.org/abs/2301.00001")) == 16


def test_paper_id_deterministic():
    url = "https://arxiv.org/abs/2301.00001"
    assert ls.paper_id(url) == ls.paper_id(url)


def test_paper_id_different_urls_differ():
    assert ls.paper_id("https://example.com/a") != ls.paper_id(
        "https://example.com/b"
    )


# ---------------------------------------------------------------------------
# build_interest_block
# ---------------------------------------------------------------------------


def test_build_interest_block_basic():
    assert ls.build_interest_block(["item1", "item2"]) == "- item1\n- item2"


def test_build_interest_block_empty():
    assert ls.build_interest_block([]) == ""


def test_build_interest_block_single():
    assert ls.build_interest_block(["only"]) == "- only"


# ---------------------------------------------------------------------------
# build_prompt
# ---------------------------------------------------------------------------

_PAPER = ls.Paper(
    title="A Study of Cu2IrO3",
    authors="Author A, Author B",
    abstract="We investigated Cu2IrO3 using XMCD at a synchrotron beamline.",
    url="https://example.com/paper1",
    published="2026-03-30",
    published_dt=datetime(2026, 3, 30, tzinfo=timezone.utc),
    source="Physical Review Letters",
    paper_id="abc123",
    score=0,
    reason="",
)

_CONFIG = {
    "interests": {
        "materials_specific": ["Cu2IrO3", "MnTe"],
        "materials_topics": ["altermagnets", "honeycomb iridates"],
        "techniques": ["XMCD", "RIXS"],
        "other": ["beamline instrumentation"],
    },
    "journals": {"Physical Review Letters": 8.6},
}


def test_build_prompt_contains_specific_material():
    prompt = ls.build_prompt(_PAPER, _CONFIG)
    assert "Cu2IrO3" in prompt


def test_build_prompt_contains_material_topic():
    prompt = ls.build_prompt(_PAPER, _CONFIG)
    assert "altermagnets" in prompt


def test_build_prompt_contains_technique():
    prompt = ls.build_prompt(_PAPER, _CONFIG)
    assert "XMCD" in prompt


def test_build_prompt_contains_impact_factor():
    prompt = ls.build_prompt(_PAPER, _CONFIG)
    assert "8.6" in prompt


def test_build_prompt_contains_paper_fields():
    prompt = ls.build_prompt(_PAPER, _CONFIG)
    assert "A Study of Cu2IrO3" in prompt
    assert "Author A, Author B" in prompt
    assert "Cu2IrO3 using XMCD" in prompt


def test_build_prompt_arxiv_shows_preprint_note():
    arxiv_paper = ls.Paper(
        title="arXiv Paper",
        authors="Author C",
        abstract="Abstract text.",
        url="https://arxiv.org/abs/2301.00001",
        published="2026-03-30",
        published_dt=datetime(2026, 3, 30, tzinfo=timezone.utc),
        source="arXiv: cond-mat.str-el",
        paper_id="def456",
    )
    prompt = ls.build_prompt(arxiv_paper, {"interests": {}, "journals": {}})
    assert "N/A (arXiv preprint)" in prompt


def test_build_prompt_unknown_journal():
    unknown_paper = ls.Paper(
        title="Paper",
        authors="Author",
        abstract="Abstract.",
        url="https://example.com/x",
        published="2026-03-30",
        published_dt=datetime(2026, 3, 30, tzinfo=timezone.utc),
        source="Unknown Journal",
        paper_id="ghi789",
    )
    prompt = ls.build_prompt(unknown_paper, {"interests": {}, "journals": {}})
    assert "unknown" in prompt


# ---------------------------------------------------------------------------
# score_color
# ---------------------------------------------------------------------------


def test_score_color_top():
    assert ls.score_color(10) == "#1a7f37"
    assert ls.score_color(9) == "#1a7f37"


def test_score_color_good():
    assert ls.score_color(8) == "#2da44e"
    assert ls.score_color(7) == "#2da44e"


def test_score_color_mid():
    assert ls.score_color(6) == "#9a6700"
    assert ls.score_color(5) == "#9a6700"


def test_score_color_low():
    assert ls.score_color(4) == "#6e7781"
    assert ls.score_color(1) == "#6e7781"


# ---------------------------------------------------------------------------
# get_data_dir
# ---------------------------------------------------------------------------


def test_get_data_dir_name():
    assert ls.get_data_dir().name == "literaturescanner"


def test_get_data_dir_is_absolute():
    assert ls.get_data_dir().is_absolute()


# ---------------------------------------------------------------------------
# load_env_file
# ---------------------------------------------------------------------------


def test_load_env_file_sets_variables(tmp_path):
    env_file = tmp_path / "env.txt"
    env_file.write_text("_LS_TEST_A=hello\n_LS_TEST_B=world\n")
    os.environ.pop("_LS_TEST_A", None)
    os.environ.pop("_LS_TEST_B", None)

    ls.load_env_file(env_file)

    assert os.environ["_LS_TEST_A"] == "hello"
    assert os.environ["_LS_TEST_B"] == "world"

    del os.environ["_LS_TEST_A"]
    del os.environ["_LS_TEST_B"]


def test_load_env_file_skips_comments(tmp_path):
    env_file = tmp_path / "env.txt"
    env_file.write_text("# comment\n_LS_TEST_C=value\n")
    os.environ.pop("_LS_TEST_C", None)

    ls.load_env_file(env_file)
    assert os.environ["_LS_TEST_C"] == "value"
    del os.environ["_LS_TEST_C"]


def test_load_env_file_does_not_override_existing(tmp_path):
    env_file = tmp_path / "env.txt"
    env_file.write_text("_LS_TEST_D=new\n")
    os.environ["_LS_TEST_D"] = "original"

    ls.load_env_file(env_file)
    assert os.environ["_LS_TEST_D"] == "original"
    del os.environ["_LS_TEST_D"]


def test_load_env_file_missing_file_is_noop(tmp_path):
    ls.load_env_file(tmp_path / "nonexistent.txt")  # should not raise


# ---------------------------------------------------------------------------
# load_config
# ---------------------------------------------------------------------------


def test_load_config_reads_toml(tmp_path):
    cfg = tmp_path / "config.toml"
    cfg.write_bytes(b"[scoring]\nmin_score = 7\nlookback_days = 3\n")
    result = ls.load_config(cfg)
    assert result["scoring"]["min_score"] == 7
    assert result["scoring"]["lookback_days"] == 3


def test_load_config_missing_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        ls.load_config(tmp_path / "missing.toml")


# ---------------------------------------------------------------------------
# parse_published
# ---------------------------------------------------------------------------


def test_parse_published_from_parsed_tuple():
    entry = {"published_parsed": time.gmtime(0)}
    dt = ls.parse_published(entry)
    assert dt is not None
    assert dt.year == 1970
    assert dt.tzinfo is not None


def test_parse_published_from_string():
    entry = {"published": "Mon, 01 Jan 2024 12:00:00 +0000"}
    dt = ls.parse_published(entry)
    assert dt is not None
    assert dt.year == 2024


def test_parse_published_missing_returns_none():
    assert ls.parse_published({}) is None


def test_parse_published_prefers_published_over_updated():
    entry = {
        "published_parsed": time.strptime("2024-01-01", "%Y-%m-%d"),
        "updated_parsed": time.strptime("2024-06-01", "%Y-%m-%d"),
    }
    dt = ls.parse_published(entry)
    assert dt.month == 1  # published, not updated


# ---------------------------------------------------------------------------
# render_html
# ---------------------------------------------------------------------------


def test_render_html_contains_paper_title():
    paper = ls.Paper(
        title="Quantum Magnetism in Cu2IrO3",
        authors="Author A",
        abstract="Abstract text.",
        url="https://example.com/p",
        published="2026-03-30",
        published_dt=datetime(2026, 3, 30, tzinfo=timezone.utc),
        source="Nature",
        paper_id="abc",
        score=9,
        reason="Directly studies Cu2IrO3.",
    )
    html = ls.render_html({"Nature": [paper]}, "2026-03-30", "1 paper found")
    assert "Quantum Magnetism in Cu2IrO3" in html
    assert "9/10" in html
    assert "Directly studies Cu2IrO3." in html
    assert "1 paper found" in html


def test_render_html_truncates_long_abstract():
    long_abstract = "x" * 1000
    paper = ls.Paper(
        title="Title",
        authors="Author",
        abstract=long_abstract,
        url="https://example.com",
        published="2026-03-30",
        published_dt=datetime(2026, 3, 30, tzinfo=timezone.utc),
        source="Nature",
        paper_id="abc",
        score=7,
        reason="Relevant.",
    )
    html = ls.render_html({"Nature": [paper]}, "2026-03-30", "")
    assert "…" in html


def test_render_html_multiple_sources():
    def make_paper(source, pid):
        return ls.Paper(
            title=f"Paper {pid}",
            authors="A",
            abstract="Abstract.",
            url=f"https://example.com/{pid}",
            published="2026-03-30",
            published_dt=datetime(2026, 3, 30, tzinfo=timezone.utc),
            source=source,
            paper_id=pid,
            score=8,
            reason="Relevant.",
        )

    papers_by_source = {
        "Nature": [make_paper("Nature", "p1")],
        "Physical Review Letters": [
            make_paper("Physical Review Letters", "p2")
        ],
    }
    html = ls.render_html(papers_by_source, "2026-03-30", "")
    assert "Nature" in html
    assert "Physical Review Letters" in html
    assert "Paper p1" in html
    assert "Paper p2" in html


# ---------------------------------------------------------------------------
# load_seen / save_seen / prune_seen
# ---------------------------------------------------------------------------


def test_load_seen_missing_returns_empty(tmp_path):
    assert ls.load_seen(tmp_path / "missing.json") == {}


def test_load_seen_malformed_returns_empty(tmp_path):
    p = tmp_path / "seen.json"
    p.write_text("{not valid json", encoding="utf-8")
    assert ls.load_seen(p) == {}


def test_load_seen_non_dict_returns_empty(tmp_path):
    p = tmp_path / "seen.json"
    p.write_text('["a", "b"]', encoding="utf-8")
    assert ls.load_seen(p) == {}


def test_save_then_load_roundtrip(tmp_path):
    p = tmp_path / "seen.json"
    seen = {"abc123": "2026-05-08T12:00:00+00:00", "def456": "2026-05-08T12:00:01+00:00"}
    ls.save_seen(p, seen)
    assert ls.load_seen(p) == seen


def test_save_seen_creates_parent_dir(tmp_path):
    p = tmp_path / "nested" / "dir" / "seen.json"
    ls.save_seen(p, {"x": "2026-05-08T00:00:00+00:00"})
    assert p.exists()
    assert json.loads(p.read_text()) == {"x": "2026-05-08T00:00:00+00:00"}


def test_prune_seen_drops_old_entries():
    now = datetime.now(timezone.utc)
    fresh = (now - timedelta(days=10)).isoformat()
    stale = (now - timedelta(days=120)).isoformat()
    seen = {"keep": fresh, "drop": stale}
    pruned = ls.prune_seen(seen, retention_days=90)
    assert "keep" in pruned
    assert "drop" not in pruned


def test_prune_seen_keeps_all_when_under_retention():
    now = datetime.now(timezone.utc)
    seen = {f"id{i}": (now - timedelta(days=i)).isoformat() for i in range(5)}
    pruned = ls.prune_seen(seen, retention_days=90)
    assert pruned == seen
