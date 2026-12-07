"""Grok research agent: turn existing backtest results into a compact prompt, ask Grok for a
research note plus 3–5 new variant specs, validate those specs, and run them through the
evaluation simulator.

Two ways to talk to Grok (same prompt, same ingest/eval path):

  --mode manual   write results/grok_runs/<date>/prompt.md and stop. Paste that prompt into
                  Grok at grok.com or in the X app, save the reply, then:

  --ingest FILE   parse the reply (JSON in a fenced block or sitting in prose), validate,
                  backtest, write the note / proposals / results. Source is marked
                  "grok.com chat (manual)".

  --mode api      send the same prompt to the xAI Chat Completions API
                  (https://api.x.ai/v1, model grok-4.7). Needs XAI_API_KEY in the environment.
                  The key is never printed, logged, or written to disk.

  --dry-run       API path, but read a recorded fixture instead of calling the network
                  (used by tests, and for a no-key smoke run).

Grok's proposals are hypotheses to test, not edges. This module does not place trades.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path

import numpy as np

from .paths import CLEAN_DIR, RESULTS_DIR, REPO_ROOT, ensure
from .fastpass import engine as E, evalkit as K
from .fastpass.variants import gen as gen_variants

API_URL = "https://api.x.ai/v1/chat/completions"
# docs.x.ai (checked 7 Dec 2026): "For everything else, including code, use Grok 4.7."
DEFAULT_MODEL = "grok-4.7"
DEFAULT_FIXTURE = REPO_ROOT / "tests" / "fixtures" / "grok_agent_response.json"

KERN_NPARAMS = {
    "k_orb": 10,
    "k_drive": 9,
    "k_vwap": 10,
    "k_level": 12,
    "k_gap": 8,
    "k_event": 9,
    "k_donch": 10,
}

FAMILY_KERN = {
    "orb_follow": "k_orb", "orb_fade": "k_orb",
    "drive": "k_drive", "drive_fade": "k_drive",
    "vwap_mr": "k_vwap",
    "pdhl_break": "k_level", "pdhl_sweep": "k_level",
    "on_break": "k_level", "on_sweep": "k_level",
    "asia_break": "k_level", "asia_sweep": "k_level",
    "london_break": "k_level", "london_sweep": "k_level",
    "gap_fade": "k_gap", "gap_go": "k_gap",
    "evt_cpi_follow": "k_event", "evt_cpi_fade": "k_event",
    "evt_fomc_follow": "k_event", "evt_fomc_fade": "k_event",
    "evt_nfp_follow": "k_event", "evt_nfp_fade": "k_event",
    "evt_cpi_nfp_follow": "k_event", "evt_cpi_nfp_fade": "k_event",
    "donch": "k_donch", "donch_fade": "k_donch",
}

# Compact schema text baked into the prompt (slots are 5-minute bars, 0 = 18:00 ET previous evening).
SCHEMA_HELP = """\
Kernels and parameter vectors (lengths must match). Slots: 108=03:00, 172=08:20, 174=08:30, 186=09:30, 192=10:00, 240=14:00, 252=15:00, 263=15:55 ET. Targets: tgt_kind 0 = tgt_p x R, 1 = tgt_p x ADR, 2 = no target (time exit). evf 0 = every day, 1 = event days only, 2 = non-event days.

- k_orb (10) family orb_follow / orb_fade: open_slot, or_n (1-12), stop_mode (0 opposite OR extreme, 1 midpoint, 2 stop_p x ADR, 3 stop_p x OR range), stop_p, tgt_kind, tgt_p, cutoff_n, exit_slot, mode (0 follow, 1 fade), evf
- k_drive (9) family drive / drive_fade: open_slot, n_bars, th (x ADR), mode (0 drive, 1 fade), stop_p (x ADR), tgt_kind, tgt_p, exit_slot, evf
- k_vwap (10) family vwap_mr: k (sd bands), stop_p, tgt_kind, tgt_p, max_trades, start_slot, end_slot, exit_slot, evf, sd_floor (x ADR)
- k_level (12) family {pdhl,on,asia,london}_{break,sweep}: lvl (0 PDH/L, 1 overnight, 2 Asia, 3 London), mode (0 break, 1 sweep-reclaim), buf (x ADR), rb (reclaim bars), stop_mode (0 level/extreme, 1 stop_p x ADR), stop_p, tgt_kind, tgt_p, start_slot, end_slot, exit_slot, evf
- k_gap (8) family gap_fade / gap_go: th (x ADR), mode (0 fade, 1 go), delay_bars, stop_p, tgt_kind, tgt_p, exit_slot, evf
- k_event (9) family evt_{cpi,fomc,nfp,cpi_nfp}_{follow,fade}: evmask (1 CPI, 2 FOMC, 4 NFP, 5 CPI+NFP), n_bars, mode (0 follow, 1 fade), min_range (x ADR), stop_mode (0 reaction extreme, 1 stop_p x ADR), stop_p, tgt_kind, tgt_p, exit_slot
- k_donch (10) family donch / donch_fade: n (lookback bars), stop_p, tgt_kind, tgt_p, max_trades, start_slot, end_slot, exit_slot, evf, mode (0 follow, 1 fade)

cfg: risk_usd (50-2000), daily_profit_cap (0=off), daily_loss_cap (0=off), max_trades_day (1-10). symbol is NQ or GC.

Already published, do not repeat identically:
- T1 NQ drive SAFE params [186, 1, 0.15, 0, 0.3, 0, 1, 263, 0] cfg risk_usd=500, caps 0, max_trades_day=1
- T2 NQ donch FAST params [12, 0.3, 2, 0, 2, 192, 252, 263, 0, 0] cfg risk_usd=800, daily_profit_cap=450, max_trades_day=3
- T3 NQ evt_cpi_nfp_fade SAFE params [5, 2, 1, 0, 1, 0.4, 1, 0.3, 263] cfg risk_usd=650, caps 0, max_trades_day=1
"""

RESPONSE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "note": {
            "type": "string",
            "description": "Plain-English research note on what the results show. Honest; no claim of a tradable edge.",
        },
        "proposals": {
            "type": "array",
            "minItems": 3,
            "maxItems": 5,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "id": {"type": "string"},
                    "rationale": {"type": "string"},
                    "symbol": {"type": "string", "enum": ["NQ", "GC"]},
                    "family": {"type": "string"},
                    "kern": {
                        "type": "string",
                        "enum": list(KERN_NPARAMS),
                    },
                    "params": {"type": "array", "items": {"type": "number"}},
                    "cfg": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "risk_usd": {"type": "number"},
                            "daily_profit_cap": {"type": "number"},
                            "daily_loss_cap": {"type": "number"},
                            "max_trades_day": {"type": "integer"},
                        },
                        "required": [
                            "risk_usd",
                            "daily_profit_cap",
                            "daily_loss_cap",
                            "max_trades_day",
                        ],
                    },
                },
                "required": ["id", "rationale", "symbol", "family", "kern", "params", "cfg"],
            },
        },
    },
    "required": ["note", "proposals"],
}


def _today() -> str:
    return date.today().isoformat()


def _now_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def redact(text: str, secret: str | None) -> str:
    if not secret:
        return text
    return text.replace(secret, "[REDACTED]")


def default_run_dir() -> Path:
    return RESULTS_DIR / "grok_runs" / _today()


def display_path(p: Path) -> str:
    """Path relative to the repo when possible, so CLI output never leaks a machine path."""
    try:
        return Path(p).resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return Path(p).name


def latest_run_dir() -> Path | None:
    root = RESULTS_DIR / "grok_runs"
    if not root.is_dir():
        return None
    dated = sorted(p for p in root.iterdir() if p.is_dir() and (p / "prompt.md").is_file())
    return dated[-1] if dated else None


# ---------------------------------------------------------------- summary + prompt


def _pct(x, nd=1):
    try:
        return None if x is None else round(float(x), nd)
    except (TypeError, ValueError):
        return None


def summarize_results(results_dir: Path | None = None) -> dict:
    """Compact numbers from committed result files (no market data required)."""
    rd = Path(results_dir or RESULTS_DIR)
    out: dict = {"results_dir": "results/"}
    final_path = rd / "fastpass_final.json"
    if final_path.is_file():
        final = json.loads(final_path.read_text())
        cands = []
        for tag, row in final.items():
            oos = row.get("OOS_mode0") or {}
            cons = row.get("OOS_mode1") or {}
            zero = row.get("OOS_zero_edge") or {}
            tv_r = row.get("tv_recent") or {}
            cands.append({
                "tag": tag,
                "name": row.get("name"),
                "family": row.get("fam"),
                "rule": row.get("rule"),
                "cfg": row.get("cfg"),
                "params": row.get("params"),
                "oos_pass_pct": _pct(oos.get("pass_pct")),
                "oos_fail_pct": _pct(oos.get("fail_pct")),
                "oos_open_pct": _pct(oos.get("open_pct")),
                "oos_zero_edge_pct": _pct(zero.get("pass_pct")),
                "oos_conservative_pct": _pct(cons.get("pass_pct")),
                "median_sessions": oos.get("med_days"),
                "w3_pct": _pct(oos.get("w3")),
                "ci90": [_pct(x, 0) for x in row.get("OOS_pass_ci90") or []],
                "by_year_oos_pass": row.get("by_year_oos_pass"),
                "recent": {
                    "range": tv_r.get("range"),
                    "net_profit": tv_r.get("net_profit"),
                    "profit_factor": tv_r.get("profit_factor"),
                    "trades": tv_r.get("trades"),
                } if tv_r else None,
            })
        out["candidates"] = cands
    edge_path = rd / "edge_scan_summary.csv"
    if edge_path.is_file():
        import pandas as pd
        df = pd.read_csv(edge_path)
        n = len(df)
        pos = int((df["avgR_OOS"] > 0).sum()) if n else 0
        out["edge_scan"] = {
            "n": n,
            "oos_positive_n": pos,
            "oos_positive_pct": _pct(100 * pos / n if n else 0),
            "median_oos_R": _pct(float(df["avgR_OOS"].median()), 2) if n else None,
            "is_oos_corr": _pct(float(df["avgR_IS"].corr(df["avgR_OOS"])), 2) if n else None,
            "n_is_t_gt_2": int((df["t_IS"] > 2).sum()) if n else 0,
            "n_oos_t_gt_2": int((df["t_OOS"] > 2).sum()) if n else 0,
        }
    lb_path = rd / "fastpass_leaderboard.csv"
    if lb_path.is_file():
        import pandas as pd
        lb = pd.read_csv(lb_path)
        safe = lb[lb["rule"] == "SAFE"] if "rule" in lb.columns else lb
        if len(safe):
            beat = int((safe["OOS"] > safe["zero"]).sum()) if "zero" in safe.columns else None
            top = safe.assign(gap=safe["OOS"] - safe["zero"]).sort_values("gap", ascending=False).head(5)
            out["leaderboard"] = {
                "n_safe": int(len(safe)),
                "n_safe_beat_zero_edge": beat,
                "top_by_oos_minus_zero": [
                    {k: (None if (isinstance(v, float) and (v != v)) else v)
                     for k, v in r.items()}
                    for r in top[["sym", "fam", "OOS", "zero", "med", "net"]].round(1).to_dict("records")
                ],
            }
    port_path = rd / "fastpass_portfolio.json"
    if port_path.is_file():
        port = json.loads(port_path.read_text())
        best = None
        for _, v in port.items():
            if best is None or v.get("OOS_pass_eod", 0) > best.get("OOS_pass_eod", 0):
                best = v
        if best:
            out["best_portfolio"] = {
                "families": best.get("families"),
                "oos_pass_eod": _pct(best.get("OOS_pass_eod")),
                "oos_pass_conservative": _pct(best.get("OOS_pass_conservative")),
                "oos_net_usd": round(float(best.get("OOS_net_usd", 0))),
            }
    return out


def _fmt_cand(c: dict) -> str:
    ci = c.get("ci90") or []
    ci_s = f" (90% CI {ci[0]:.0f}–{ci[1]:.0f})" if len(ci) == 2 and ci[0] is not None else ""
    rec = c.get("recent") or {}
    rec_s = ""
    if rec.get("net_profit") is not None:
        rec_s = (f" Recent {rec.get('range')}: net ${rec['net_profit']:,}, "
                 f"PF {rec.get('profit_factor')}, {rec.get('trades')} trades.")
    return (
        f"- {c['tag']} {c.get('name')} [{c.get('family')}, {c.get('rule')}], cfg {c.get('cfg')}: "
        f"OOS pass {c.get('oos_pass_pct')}%{ci_s}, zero-edge {c.get('oos_zero_edge_pct')}%, "
        f"conservative {c.get('oos_conservative_pct')}%, median {c.get('median_sessions')} sessions, "
        f"pass-in-≤3-sessions {c.get('w3_pct')}%.{rec_s}"
    )


def build_prompt(summary: dict | None = None) -> str:
    """Self-contained prompt, kept well under 2,000 words, for grok.com or the API."""
    s = summary if summary is not None else summarize_results()
    es = s.get("edge_scan") or {}
    lb = s.get("leaderboard") or {}
    port = s.get("best_portfolio") or {}
    cand_lines = "\n".join(_fmt_cand(c) for c in s.get("candidates") or [])
    top = lb.get("top_by_oos_minus_zero") or []
    top_s = "; ".join(
        f"{r['sym']} {r['fam']} OOS {r['OOS']}% vs zero {r['zero']}%" for r in top
    ) or "n/a"
    port_s = ""
    if port:
        port_s = (f"Best portfolio in the committed run ({', '.join(port.get('families') or [])}): "
                  f"OOS pass {port.get('oos_pass_eod')}% "
                  f"(conservative {port.get('oos_pass_conservative')}%), "
                  f"net ${port.get('oos_net_usd'):,}. Combining families did not change the picture much.")
    prompt = f"""You are helping with research on systematic NQ and GC futures strategies, tested against a Flex 25k-style prop-firm evaluation. This is research only: do not give trade advice, do not claim a tradable edge, and do not invent numbers I did not supply.

## What I already ran
I backtested 1,608 variants on each of NQ and GC (3,216 total) with commissions and 1 tick of slippage. Parameters were chosen on data through 2017 only, then frozen and tested on 2018–2026. The evaluation modelled here: $1,250 profit target; $1,000 trailing drawdown from the highest end-of-day balance, locked at +$100 once end-of-day profit is at least +$1,100; a 40% consistency rule (so three sessions is the fastest possible pass); a 20-micro contract cap; a 60-session attempt horizon. "Conservative" mode trails the drawdown from the intraday high-water mark. A zero-edge benchmark is the same trades with P&L shifted to $0 expectancy — a pass rate near that benchmark is mostly the rule structure, not skill.

### Edge scan
{es.get('n', 'n/a')} variants had enough trades to score. {es.get('oos_positive_n', 'n/a')} ({es.get('oos_positive_pct')}%) had positive out-of-sample expectancy. Median OOS expectancy was {es.get('median_oos_R')}R. In-sample vs out-of-sample expectancy correlation was {es.get('is_oos_corr')}. {es.get('n_is_t_gt_2')} variant(s) had in-sample t-stat > 2; {es.get('n_oos_t_gt_2')} had out-of-sample t-stat > 2 (those were on NQ).

### Nominated candidates (out-of-sample 2018–2026)
{cand_lines or '(candidate file not found)'}

Of {lb.get('n_safe', 'n/a')} SAFE-rule family picks, {lb.get('n_safe_beat_zero_edge', 'n/a')} beat the zero-edge benchmark. Largest OOS-minus-zero gaps: {top_s}. {port_s}

## What I need
(a) A plain-English research note on what these results actually show, including the negative findings (most variants lose after costs; a pass rate is mostly structure; nothing reliably passes in 2–3 days; T2 collapses under the conservative rule; T1 is regime-dependent).
(b) 3–5 concrete next strategy variants as JSON parameter specs this lab can run. Use the schema below. Prefer modest, testable tweaks or nearby hypotheses — not a new engine, and not an identical copy of T1/T2/T3. Each rationale should say why the tweak is worth a test. Treat them as hypotheses, not edges.

## Parameter schema
{SCHEMA_HELP}

## Reply format
Put your entire answer in **one** markdown fenced JSON block (```json ... ```) and do not include any other JSON. The object must be:

{{
  "note": "<markdown research note, 200-400 words>",
  "proposals": [
    {{
      "id": "G1",
      "rationale": "<one or two sentences>",
      "symbol": "NQ",
      "family": "drive",
      "kern": "k_drive",
      "params": [186, 3, 0.2, 0, 0.25, 0, 1.5, 263, 0],
      "cfg": {{"risk_usd": 500, "daily_profit_cap": 0, "daily_loss_cap": 0, "max_trades_day": 1}}
    }}
  ]
}}

The example params above are illustrative only — invent your own valid specs. Use 3 to 5 proposals. Keep every params vector the exact length for its kern.
"""
    return prompt.strip() + "\n"


# ---------------------------------------------------------------- parse + validate


def extract_json(text: str) -> dict:
    """Pull a research-response object out of a Grok reply. Tolerant of fences and prose."""
    if not text or not text.strip():
        raise ValueError("Empty reply; nothing to parse.")
    raw = text.strip()
    # 1) fenced blocks, prefer one that contains "proposals"
    fences = re.findall(r"```(?:json|JSON)?\s*(\{.*?\})\s*```", raw, flags=re.DOTALL)
    candidates = list(fences)
    # 2) first-brace to last-brace
    i, j = raw.find("{"), raw.rfind("}")
    if i != -1 and j > i:
        candidates.append(raw[i:j + 1])
    errors = []
    for blob in candidates:
        try:
            obj = json.loads(blob)
        except json.JSONDecodeError as e:
            errors.append(str(e))
            continue
        if isinstance(obj, dict) and ("proposals" in obj or "note" in obj):
            if "proposals" not in obj:
                obj["proposals"] = []
            if "note" not in obj:
                # prose around the fence may be the note
                pre = re.split(r"```", raw, maxsplit=1)[0].strip()
                obj["note"] = pre or ""
            return obj
    raise ValueError(
        "Could not find a JSON object with a 'proposals' (or 'note') field in the reply. "
        "Ask Grok to return one fenced JSON block as in the prompt. "
        + (f"Parser notes: {errors[:2]}" if errors else "")
    )


def _num(x):
    if isinstance(x, bool) or x is None:
        raise ValueError("expected a number")
    return float(x)


def validate_proposal(raw: dict) -> dict:
    """Return a normalised proposal or raise ValueError with a short reason."""
    if not isinstance(raw, dict):
        raise ValueError("proposal is not an object")
    pid = str(raw.get("id") or "").strip() or "G?"
    symbol = str(raw.get("symbol") or "").upper().strip()
    if symbol not in ("NQ", "GC"):
        raise ValueError(f"{pid}: symbol must be NQ or GC")
    kern = str(raw.get("kern") or "").strip()
    if kern not in KERN_NPARAMS:
        raise ValueError(f"{pid}: unknown kern {kern!r}")
    family = str(raw.get("family") or "").strip()
    if not family or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,40}", family):
        raise ValueError(f"{pid}: family must be a short identifier")
    if family in FAMILY_KERN and FAMILY_KERN[family] != kern:
        raise ValueError(f"{pid}: family {family} belongs to {FAMILY_KERN[family]}, not {kern}")
    params = raw.get("params")
    if not isinstance(params, (list, tuple)):
        raise ValueError(f"{pid}: params must be a list")
    n = KERN_NPARAMS[kern]
    if len(params) != n:
        raise ValueError(f"{pid}: {kern} needs {n} params, got {len(params)}")
    try:
        params = [_num(x) for x in params]
    except ValueError:
        raise ValueError(f"{pid}: params must be numbers") from None
    # slot-ish values (anything we treat as a bar index) should be in 0..275
    slot_idx = {
        "k_orb": (0, 7), "k_drive": (0, 7), "k_vwap": (5, 6, 7),
        "k_level": (8, 9, 10), "k_gap": (6,), "k_event": (8,), "k_donch": (5, 6, 7),
    }
    for i in slot_idx[kern]:
        if not (0 <= params[i] <= 275):
            raise ValueError(f"{pid}: params[{i}] slot {params[i]} is out of 0..275")
    cfg_in = raw.get("cfg") or {}
    if not isinstance(cfg_in, dict):
        raise ValueError(f"{pid}: cfg must be an object")
    try:
        cfg = {
            "risk_usd": _num(cfg_in.get("risk_usd")),
            "daily_profit_cap": _num(cfg_in.get("daily_profit_cap", 0)),
            "daily_loss_cap": _num(cfg_in.get("daily_loss_cap", 0)),
            "max_trades_day": int(_num(cfg_in.get("max_trades_day"))),
        }
    except (TypeError, ValueError):
        raise ValueError(f"{pid}: cfg is missing numeric fields") from None
    if not (50 <= cfg["risk_usd"] <= 2000):
        raise ValueError(f"{pid}: risk_usd must be 50-2000")
    if not (0 <= cfg["daily_profit_cap"] <= 5000) or not (0 <= cfg["daily_loss_cap"] <= 5000):
        raise ValueError(f"{pid}: daily caps must be 0-5000 (0 = off)")
    if not (1 <= cfg["max_trades_day"] <= 10):
        raise ValueError(f"{pid}: max_trades_day must be 1-10")
    return {
        "id": pid,
        "rationale": str(raw.get("rationale") or "").strip(),
        "symbol": symbol,
        "family": family,
        "kern": kern,
        "params": params,
        "cfg": cfg,
    }


def known_variant(proposal: dict) -> bool:
    """True if this (kern, params) is already in the published 1,608-variant grid (any family)."""
    key = (proposal["kern"], tuple(round(x, 6) for x in proposal["params"]))
    for v in gen_variants():
        if (v["kern"], tuple(round(float(x), 6) for x in v["p"])) == key:
            return True
    return False


# ---------------------------------------------------------------- eval


def _window_ok(data: K.Data, split: str) -> bool:
    s_lo, s_hi, e_hi = data.win[split]
    return e_hi > s_lo and s_hi > s_lo


def _brief_metrics(m: dict) -> dict:
    return {
        "n_attempts": m.get("n"),
        "pass_pct": _pct(m.get("pass_pct")),
        "fail_pct": _pct(m.get("fail_pct")),
        "open_pct": _pct(m.get("open_pct")),
        "median_sessions": m.get("med_days"),
        "w3_pct": _pct(m.get("w3")),
        "w5_pct": _pct(m.get("w5")),
        "w10_pct": _pct(m.get("w10")),
    }


def evaluate_proposal(proposal: dict, data_cache: dict) -> dict:
    sym = proposal["symbol"]
    if sym not in data_cache:
        data_cache[sym] = K.Data(sym)
    D = data_cache[sym]
    if not _window_ok(D, "OOS"):
        raise RuntimeError(f"{proposal['id']}: out-of-sample window is too short on {sym}")
    rec = D.trades(proposal["kern"], proposal["params"])
    cfg = proposal["cfg"]
    arr = D.day(rec, cfg["risk_usd"], cfg["daily_profit_cap"], cfg["daily_loss_cap"], cfg["max_trades_day"])
    oos = D.win["OOS"]
    s_lo, s_hi, e_hi = oos
    m0 = K.metrics(arr, oos, 0)
    m1 = K.metrics(arr, oos, 1)
    a0 = D.day(rec, cfg["risk_usd"], 0, 0, cfg["max_trades_day"])
    mu = a0[0][s_lo:e_hi].sum() / max(a0[4][s_lo:e_hi].sum(), 1)
    z = K.metrics(D.day(rec, cfg["risk_usd"], cfg["daily_profit_cap"], cfg["daily_loss_cap"],
                        cfg["max_trades_day"], demean=mu), oos, 0)
    mask = D.yr >= 2018
    pnl, ntr = arr[0][mask], arr[4][mask]
    n_trades = int(ntr.sum())
    dates = np.asarray(D.dates)
    oos_dates = dates[mask] if len(dates) == len(mask) else dates
    # per-trade expectancy in R on OOS days (points / risk, before sizing)
    avg_r = None
    if rec.shape[0]:
        day = rec[:, E.R_DAY].astype(int)
        oos_tr = (day >= 0) & (day < len(D.yr)) & (D.yr[np.clip(day, 0, len(D.yr) - 1)] >= 2018)
        risk = rec[oos_tr, E.R_RISK]
        pts = rec[oos_tr, E.R_PTS]
        ok = risk > 0
        if ok.any():
            avg_r = round(float((pts[ok] / risk[ok]).mean()), 3)
    return {
        "id": proposal["id"],
        "symbol": sym,
        "family": proposal["family"],
        "kern": proposal["kern"],
        "n_trades_oos": n_trades,
        "n_trades_all": int(len(rec)),
        "avg_R_oos": avg_r,
        "oos_pass": _brief_metrics(m0),
        "oos_conservative": _brief_metrics(m1),
        "oos_zero_edge": _brief_metrics(z),
        "oos_net_usd": round(float(pnl.sum()), 2),
        "oos_trade_days": int((ntr > 0).sum()),
        "oos_range": f"{oos_dates[0] if len(oos_dates) else '?'} to {oos_dates[-1] if len(oos_dates) else '?'}",
        "in_published_grid": known_variant(proposal),
    }


def grid_available(symbols: list[str] | None = None) -> list[str]:
    missing = []
    for sym in symbols or ("NQ", "GC"):
        if not (CLEAN_DIR / f"{sym}_grid.npz").is_file():
            missing.append(sym)
    return missing


def prepare_data(synthetic: bool = False) -> str:
    """Return a short, path-free label describing the data used for evaluation.

    Never overwrites an existing grid. If no grid is present, a synthetic no-edge
    sample is built under the current data dir (git-ignored).
    """
    missing = grid_available(["NQ", "GC"])
    if not missing:
        return "historical 5-minute grid (local; market data is not in the git repository)"
    _write_synthetic_grid()
    return "synthetic no-edge sample (no historical grid was available; numbers are a plumbing check only)"


def _write_synthetic_grid() -> None:
    """Build a small no-edge sample under the current PFL_DATA_DIR (git-ignored)."""
    from . import sample_data
    from .fastpass import build_grid
    ensure(CLEAN_DIR)
    for sym in ("NQ", "GC"):
        if not (CLEAN_DIR / f"{sym}_5m.parquet").is_file():
            df = sample_data.make_symbol(sym, 2016, 2020, seed=7)
            df.to_parquet(CLEAN_DIR / f"{sym}_5m.parquet")
    # build_grid.main reads argv; call the functions it uses if we can, else subprocess
    argv = sys.argv
    try:
        sys.argv = ["build_grid", "--symbols", "NQ", "GC"]
        build_grid.main()
    finally:
        sys.argv = argv


# ---------------------------------------------------------------- API


def chat_completions(payload: dict, api_key: str, timeout: int = 180) -> dict:
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        API_URL,
        data=data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "propfirm-strategy-lab/0.1",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode()
    except urllib.error.HTTPError as e:
        err = redact(e.read().decode(errors="replace")[:1500], api_key)
        raise RuntimeError(f"xAI API error {e.code}: {err}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"xAI API request failed: {e.reason}") from None
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        raise RuntimeError("xAI API returned non-JSON") from None


def request_payload(prompt: str, model: str) -> dict:
    return {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": "You are a careful research assistant. Be honest about negative results. Never claim a tradable edge.",
            },
            {"role": "user", "content": prompt},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "grok_research",
                "schema": RESPONSE_SCHEMA,
            },
        },
    }


def parse_api_response(resp: dict) -> str:
    """Return the assistant message text from a chat.completions body."""
    try:
        content = resp["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as e:
        raise RuntimeError(f"Unexpected API response shape: {e}") from None
    if isinstance(content, list):
        content = "".join(
            part.get("text", "") if isinstance(part, dict) else str(part) for part in content
        )
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("API response had an empty message")
    return content


# ---------------------------------------------------------------- write outputs + CLI


def write_prompt(out_dir: Path, prompt: str) -> Path:
    ensure(out_dir)
    path = out_dir / "prompt.md"
    path.write_text(prompt, encoding="utf-8")
    return path


def process_reply(
    reply_text: str,
    out_dir: Path,
    source: str,
    *,
    synthetic: bool = False,
    skip_eval: bool = False,
    model: str | None = None,
) -> dict:
    """Validate proposals, optionally backtest, write note / proposals / results. Returns a summary dict."""
    ensure(out_dir)
    parsed = extract_json(reply_text)
    note = str(parsed.get("note") or "").strip()
    raw_props = parsed.get("proposals") or []
    validated = []
    rejected = []
    for i, raw in enumerate(raw_props):
        try:
            validated.append(validate_proposal(raw))
        except ValueError as e:
            rejected.append({"index": i, "id": (raw or {}).get("id") if isinstance(raw, dict) else None,
                             "error": str(e), "raw": raw})

    data_label = None
    evals = []
    if not skip_eval and validated:
        data_label = prepare_data(synthetic=synthetic)
        cache = {}
        for p in validated:
            try:
                evals.append({"proposal": p, "ok": True, **evaluate_proposal(p, cache)})
            except Exception as e:  # keep going if one variant blows up
                evals.append({"proposal": p, "ok": False, "id": p["id"], "error": str(e)})

    # never persist anything that could look like a secret
    meta = {
        "source": source,
        "date": _today(),
        "written_at_local": _now_stamp(),
        "model": model,
        "n_proposals_returned": len(raw_props),
        "n_valid": len(validated),
        "n_rejected": len(rejected),
        "data": data_label,
        "note": "Grok proposals are hypotheses to test, not edges. Research only, not financial advice.",
    }
    (out_dir / "note.md").write_text(
        _note_page(note, meta, evals, rejected), encoding="utf-8"
    )
    (out_dir / "proposals.json").write_text(
        json.dumps({"meta": meta, "proposals": validated, "rejected": rejected}, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / "results.json").write_text(
        json.dumps({"meta": meta, "results": evals}, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    return {"meta": meta, "n_valid": len(validated), "n_rejected": len(rejected), "out_dir": str(out_dir)}


def _note_page(note: str, meta: dict, evals: list, rejected: list) -> str:
    lines = [
        "# Grok research note",
        "",
        f"_Source: {meta['source']}. Date: {meta['date']}. "
        f"{'Model: ' + meta['model'] + '. ' if meta.get('model') else ''}"
        "These proposals are hypotheses, not edges. Research only, not financial advice._",
        "",
        note or "_(no note field in the reply)_",
        "",
        "## Backtest of the proposed variants",
        "",
    ]
    if meta.get("data"):
        lines.append(f"Data: {meta['data']}.")
        lines.append("")
    if not evals:
        lines.append("No valid proposals were evaluated" +
                     (" (evaluation skipped)." if meta.get("data") is None else "."))
    for ev in evals:
        if not ev.get("ok"):
            lines.append(f"- **{ev.get('id')}**: evaluation failed: {ev.get('error')}")
            continue
        p = ev["oos_pass"]
        z = ev["oos_zero_edge"]
        c = ev["oos_conservative"]
        grid = " (already in the published 1,608-variant grid)" if ev.get("in_published_grid") else ""
        avg_r = ev.get("avg_R_oos")
        r_s = f", expectancy {avg_r}R" if avg_r is not None else ""
        lines.append(
            f"- **{ev['id']}** {ev['symbol']} {ev['family']}{grid}: "
            f"OOS pass {p['pass_pct']}% vs zero-edge {z['pass_pct']}%, "
            f"conservative {c['pass_pct']}%, median sessions {p['median_sessions']}, "
            f"pass-in-≤3 {p['w3_pct']}%{r_s}, "
            f"{ev['n_trades_oos']} OOS trades, net ${ev['oos_net_usd']:,}."
        )
    if rejected:
        lines += ["", "## Rejected proposals", ""]
        for r in rejected:
            lines.append(f"- {r.get('id') or r.get('index')}: {r['error']}")
    lines.append("")
    return "\n".join(lines)


def _require_api_key() -> str:
    key = os.environ.get("XAI_API_KEY") or ""
    if not key.strip():
        raise SystemExit(
            "XAI_API_KEY is not set. For a no-credit run, use manual mode:\n"
            "  python -m propfirm_lab.grok_agent --mode manual\n"
            "then paste results/grok_runs/<date>/prompt.md into Grok (grok.com or the X app),\n"
            "save the reply, and run:\n"
            "  python -m propfirm_lab.grok_agent --ingest path/to/reply.md\n"
            "Or set XAI_API_KEY in the environment (never in a file committed to git) and use --mode api."
        )
    return key.strip()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Grok research agent for propfirm-strategy-lab (research only, no live trading)."
    )
    ap.add_argument("--mode", choices=("manual", "api"), default=None,
                    help="manual: write the prompt and stop. api: call api.x.ai (needs XAI_API_KEY).")
    ap.add_argument("--ingest", metavar="FILE",
                    help="Parse a saved Grok reply, validate proposals, and backtest them.")
    ap.add_argument("--dry-run", action="store_true",
                    help="API path only: use a recorded fixture response, no network and no key.")
    ap.add_argument("--out", type=Path, default=None, help="Output directory (default: results/grok_runs/<today>).")
    ap.add_argument("--model", default=DEFAULT_MODEL, help=f"xAI model name (default {DEFAULT_MODEL}).")
    ap.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE, help="Fixture file for --dry-run.")
    ap.add_argument("--synthetic", action="store_true",
                    help="Accepted for compatibility. Existing grids are never overwritten; a synthetic sample is used only when no grid is found.")
    ap.add_argument("--skip-eval", action="store_true", help="Parse and validate only; do not backtest.")
    ap.add_argument("--results-dir", type=Path, default=None,
                    help="Where to read existing backtest summaries (default: results/).")
    args = ap.parse_args(argv)

    if args.ingest and args.dry_run:
        raise SystemExit("Use either --ingest or --dry-run, not both.")
    if args.mode == "manual" and (args.ingest or args.dry_run):
        raise SystemExit("--mode manual only writes the prompt; use --ingest for a saved reply.")

    out_dir = Path(args.out) if args.out else (
        latest_run_dir() if args.ingest else default_run_dir()
    )
    if out_dir is None:
        out_dir = default_run_dir()

    summary = summarize_results(args.results_dir)
    prompt = build_prompt(summary)

    # ---- manual: write prompt and stop
    if args.mode == "manual" or (args.mode is None and not args.ingest and not args.dry_run
                                 and not os.environ.get("XAI_API_KEY")):
        # default with no key and no ingest is manual (don't demand a paid API)
        if args.mode == "api" and not args.dry_run:
            _require_api_key()  # will exit
        path = write_prompt(out_dir, prompt)
        words = len(prompt.split())
        print(f"Wrote {display_path(path)} ({words} words).")
        print("Paste that prompt into Grok at grok.com or in the X app, save the full reply, then run:")
        print(f"  python -m propfirm_lab.grok_agent --ingest path/to/reply.md --out {display_path(out_dir)}")
        return 0

    # ---- ingest a saved reply
    if args.ingest:
        reply_path = Path(args.ingest)
        if not reply_path.is_file():
            raise SystemExit(f"Reply file not found: {reply_path}")
        reply_text = reply_path.read_text(encoding="utf-8", errors="replace")
        # keep a copy next to the outputs (the reply should not contain secrets)
        ensure(out_dir)
        if not (out_dir / "prompt.md").is_file():
            write_prompt(out_dir, prompt)
        (out_dir / "reply.md").write_text(reply_text, encoding="utf-8")
        info = process_reply(
            reply_text, out_dir, source="grok.com chat (manual)",
            synthetic=args.synthetic, skip_eval=args.skip_eval,
        )
        print(f"Ingested {display_path(reply_path) if reply_path.is_absolute() else reply_path}. Valid proposals: {info['n_valid']}, rejected: {info['n_rejected']}.")
        print(f"Wrote note.md, proposals.json, results.json under {display_path(out_dir)}")
        return 0

    # ---- API (live or dry-run)
    write_prompt(out_dir, prompt)
    if args.dry_run:
        fixture = Path(args.fixture)
        if not fixture.is_file():
            raise SystemExit(f"Fixture not found: {fixture}")
        raw = fixture.read_text(encoding="utf-8")
        # fixture may be a chat.completions body or a bare {note, proposals} / fenced reply
        try:
            obj = json.loads(raw)
            reply_text = parse_api_response(obj) if "choices" in obj else raw
        except (json.JSONDecodeError, RuntimeError):
            reply_text = raw
        source = "dry-run fixture (not a live Grok call)"
        model = "fixture"
    else:
        key = _require_api_key()
        payload = request_payload(prompt, args.model)
        try:
            resp = chat_completions(payload, key)
        except RuntimeError as e:
            # if json_schema is rejected, retry once as a plain JSON object
            msg = str(e)
            if "400" in msg or "schema" in msg.lower() or "response_format" in msg.lower():
                payload = request_payload(prompt, args.model)
                payload["response_format"] = {"type": "json_object"}
                resp = chat_completions(payload, key)
            else:
                raise SystemExit(redact(str(e), key)) from None
        # never write the raw HTTP body (could theoretically echo headers in some error wrappers)
        reply_text = parse_api_response(resp)
        source = f"xAI API ({args.model})"
        model = args.model
        usage = resp.get("usage") or {}
        if usage:
            print(f"xAI usage: prompt={usage.get('prompt_tokens')} completion={usage.get('completion_tokens')}")

    info = process_reply(
        reply_text, out_dir, source=source, model=model,
        synthetic=args.synthetic, skip_eval=args.skip_eval,
    )
    print(f"Valid proposals: {info['n_valid']}, rejected: {info['n_rejected']}.")
    print(f"Wrote note.md, proposals.json, results.json under {display_path(out_dir)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
