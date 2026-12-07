"""H6: First-hour trend day. At 10:30 ET, if the move from the 09:30 open exceeds `th` x 20-day average RTH
range AND price closed in the outer 25% of the first-hour range -> join the move at 10:30. Stop = first-hour
midpoint. Exit 15:55 ET (no target)."""
from ..backtester import *

def first_hour(day, sym, th):
    s, e = first_idx(day, 570), first_idx(day, 630)
    if s is None or e is None or day.t[s] != 570 or day.t[e] != 630: return []
    hi, lo, op, cl = day.h[s:e].max(), day.l[s:e].min(), day.o[s], day.c[e - 1]
    rng = hi - lo
    if rng <= 0: return []
    pos = (cl - lo) / rng; move = cl - op
    if move > th * day.adr and pos >= 0.75: side = 1
    elif move < -th * day.adr and pos <= 0.25: side = -1
    else: return []
    return [simulate(day, sym, e, side, (hi + lo) / 2, None, hm(15, 55), "first_hour")]

GRID = [dict(th=t) for t in (0.2, 0.3, 0.4)]
if __name__ == "__main__":
    for sym in ("NQ", "GC"):
        days = load_days(sym); report("s6_first_hour", sym, days, run_grid(sym, days, first_hour, GRID))
