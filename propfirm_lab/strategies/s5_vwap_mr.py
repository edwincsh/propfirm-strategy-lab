"""H5: RTH VWAP mean reversion. Between 10:00 and 15:00 ET, a 5-min close more than `k` volume-weighted
standard deviations from session VWAP -> fade it next bar. Target = VWAP at signal time. Stop = signal close
+/- 1 sd. Exit by 15:55 ET. Max one trade at a time, at most 3 per day."""
from ..backtester import *

def vwap_mr(day, sym, k):
    vw, sd = vwap_bands(day)
    s = first_idx(day, 600)
    if s is None: return []
    out, i = [], s
    while i < len(day.t) - 1 and len(out) < 3:
        if day.t[i] >= hm(15): break
        if sd[i] > 0:
            z = (day.c[i] - vw[i]) / sd[i]
            if abs(z) > k:
                side = -1 if z > 0 else 1
                tr = simulate(day, sym, i + 1, side, day.c[i] - side * sd[i], vw[i], hm(15, 55), "vwap_mr")
                if tr:
                    out.append(tr); i = int(np.searchsorted(day.t, tr["t_out"])) + 1; continue
        i += 1
    return out

GRID = [dict(k=k) for k in (2.0, 2.5, 3.0)]
if __name__ == "__main__":
    for sym in ("NQ", "GC"):
        days = load_days(sym); report("s5_vwap_mr", sym, days, run_grid(sym, days, vwap_mr, GRID))
