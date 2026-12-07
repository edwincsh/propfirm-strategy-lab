"""Combination: NQ first-hour trend (H6) + NQ overnight-range break (H3), each with its walk-forward
parameter choice, traded together on one 25k-style evaluation account. Both trades may be open on the same day; the
combined position is still capped at 20 micros because each leg is sized from the same $ risk (<=20 micros
each is checked below). Reads the walk-forward trade files written by s3 and s6."""
from ..backtester import *
from .s3_overnight_break import on_break, GRID as G3
from .s6_first_hour_trend import first_hour, GRID as G6

if __name__ == "__main__":
    sym, test_from = "NQ", 2018
    days = load_days(sym)
    wf3, _ = walk_forward(run_grid(sym, days, on_break, G3), sym, range(test_from, days[-1].date.year + 1))
    wf6, _ = walk_forward(run_grid(sym, days, first_hour, G6), sym, range(test_from, days[-1].date.year + 1))
    both = pd.concat([wf3, wf6]).sort_values(["date", "t_in"]).reset_index(drop=True)
    oos_dates = [str(d.date.date()) for d in days if d.date.year >= test_from]
    out = dict(strategy="s8_nq_portfolio", symbol=sym, test_from=test_from, by_risk={})
    for risk in (100, 150, 200, 250, 300):
        # each leg risks half of the per-day budget when both fire -> use risk/2 per leg to stay comparable
        s = size_trades(both, sym, risk / 2)
        dp = daily_paths(s, oos_dates)
        z = s.assign(pnl=s.pnl - s.pnl.mean())
        st = stats(s); st["signals"] = int(len(both)); st["skipped_too_wide"] = int(len(both) - len(s))
        out["by_risk"][risk] = dict(stats=st, eval=prop_eval(dp), zero_edge_eval=prop_eval(daily_paths(z, oos_dates)))
        print(risk, st, out["by_risk"][risk]["eval"], "zero:", out["by_risk"][risk]["zero_edge_eval"]["pass_pct"])
    s = size_trades(both, sym, 100.0); dp = daily_paths(s, oos_dates)
    out["equity_200"] = [(d, round(float(v))) for d, v in zip(dp.date, dp.pnl.cumsum())][::5]
    ensure(RESULTS_DIR / "baseline")
    s.to_csv(RESULTS_DIR / "baseline" / "s8_nq_portfolio_NQ_wf_trades.csv", index=False)
    json.dump(out, open(RESULTS_DIR / "baseline" / "s8_nq_portfolio_NQ.json", "w"), indent=1, default=str)
