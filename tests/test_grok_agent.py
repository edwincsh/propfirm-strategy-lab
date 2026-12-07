"""Tests for the Grok research agent. No live network and no API key required."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from propfirm_lab.grok_agent import (
    FAMILY_KERN,
    KERN_NPARAMS,
    build_prompt,
    extract_json,
    known_variant,
    redact,
    summarize_results,
    validate_proposal,
)

REPO = Path(__file__).resolve().parents[1]
FIXTURE_JSON = REPO / "tests" / "fixtures" / "grok_agent_response.json"
FIXTURE_REPLY = REPO / "tests" / "fixtures" / "grok_agent_reply.md"


def test_prompt_is_self_contained_and_under_2000_words():
    prompt = build_prompt(summarize_results(REPO / "results"))
    words = prompt.split()
    assert 300 < len(words) < 2000
    # well under the cap, not just barely
    assert len(words) < 1500
    for needle in (
        "Flex 25k-style",
        "3,216",
        "```json",
        "k_drive",
        "proposals",
        "hypotheses",
        "T1",
        "zero-edge",
        "40%",
    ):
        assert needle in prompt
    # no local box paths, no emails, no firm name
    low = prompt.lower()
    assert "/workspace" not in low and "/home/box" not in low
    assert "lucid" not in low
    assert "@" not in prompt


def test_extract_json_from_fence_and_prose():
    bare = FIXTURE_JSON.read_text()
    obj = extract_json(bare)
    assert len(obj["proposals"]) == 4 and obj["note"].startswith("This is a fixture")

    messy = FIXTURE_REPLY.read_text()
    obj2 = extract_json(messy)
    assert obj2["proposals"][-1]["id"] == "Gbad"
    assert "structure" in obj2["note"].lower() or "fixture" in obj2["note"].lower()

    wrapped = "Sure.\n\n" + bare + "\n\nGood luck."
    assert extract_json(wrapped)["proposals"][0]["id"] == "G1"

    with pytest.raises(ValueError, match="Empty reply"):
        extract_json("   ")
    with pytest.raises(ValueError, match="Could not find"):
        extract_json("I think you should fade the open, no JSON here.")


def test_validate_proposal_accepts_t1_and_rejects_bad_specs():
    t1 = {
        "id": "T1",
        "rationale": "published",
        "symbol": "NQ",
        "family": "drive",
        "kern": "k_drive",
        "params": [186, 1, 0.15, 0, 0.3, 0, 1, 263, 0],
        "cfg": {"risk_usd": 500, "daily_profit_cap": 0, "daily_loss_cap": 0, "max_trades_day": 1},
    }
    got = validate_proposal(t1)
    assert got["kern"] == "k_drive" and len(got["params"]) == 9
    assert known_variant(got) is True

    with pytest.raises(ValueError, match="symbol"):
        validate_proposal({**t1, "symbol": "ES"})
    with pytest.raises(ValueError, match="needs 9 params"):
        validate_proposal({**t1, "params": [186, 1]})
    with pytest.raises(ValueError, match="belongs to"):
        validate_proposal({**t1, "family": "donch"})
    with pytest.raises(ValueError, match="risk_usd"):
        validate_proposal({**t1, "cfg": {**t1["cfg"], "risk_usd": 5}})
    with pytest.raises(ValueError, match="slot"):
        validate_proposal({**t1, "params": [186, 1, 0.15, 0, 0.3, 0, 1, 999, 0]})

    # a nearby tweak should not be in the published grid
    tweak = validate_proposal({**t1, "id": "G1", "params": [186, 3, 0.2, 0, 0.25, 0, 1.5, 263, 0]})
    assert known_variant(tweak) is False


def test_schema_covers_every_published_family():
    # every family the lab actually searches has a kern mapping and a matching param length
    from propfirm_lab.fastpass.variants import gen
    for v in gen():
        assert FAMILY_KERN[v["fam"]] == v["kern"]
        assert len(v["p"]) == KERN_NPARAMS[v["kern"]]


def test_redact_never_leaks_key():
    assert "[REDACTED]" in redact("Bearer sk-secret-123 is here", "sk-secret-123")
    assert "sk-secret-123" not in redact("sk-secret-123", "sk-secret-123")
    assert redact("hello", "") == "hello"


def test_manual_mode_writes_prompt_and_stops(tmp_path):
    out = tmp_path / "run"
    r = subprocess.run(
        [sys.executable, "-m", "propfirm_lab.grok_agent", "--mode", "manual", "--out", str(out),
         "--results-dir", str(REPO / "results")],
        cwd=REPO, capture_output=True, text=True,
        env={k: v for k, v in os.environ.items() if k != "XAI_API_KEY"},
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert (out / "prompt.md").is_file()
    assert not (out / "note.md").exists()
    assert "python -m propfirm_lab.grok_agent --ingest" in r.stdout
    # must not have attempted a network call or demanded a key
    assert "XAI_API_KEY is not set" not in r.stdout + r.stderr


def test_api_mode_without_key_fails_clearly():
    r = subprocess.run(
        [sys.executable, "-m", "propfirm_lab.grok_agent", "--mode", "api"],
        cwd=REPO, capture_output=True, text=True,
        env={k: v for k, v in os.environ.items() if k != "XAI_API_KEY"},
    )
    assert r.returncode != 0
    err = r.stdout + r.stderr
    assert "XAI_API_KEY is not set" in err
    assert "--mode manual" in err
    # the value of a key must never appear (there isn't one, but be strict)
    assert "Bearer" not in err


def test_ingest_parses_fenced_reply_and_backtests_on_synthetic(tmp_path):
    data = tmp_path / "data"
    results = tmp_path / "results"
    out = tmp_path / "run"
    env = dict(os.environ, PFL_DATA_DIR=str(data), PFL_RESULTS_DIR=str(results))
    env.pop("XAI_API_KEY", None)
    r = subprocess.run(
        [sys.executable, "-m", "propfirm_lab.grok_agent",
         "--ingest", str(FIXTURE_REPLY),
         "--out", str(out),
         "--results-dir", str(REPO / "results")],
        cwd=REPO, capture_output=True, text=True, env=env,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    note = (out / "note.md").read_text()
    assert "grok.com chat (manual)" in note
    assert "hypotheses, not edges" in note.lower() or "hypotheses, not edges" in note
    proposals = json.loads((out / "proposals.json").read_text())
    assert proposals["meta"]["source"] == "grok.com chat (manual)"
    assert proposals["meta"]["n_valid"] == 4
    assert proposals["meta"]["n_rejected"] == 1
    assert any(r["id"] == "Gbad" for r in proposals["rejected"])
    ev = json.loads((out / "results.json").read_text())
    assert ev["meta"]["source"] == "grok.com chat (manual)"
    # evaluation ran (synthetic fallback) and recorded pass rates for valid ones
    ok = [x for x in ev["results"] if x.get("ok")]
    assert len(ok) == 4
    assert all("oos_pass" in x for x in ok)
    assert "synthetic" in (ev["meta"].get("data") or "")
    # no secrets or box paths in written files
    blob = note + json.dumps(proposals) + json.dumps(ev)
    assert "/workspace" not in blob and "/home/box" not in blob
    assert "lucid" not in blob.lower()
    assert "XAI_API_KEY" not in blob


def test_dry_run_uses_fixture_and_does_not_hit_network(tmp_path, monkeypatch):
    # skip-eval so this stays fast and does not need a grid
    out = tmp_path / "run"
    r = subprocess.run(
        [sys.executable, "-m", "propfirm_lab.grok_agent", "--dry-run",
         "--skip-eval", "--out", str(out),
         "--results-dir", str(REPO / "results"),
         "--fixture", str(FIXTURE_JSON)],
        cwd=REPO, capture_output=True, text=True,
        env={k: v for k, v in os.environ.items() if k != "XAI_API_KEY"},
    )
    assert r.returncode == 0, r.stdout + r.stderr
    meta = json.loads((out / "proposals.json").read_text())["meta"]
    assert "dry-run fixture" in meta["source"]
    assert meta["n_valid"] == 4
    assert (out / "prompt.md").is_file()
