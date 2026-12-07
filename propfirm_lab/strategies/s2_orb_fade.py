"""H2: Failed opening-range breakout (fade) at the 09:30 ET open.
After the first 5-min close beyond the OR, wait for a close back INSIDE the OR (before 12:00) -> enter the
opposite way next bar. Stop = the extreme made since 09:30 (+1 tick). Target = OR midpoint or opposite OR side."""
from ..backtester import *

def orb_fade(day, sym, or_min, tgt):
    s, e = first_idx(day, 570), first_idx(day, 570 + or_min)
    if s is None or e is None or day.t[s] != 570: return []
    hi, lo = day.h[s:e].max(), day.l[s:e].min()
    tick = SPEC[sym]["tick"]; broke = 0
    for i in range(e, len(day.t) - 1):
        if day.t[i] >= hm(12): return []
        if broke == 0:
            if day.c[i] > hi: broke = 1
            elif day.c[i] < lo: broke = -1
        elif (broke == 1 and day.c[i] < hi) or (broke == -1 and day.c[i] > lo):
            side = -broke
            ext = day.h[s:i + 1].max() + tick if side < 0 else day.l[s:i + 1].min() - tick
            target = (hi + lo) / 2 if tgt == "mid" else (lo if side < 0 else hi)
            if (target - day.o[i + 1]) * side <= 0: return []
            return [simulate(day, sym, i + 1, side, ext, target, hm(15, 55), "orb_fade")]
    return []

GRID = [dict(or_min=m, tgt=t) for m in (15, 30) for t in ("mid", "opp")]
if __name__ == "__main__":
    for sym in ("NQ", "GC"):
        days = load_days(sym); report("s2_orb_fade", sym, days, run_grid(sym, days, orb_fade, GRID))
