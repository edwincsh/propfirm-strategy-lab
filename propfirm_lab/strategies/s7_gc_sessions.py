"""H7: Gold session opening-range breakouts.
 - NY: COMEX open 08:20 ET, OR of `or_min` minutes, entries until 10:30, exit 11:30 ET.
 - London: 03:00 ET, OR of `or_min` minutes, entries until 06:00, exit 08:15 ET.
First 5-min close beyond the OR -> enter next bar; stop = opposite OR side; target 2R or time exit."""
from ..backtester import *

SESS = {"ny": (hm(8, 20), hm(10, 30), hm(11, 30)), "london": (hm(3), hm(6), hm(8, 15))}

def sess_orb(day, sym, sess, or_min, tgt):
    t0, last_entry, t_exit = SESS[sess]
    s, e = first_idx(day, t0), first_idx(day, t0 + or_min)
    if s is None or e is None or day.t[s] != t0: return []
    hi, lo = day.h[s:e].max(), day.l[s:e].min()
    for i in range(e, len(day.t) - 1):
        if day.t[i] >= last_entry: return []
        side = 1 if day.c[i] > hi else (-1 if day.c[i] < lo else 0)
        if side:
            stop = lo if side > 0 else hi; est = day.o[i + 1]
            target = None if tgt is None else est + side * tgt * abs(est - stop)
            return [simulate(day, sym, i + 1, side, stop, target, t_exit, f"gc_{sess}")]
    return []

if __name__ == "__main__":
    days = load_days("GC")
    for sess in ("ny", "london"):
        grid = [dict(sess=sess, or_min=m, tgt=t) for m in (15, 30) for t in (2.0, None)]
        report(f"s7_gc_{sess}_orb", "GC", days, run_grid("GC", days, sess_orb, grid))
