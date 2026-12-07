You are helping with research on systematic NQ and GC futures strategies, tested against a Flex 25k-style prop-firm evaluation. This is research only: do not give trade advice, do not claim a tradable edge, and do not invent numbers I did not supply.

## What I already ran
I backtested 1,608 variants on each of NQ and GC (3,216 total) with commissions and 1 tick of slippage. Parameters were chosen on data through 2017 only, then frozen and tested on 2018–2026. The evaluation modelled here: $1,250 profit target; $1,000 trailing drawdown from the highest end-of-day balance, locked at +$100 once end-of-day profit is at least +$1,100; a 40% consistency rule (so three sessions is the fastest possible pass); a 20-micro contract cap; a 60-session attempt horizon. "Conservative" mode trails the drawdown from the intraday high-water mark. A zero-edge benchmark is the same trades with P&L shifted to $0 expectancy — a pass rate near that benchmark is mostly the rule structure, not skill.

### Edge scan
3008 variants had enough trades to score. 457 (15.2%) had positive out-of-sample expectancy. Median OOS expectancy was -0.06R. In-sample vs out-of-sample expectancy correlation was 0.42. 1 variant(s) had in-sample t-stat > 2; 56 had out-of-sample t-stat > 2 (those were on NQ).

### Nominated candidates (out-of-sample 2018–2026)
- T1 NQ opening-drive trend (hold to the close) [drive, SAFE], cfg {'risk_usd': 500, 'daily_profit_cap': 0, 'daily_loss_cap': 0, 'max_trades_day': 1}: OOS pass 39.9% (90% CI 29–45), zero-edge 28.9%, conservative 31.9%, median 21.0 sessions, pass-in-≤3-sessions 0.1%. Recent 2026-04-01 to 2026-11-30: net $-1,915, PF 0.85, 66 trades.
- T2 NQ Donchian + VWAP burst (fast lottery) [donch, FAST], cfg {'risk_usd': 800, 'daily_profit_cap': 450, 'daily_loss_cap': 0, 'max_trades_day': 3}: OOS pass 25.6% (90% CI 23–28), zero-edge 19.5%, conservative 2.6%, median 3.0 sessions, pass-in-≤3-sessions 18.2%. Recent 2026-04-01 to 2026-11-30: net $4,420, PF 1.08, 217 trades.
- T3 NQ CPI/NFP release fade [evt_cpi_nfp_fade, SAFE], cfg {'risk_usd': 650, 'daily_profit_cap': 0, 'daily_loss_cap': 0, 'max_trades_day': 1}: OOS pass 31.1% (90% CI 18–37), zero-edge 19.7%, conservative 25.9%, median 37.0 sessions, pass-in-≤3-sessions 0.0%. Recent 2026-04-01 to 2026-11-30: net $55, PF 1.02, 15 trades.

Of 48 SAFE-rule family picks, 13 beat the zero-edge benchmark. Largest OOS-minus-zero gaps: NQ evt_cpi_nfp_fade OOS 31.1% vs zero 19.7%; NQ drive OOS 39.9% vs zero 28.9%; NQ evt_nfp_fade OOS 25.9% vs zero 18.2%; NQ london_sweep OOS 33.0% vs zero 26.2%; NQ gap_fade OOS 30.1% vs zero 25.4%. Best portfolio in the committed run (orb_fade, pdhl_sweep, drive, drive_fade, evt_cpi_nfp_fade, london_sweep): OOS pass 30.2% (conservative 27.2%), net $9,656. Combining families did not change the picture much.

## What I need
(a) A plain-English research note on what these results actually show, including the negative findings (most variants lose after costs; a pass rate is mostly structure; nothing reliably passes in 2–3 days; T2 collapses under the conservative rule; T1 is regime-dependent).
(b) 3–5 concrete next strategy variants as JSON parameter specs this lab can run. Use the schema below. Prefer modest, testable tweaks or nearby hypotheses — not a new engine, and not an identical copy of T1/T2/T3. Each rationale should say why the tweak is worth a test. Treat them as hypotheses, not edges.

## Parameter schema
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


## Reply format
Put your entire answer in **one** markdown fenced JSON block (```json ... ```) and do not include any other JSON. The object must be:

{
  "note": "<markdown research note, 200-400 words>",
  "proposals": [
    {
      "id": "G1",
      "rationale": "<one or two sentences>",
      "symbol": "NQ",
      "family": "drive",
      "kern": "k_drive",
      "params": [186, 3, 0.2, 0, 0.25, 0, 1.5, 263, 0],
      "cfg": {"risk_usd": 500, "daily_profit_cap": 0, "daily_loss_cap": 0, "max_trades_day": 1}
    }
  ]
}

The example params above are illustrative only — invent your own valid specs. Use 3 to 5 proposals. Keep every params vector the exact length for its kern.
