# propfirm-strategy-lab

A research lab for testing systematic futures strategies against the rules of a **Flex 25k-style prop-firm evaluation** — not against a blank sheet of paper.

It is a Python backtester and evaluation simulator for NQ and GC, plus a search over **3,216 strategy variants**, a zero-edge benchmark, and Pine ports of the leading candidates. Parameters were chosen on data through 2017 only, then frozen and tested on 2018–2026.

**Honest result:** most variants lose after costs. A reported “pass rate” is mostly the evaluation’s structure (a zero-edge version of the same trades still passes about 20–29% of the time). Nothing tested here reliably passes in two or three days. This is not evidence of a tradable edge, and it is not financial advice.

## Why these rules matter

A common way to judge a strategy is average trade, profit factor, or a single equity curve. A Flex 25k-style evaluation is a different test. The defaults modelled here (verify your own firm’s current rules; they change) are:

- profit target **$1,250**
- **$1,000 trailing drawdown** from the highest end-of-day balance, **locked at +$100** once end-of-day profit is at least **+$1,100**
- **40% consistency rule**: the best single day may not exceed 40% of total profit, so **three sessions is the fastest possible pass**
- **maximum 20 micros** (= 2 minis)
- costs and fills: **$1.30** round-trip commission per micro and **$4** per mini in the 3,216-variant search (the smaller stage-1 baseline study uses $1.50 per micro), **1 tick slippage per side**, limit targets only if price trades **1 tick through**, stop first if a bar touches both, signal on bar close and fill at the next open

“Conservative mode” trails the drawdown from the **intraday** high-water mark instead of the end-of-day peak. Some candidates that look acceptable under the end-of-day rule largely fail this stricter test.

If you ignore those constraints, you will pick different strategies than the ones that actually survive an evaluation.

## How it is put together

```mermaid
flowchart TD
  raw[Raw 1-minute OHLCV<br/>fetched by you, not in this repo]
  ev[Event calendars<br/>CPI / NFP / FOMC]
  prep["prep_data.py<br/>5-minute bars, America/New_York"]
  grid["build_grid.py<br/>session grid, NQ roll back-adjust"]
  engine[Numba engines<br/>signals, fills, costs, sizing]
  search["Search: 1,608 variants x 2 symbols<br/>x sizing screens"]
  sel["SAFE / FAST selection<br/>chosen on data through 2017 only"]
  oos["Frozen out-of-sample test, 2018-2026<br/>evaluation simulator + zero-edge benchmark"]
  out[CSV / JSON / charts]
  pine[Pine ports of T1 / T2 / T3<br/>not verified in TradingView]

  raw --> prep --> grid --> engine --> search --> sel --> oos
  ev --> grid
  oos --> out
  oos --> pine
```

Selection rules (both are fit on the in-sample window only, then frozen):

- **SAFE** — maximise the worse of the two pass rates (end-of-day drawdown vs conservative intraday drawdown).
- **FAST** — maximise in-sample pass rate per session, which favours quick attempts.

The evaluation simulator starts an attempt on every rolling session, runs it for at most **60 sessions**, and records pass / fail / still open. The **zero-edge benchmark** is the same trades with P&L shifted to $0 expectancy, so you can see how much of a pass rate is just the rule set. Uncertainty on pass rates is a 90% block-bootstrap interval.

## Honest findings

These figures are from the committed files in `results/` (NQ and GC 5-minute bars, costs and slippage included, parameters frozen on data through 2017). They are a historical simulation, not a live record.

**Edge scan.** 3,008 variants had enough trades to score. **457 (15%)** had positive out-of-sample expectancy. The median was **−0.06R**. In-sample vs out-of-sample expectancy correlated **0.42**. Only **one** variant reached an in-sample t-statistic above 2.

![Out-of-sample expectancy across 3,008 variants](docs/img/edge_scan_oos_expectancy.png)

**Three nominated NQ candidates** (T1–T3), chosen by the in-sample rules above and then frozen:

| Candidate | Idea | Out-of-sample pass % (end-of-day rule) | Same trades, zero-edge | Conservative (intraday) pass % | Median sessions to pass |
|---|---|---:|---:|---:|---:|
| **T1** | Opening-drive trend, hold toward the close, $500 risk | 40% (90% CI 29–45) | 29% | 32% | 21 |
| **T2** | Donchian + VWAP burst, $800 risk, +$450 day cap | 26% | 20% | **3%** | 3 |
| **T3** | CPI / NFP release fade, $650 risk | 31% (wide CI 18–37) | 20% | 26% | 37 |

T3 is thin: about **216** out-of-sample trades, so the error bars are wide and this is not a claim of a proven edge.

![Pass rates vs the zero-edge benchmark](docs/img/pass_rate_by_candidate.png)

The 40% consistency rule is why a reliable 2–3 day pass does not appear. T2 is the fastest when it does pass (median 3 sessions) and also the one that collapses under the conservative drawdown rule.

![Days-to-pass for T1, T2 and T3](docs/img/days_to_pass.png)

T1 is the most conventional of the three, and it is still regime-dependent. By calendar year, out-of-sample pass rates range from about 10% (2023) to about 66% (2018). A closed-trade equity curve at $500 risk per trade is net positive over 2018–2026 (673 trades, 54.4% wins, profit factor 1.15) and then **loses $1,915 from April–November 2026** (profit factor 0.85). Equity here is the sum of daily P&L at fixed risk, not a live account.

![T1 out-of-sample equity](docs/img/t1_oos_equity.png)

Other results in `results/`:

- Of 48 SAFE-rule family picks, **13 beat the zero-edge benchmark** out of sample (`fastpass_leaderboard.csv`).
- Combining families on one account does not fix the picture. The best six-family portfolio in the committed run passed 30% of attempts (27% conservative) with a modest net; several smaller combinations finished net-negative (`fastpass_portfolio.json`).
- The stage-1 baseline (`results/baseline_summary.csv`) is a smaller set of handwritten strategies with the same evaluation idea. Some look fine on profit factor and still fail a large majority of evaluation attempts.

## Quickstart (no market data)

This uses a **synthetic random walk with no edge**. The numbers are meaningless for markets. The point is that the pipeline runs, and that the zero-edge benchmark behaves.

Needs Python 3.10+ (tested on 3.13) and a few hundred MB of RAM.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
bash scripts/quickstart.sh         # about 1–3 minutes, writes git-ignored sample_run/
```

Optional checks:

```bash
pip install -r requirements-dev.txt
python -m pytest -q                # 22 tests, a few seconds
```

Versions that produced the committed results are listed in `requirements-tested.txt`.

## Reproduce the published numbers

Raw market data is **not in this repository**. The sources I used are third-party and, as far as I could check, not licensed for redistribution. See [`data/README.md`](data/README.md) for links, licence notes, caveats (unadjusted NQ rolls, GC gaps, the short Yahoo tail), and a bring-your-own-CSV option.

```bash
# ~600 MB download; you are responsible for each source's terms
bash scripts/fetch_data.sh
# or: python -m propfirm_lab.prep_data --csv NQ=path/to/nq_1min.csv --csv GC=path/to/gc_1min.csv

bash scripts/run_baseline.sh       # stage-1 handwritten strategies, a couple of minutes
bash scripts/run_fastpass.sh       # 3,216-variant search, about 1–2 minutes on 8 cores after Numba warms up
```

Outputs land in `results/` and `docs/img/`. Paths can be redirected with `PFL_DATA_DIR` and `PFL_RESULTS_DIR`. On platforms where the default fork start method is a problem, set `PFL_MP_START=spawn`.

## Pine scripts

Five TradingView Pine v5 files live in [`pine/`](pine/). The three nominated candidates are `nq_fastpass_T1_opening_drive.pine`, `nq_fastpass_T2_donchian_vwap_burst.pine`, and `nq_fastpass_T3_cpi_nfp_fade.pine`.

**They have not been verified in TradingView’s Strategy Tester.** They may need small syntax fixes, and fills will differ from the 5-minute Python simulation. They are research ports, not live strategy recommendations.

## How this was built with Grok

This lab was built with **Grok Bot** as a research partner: designing the tests, writing and running the backtester and the evaluation simulator, searching the variant grid, documenting failures, and packaging this public repository. The repository also includes a **Grok research agent** (`python -m propfirm_lab.grok_agent`) that turns the committed results into a prompt, asks Grok for a research note plus 3–5 new variant specs, validates those specs, and runs them through the same evaluation simulator. Grok does not place trades, and nothing here is a claim that Grok (or I) found a reliable edge.

## Grok research agent

The agent has two equivalent ways to talk to Grok. Both use the same prompt and the same validation / backtest path. **Grok's proposals are hypotheses to test, not edges.**

### 1. Manual mode (no API key)

Writes a self-contained prompt (well under 2,000 words) and stops. Paste that prompt into Grok at [grok.com](https://grok.com) or in the X app, save the full reply, and ingest it:

```bash
python -m propfirm_lab.grok_agent --mode manual
# then, after you save Grok's reply to a file:
python -m propfirm_lab.grok_agent --ingest path/to/reply.md
```

The prompt asks Grok to put the note and the specs in **one fenced JSON block**. The ingest step is tolerant of extra prose around that block. Outputs are marked `source: grok.com chat (manual)` with the date, and land in `results/grok_runs/<YYYY-MM-DD>/`:

- `prompt.md` — the exact prompt that was sent
- `reply.md` — a copy of the saved reply
- `note.md` — Grok's research note, plus a short backtest table
- `proposals.json` — validated (and any rejected) specs
- `results.json` — evaluation of each valid proposal on the out-of-sample split

If no historical 5-minute grid is present (this repository does not ship market data), the agent builds a **synthetic no-edge sample** so the plumbing can be checked. Those numbers are not market results. With a local grid (see `data/README.md`), the same proposals are scored on the real out-of-sample window.

### 2. API mode (optional)

If you have an xAI API key, the same prompt can be sent to the OpenAI-compatible Chat Completions endpoint at `https://api.x.ai/v1`, using **grok-4.7** (the model [docs.x.ai](https://docs.x.ai/docs/models) recommended for this kind of work as of 7 Dec 2026) and structured JSON output when the API accepts it.

```bash
export XAI_API_KEY=...          # environment only; never commit it. .env is git-ignored
python -m propfirm_lab.grok_agent --mode api
```

The key is read from `XAI_API_KEY` only. It is never printed, logged, or written to disk. Without a key, `--mode api` exits with a short message pointing you back to manual mode. `--dry-run` uses a recorded fixture and needs no key (that is how the tests run offline).

`bash scripts/grok_research.sh` is a thin wrapper around the same module.

### First run (7 Dec 2026, grok.com chat)

The prompt was pasted into Grok at grok.com / the X app. This run did **not** use the xAI API. Five proposals were validated with no edits and backtested on the same historical out-of-sample window as T1–T3 (2018-01-02 to 2026-11-30). Full table and takeaway: [`results/grok_runs/2026-12-07/README.md`](results/grok_runs/2026-12-07/README.md).

| ID | Spec | OOS pass % | Zero-edge % | Conservative % | Median sessions | Pass in ≤3 % | OOS expectancy |
|---|---|---:|---:|---:|---:|---:|---:|
| G1 | NQ drive (4-bar) | 40.1 | 28.8 | 33.3 | 17 | 0.5 | 0.129R |
| G2 | NQ gap fade | 16.7 | 15.7 | 15.0 | 25 | 0.0 | 0.023R |
| G3 | NQ London sweep | 21.6 | 17.3 | 18.2 | 19 | 0.1 | 0.059R |
| G4 | GC OR fade | 18.9 | 26.4 | 15.4 | 12 | 0.2 | −0.061R |
| G5 | NQ NFP-only fade | 1.2 | 0.0 | 1.2 | 55 | 0.0 | 0.194R |

> G1 posted a 40.1% pass rate — essentially the same as the published T1 at 39.9%, and still only about 11 points above its zero-edge benchmark. G4, a gold opening-range fade, lost after costs and passed *less* often than a zero-edge version of the same trades. Nothing in this set reliably passes in two or three days. These are hypotheses, not edges.

![Pass rates of the five Grok proposals versus the zero-edge benchmark](docs/img/grok_proposals_vs_zero_edge.png)

## Roadmap

1. **Grok research agent** — done, in this repository (manual chat or xAI API). Next: keep only proposals that actually beat the zero-edge benchmark out of sample, and feed those back into a later search.
2. **Auto-generated Pine** — emit a TradingView script from a frozen candidate spec, then compare it to the Python engine (the current Pine files were ported by hand and are unverified).
3. **Nightly research runs** — refresh data, re-run the search and the Grok agent, and write a short log of what changed. No trade signals, no live orders.

## Caveats

- 5-minute bars hide intrabar order. The engine assumes the adverse extreme comes first.
- NQ is an unadjusted front-month series; the grid builder back-adjusts detected roll jumps. Levels carried across days depend on that fix.
- GC has holes in 2014–2019.
- Evaluation defaults are Flex 25k-style and may differ from any given firm, or from the same firm later. Confirm the rules yourself.
- Expected-value columns in some JSON files use illustrative assumptions of a $100 evaluation fee and a $500 pass value. Treat them as a sensitivity, not a business model.
- This repository contains no account data and no live trading hookups.

## Licence

Written by Edwin Cheung. MIT. See [LICENSE](LICENSE). Market data is not covered by that licence; see [data/README.md](data/README.md).

## Disclaimer

This is research and education only. It is **not financial advice**, not a trading system, and not a recommendation to take a prop-firm evaluation or to trade any of these setups with real money. Futures are risky. Past simulated results are not a guide to future results. See [DISCLAIMER.md](DISCLAIMER.md).
