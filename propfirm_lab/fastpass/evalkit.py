"""Shared helpers: in-sample / out-of-sample windows, metric extraction, running one configuration.

Windows: in-sample (IS) = start days up to 2017, out-of-sample (OOS) = start days from 2018 on. An evaluation attempt
never crosses the end of its window, so nothing selected on IS ever sees an OOS day."""
import numpy as np
from . import engine as E
HORIZON = 60          # sessions an evaluation attempt may run before it is counted as 'open'
FEE = 100.0           # ASSUMPTION: ~$100 per evaluation attempt (illustrative; set your own firm's price)
PASS_VALUE = 500.0    # ASSUMPTION: what one pass is worth to you (illustrative); EV is shown at this value and as a break-even value too

KERN = {n: getattr(E, n) for n in ("k_orb", "k_drive", "k_vwap", "k_level", "k_gap", "k_event", "k_donch")}

class Data:
    def __init__(self, sym):
        self.sym = sym; g = E.load(sym); self.g = g
        self.dates = g["dates"]; self.D = len(self.dates)
        self.yr = np.array([int(x[:4]) for x in self.dates])
        self.tick, self.pv = E.TICK[sym], E.PV[sym]
        first = int(np.argmax(~np.isnan(g["adr"])))
        i18 = int(np.argmax(self.yr >= 2018))
        # in-sample (<=2017) and out-of-sample (2018+) start windows; attempts never cross the window end
        self.win = {"IS": (first, i18 - HORIZON, i18), "OOS": (i18, self.D - HORIZON, self.D)}
    def trades(self, kern, p):
        g = self.g
        return KERN[kern](g["O"], g["H"], g["L"], g["C"], g["V"], g["adr"], g["pdh"], g["pdl"], g["pdc"], g["ev"], self.tick, np.array(p, float))
    def day(self, rec, sz, pcap, lcap=0.0, maxtr=3, demean=0.0):
        return E.aggregate(rec, self.D, self.pv, self.tick, float(sz), float(pcap), float(lcap), int(maxtr), float(demean))

def metrics(arr, win, mode):
    pnl, low, high, dd, ntr = arr
    s_lo, s_hi, e_hi = win
    o, el, act, fin = E.prop_eval(pnl, low, high, dd, ntr, s_lo, s_hi, e_hi, HORIZON, mode)
    n = len(o); p = float((o == 1).mean()); f = float((o == 0).mean()); op = float((o == 2).mean())
    passed = o == 1
    elc = np.minimum(el, HORIZON)
    m = dict(n=int(n), pass_pct=100 * p, fail_pct=100 * f, open_pct=100 * op,
             med_days=float(np.median(el[passed])) if passed.any() else None,
             p25=float(np.percentile(el[passed], 25)) if passed.any() else None,
             p75=float(np.percentile(el[passed], 75)) if passed.any() else None,
             w3=100 * float((passed & (el <= 3)).mean()), w5=100 * float((passed & (el <= 5)).mean()), w10=100 * float((passed & (el <= 10)).mean()),
             w20=100 * float((passed & (el <= 20)).mean()),
             mean_sessions=float(elc.mean()), sess_per_pass=float(elc.mean() / p) if p > 0 else None,
             med_active_days=float(np.median(act[passed])) if passed.any() else None,
             cost_per_pass=FEE / p if p > 0 else None, ev=p * PASS_VALUE - FEE, breakeven_value=FEE / p if p > 0 else None)
    return m

