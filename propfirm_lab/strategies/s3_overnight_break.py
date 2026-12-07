"""H3: Overnight (Globex 18:00-09:30 ET) range break during the first two RTH hours.
First 5-min close beyond the overnight high/low between 09:30 and 11:30 -> enter next bar in that direction.
Stop = `stop_adr` x 20-day average RTH range. Target = 2R or None (hold to 15:55 ET)."""
from ..backtester import *

def on_break(day, sym, stop_adr, tgt):
    on = (day.t >= -360) & (day.t < 570)
    if on.sum() < 100: return []
    hi, lo = day.h[on].max(), day.l[on].min()
    s = first_idx(day, 570)
    if s is None: return []
    for i in range(s, len(day.t) - 1):
        if day.t[i] >= hm(11, 30): return []
        side = 1 if day.c[i] > hi else (-1 if day.c[i] < lo else 0)
        if side:
            est = day.o[i + 1]; risk = stop_adr * day.adr
            target = None if tgt is None else est + side * tgt * risk
            return [simulate(day, sym, i + 1, side, est - side * risk, target, hm(15, 55), "on_break")]
    return []

GRID = [dict(stop_adr=a, tgt=t) for a in (0.15, 0.25) for t in (2.0, None)]
if __name__ == "__main__":
    for sym in ("NQ", "GC"):
        days = load_days(sym); report("s3_on_break", sym, days, run_grid(sym, days, on_break, GRID))
