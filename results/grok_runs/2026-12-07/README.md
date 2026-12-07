# Grok research run — 7 Dec 2026

Source: **grok.com chat (manual)**. The prompt in `prompt.md` was pasted into Grok at grok.com / the X app; the reply was saved as `grok_reply.md`. This run did **not** use the xAI API.

Data: the same local historical 5-minute NQ and GC grid used for the published T1–T3 study. Out-of-sample window: **2018-01-02 to 2026-11-30**. Market data is not in this git repository. These numbers are **not** from the synthetic no-edge sample.

All five proposals validated against the lab parameter schema. None was silently edited. None was already in the published 1,608-variant grid. None was rejected.

Grok's proposals are hypotheses to test, not edges. Research only, not financial advice.

## Out-of-sample results

| ID | Spec | OOS pass % | Zero-edge % | Conservative % | Median sessions | Pass in ≤3 % | OOS expectancy | OOS trades | OOS net |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **G1** | NQ drive (4-bar, 0.22×ADR) | 40.1 | 28.8 | 33.3 | 17 | 0.5 | 0.129R | 825 | $43,822 |
| **G2** | NQ gap fade (0.35×ADR) | 16.7 | 15.7 | 15.0 | 25 | 0.0 | 0.023R | 975 | $3,541 |
| **G3** | NQ London sweep-reclaim | 21.6 | 17.3 | 18.2 | 19 | 0.1 | 0.059R | 701 | $13,046 |
| **G4** | GC opening-range fade | 18.9 | 26.4 | 15.4 | 12 | 0.2 | −0.061R | 971 | −$25,115 |
| **G5** | NQ NFP-only fade | 1.2 | 0.0 | 1.2 | 55 | 0.0 | 0.194R | 83 | $7,048 |

The same format as T1–T3: pass rate under the end-of-day trailing-drawdown rule, the zero-edge version of the same trades, the conservative (intraday high-water-mark) pass rate, median sessions to pass (passing attempts only), and the share of all attempts that passed in three sessions or fewer. Expectancy is average R per trade on 2018–2026 trades, after costs and slippage, before the evaluation path. Net is the sum of daily P&L at the proposed risk sizing, not a live account.

![Pass rates of the five Grok proposals versus the zero-edge benchmark](../../../docs/img/grok_proposals_vs_zero_edge.png)

## Takeaway

Grok-in-the-loop did what it was asked to do: it proposed five nearby, schema-valid tweaks, and the lab ran them on the same out-of-sample window as the published study. The results do not change the original finding. G1, a slower opening drive than T1, posted a 40.1% pass rate — essentially the same as T1's 39.9%, and still only about 11 points above its zero-edge benchmark. G2 and G3 sit close to their zero-edge rates. G4, the gold opening-range fade, **lost** after costs (expectancy −0.061R) and passed *less* often than a zero-edge version of the same trades. G5 has a high average R but only 83 out-of-sample trades, and 85% of evaluation attempts were still open after 60 sessions, so a 1.2% pass rate is mostly “not enough trades to reach the target.” Nothing in this set reliably passes in two or three days. These are historical simulations of hypotheses, not evidence of a tradable edge.

## Files

- `prompt.md` — the exact prompt that was pasted into Grok
- `grok_reply.md` — the saved chat reply
- `note.md` — Grok's research note plus a short backtest recap
- `proposals.json` / `results.json` — validated specs and the evaluation numbers above
