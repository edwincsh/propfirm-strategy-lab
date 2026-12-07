# Grok research note

_Source: grok.com chat (manual). Date: 2026-12-07. These proposals are hypotheses, not edges. Research only, not financial advice._

The 3,216-variant scan (1,608 each on NQ and GC) shows that most systematic rules lose money after commissions and slippage. Of 3,008 scorable variants, only 15.2% posted positive out-of-sample expectancy; the median was -0.06R. In-sample versus out-of-sample expectancy correlation was a modest 0.42, and strong statistical significance was rare (one in-sample t-stat > 2; 56 out-of-sample, all on NQ).

Pass rates are largely a property of the evaluation rules rather than skill. The zero-edge benchmark (identical trades shifted to zero expectancy) already produces substantial pass probabilities under the $1,250 target, $1,000 trailing drawdown (locked after +$1,100), 40% consistency rule, and 60-session horizon. T1’s 39.9% OOS pass sits only ~11 points above its 28.9% zero-edge rate; T3’s 31.1% sits ~11 points above 19.7%. Of 48 SAFE-family selections, only 13 beat their zero-edge benchmarks. The best committed portfolio reached 30.2% (27.2% conservative)—little improvement over the stronger singles.

Nothing reliably clears the evaluation in two or three sessions. The 40% consistency rule makes three sessions the theoretical minimum; observed “pass-in-≤3” rates were near zero for the SAFE candidates and only 18% even for the high-frequency T2. T2’s 25.6% nominal pass collapses to 2.6% once the drawdown is trailed from the intraday high-water mark, showing extreme path dependence. T1’s recent window (2026-04-01 to 2026-11-30) turned net negative, indicating regime sensitivity. In short, the structure itself creates a non-trivial lottery probability; observed passes therefore overstate any edge that may exist, and most parameter combinations simply lose after costs.

## Backtest of the proposed variants

Data: historical 5-minute grid (local; market data is not in the git repository).

- **G1** NQ drive: OOS pass 40.1% vs zero-edge 28.8%, conservative 33.3%, median sessions 17.0, pass-in-≤3 0.5%, expectancy 0.129R, 825 OOS trades, net $43,822.33.
- **G2** NQ gap_fade: OOS pass 16.7% vs zero-edge 15.7%, conservative 15.0%, median sessions 25.0, pass-in-≤3 0.0%, expectancy 0.023R, 975 OOS trades, net $3,540.7.
- **G3** NQ london_sweep: OOS pass 21.6% vs zero-edge 17.3%, conservative 18.2%, median sessions 19.0, pass-in-≤3 0.1%, expectancy 0.059R, 701 OOS trades, net $13,046.36.
- **G4** GC orb_fade: OOS pass 18.9% vs zero-edge 26.4%, conservative 15.4%, median sessions 12.0, pass-in-≤3 0.2%, expectancy -0.061R, 971 OOS trades, net $-25,115.12.
- **G5** NQ evt_nfp_fade: OOS pass 1.2% vs zero-edge 0.0%, conservative 1.2%, median sessions 55.0, pass-in-≤3 0.0%, expectancy 0.194R, 83 OOS trades, net $7,047.87.
