"""H4: Asia range (18:00-02:00 ET) break during the London session (02:00-07:00 ET), exit by 11:00 ET.
Stop = `stop_adr` x 20-day average RTH range. Target = 2R or None (time exit 11:00 ET)."""
from ..backtester import *

def asia_london(day, sym, stop_adr, tgt):
    asia = (day.t >= -360) & (day.t < 120)
    if asia.sum() < 60: return []
    hi, lo = day.h[asia].max(), day.l[asia].min()
    s = first_idx(day, 120)
    if s is None: return []
    for i in range(s, len(day.t) - 1):
        if day.t[i] >= hm(7): return []
        side = 1 if day.c[i] > hi else (-1 if day.c[i] < lo else 0)
        if side:
            est = day.o[i + 1]; risk = stop_adr * day.adr
            target = None if tgt is None else est + side * tgt * risk
            return [simulate(day, sym, i + 1, side, est - side * risk, target, hm(11), "asia_london")]
    return []

GRID = [dict(stop_adr=a, tgt=t) for a in (0.15, 0.25) for t in (2.0, None)]
if __name__ == "__main__":
    for sym in ("NQ", "GC"):
        days = load_days(sym); report("s4_asia_london", sym, days, run_grid(sym, days, asia_london, GRID))
