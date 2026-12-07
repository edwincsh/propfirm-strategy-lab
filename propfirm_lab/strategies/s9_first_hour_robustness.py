"""Robustness checks for the best candidate (H6 NQ first-hour trend, th=0.2):
slippage 2 ticks/side, later entry (10:35), wider stop (first-hour extreme), earlier exit (15:00),
and results per sub-period (2010-2017 in-sample vs 2018+ out-of-sample)."""
from .. import backtester as bt
from ..backtester import *

def fh(day, sym, th=0.2, entry_t=630, stop_mode="mid", exit_t=hm(15, 55)):
    s, e = first_idx(day, 570), first_idx(day, 630)
    if s is None or e is None or day.t[s] != 570 or day.t[e] != 630: return []
    hi, lo, op, cl = day.h[s:e].max(), day.l[s:e].min(), day.o[s], day.c[e - 1]
    rng = hi - lo
    if rng <= 0: return []
    pos = (cl - lo) / rng; move = cl - op
    if move > th * day.adr and pos >= 0.75: side = 1
    elif move < -th * day.adr and pos <= 0.25: side = -1
    else: return []
    stop = (hi + lo) / 2 if stop_mode == "mid" else (lo if side > 0 else hi)
    return [simulate(day, sym, first_idx(day, entry_t), side, stop, None, exit_t, "fh")]

if __name__ == "__main__":
    sym = "NQ"; days = load_days(sym); rows = {}
    variants = {"base": {}, "entry 10:35": dict(entry_t=635), "stop at 1st-hour extreme": dict(stop_mode="ext"),
                "exit 15:00": dict(exit_t=hm(15)), "th 0.3": dict(th=0.3)}
    for name, kw in variants.items():
        df = run_grid(sym, days, fh, [kw])[json.dumps(kw, sort_keys=True)]
        for per, m in (("2010-2017", df.date < "2018"), ("2018-2026", df.date >= "2018")):
            rows[f"{name} | {per}"] = stats(size_trades(df[m], sym, 200.0))
    bt.SLIP_TICKS = 2
    df = run_grid(sym, days, fh, [{}])["{}"]
    for per, m in (("2010-2017", df.date < "2018"), ("2018-2026", df.date >= "2018")):
        rows[f"slippage 2 ticks/side | {per}"] = stats(size_trades(df[m], sym, 200.0))
    for k, v in rows.items(): print(f"{k:42s}", {x: v.get(x) for x in ("n", "win", "avgR", "pf", "maxdd_1micro", "total_1micro")})
    ensure(RESULTS_DIR / "baseline")
    json.dump(rows, open(RESULTS_DIR / "baseline" / "s9_robustness_NQ.json", "w"), indent=1)
