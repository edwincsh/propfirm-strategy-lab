"""H1: Opening-range breakout at the 09:30 ET RTH open.
OR = first `or_min` minutes. First 5-min CLOSE beyond the OR (before 12:00) -> enter next bar open in that
direction. Stop = opposite side of the OR. Target = `tgt` x initial risk, or None = hold to 15:55 ET."""
from ..backtester import *

def orb(day, sym, or_min, tgt):
    s, e = first_idx(day, 570), first_idx(day, 570 + or_min)
    if s is None or e is None or day.t[s] != 570: return []
    hi, lo = day.h[s:e].max(), day.l[s:e].min()
    side, i = 0, e
    for i in range(e, len(day.t) - 1):
        if day.t[i] >= hm(12): return []
        if day.c[i] > hi: side = 1; break
        if day.c[i] < lo: side = -1; break
    if side == 0: return []
    stop = lo if side > 0 else hi
    est = day.o[i + 1]; risk = abs(est - stop)
    target = None if tgt is None else est + side * tgt * risk
    return [simulate(day, sym, i + 1, side, stop, target, hm(15, 55), "orb")]

GRID = [dict(or_min=m, tgt=t) for m in (15, 30) for t in (1.0, 2.0, None)]
if __name__ == "__main__":
    for sym in ("NQ", "GC"):
        days = load_days(sym); report("s1_orb", sym, days, run_grid(sym, days, orb, GRID))
