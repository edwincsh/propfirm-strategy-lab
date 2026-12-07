"""Build dense [day x 276 five-minute slots] arrays (18:00 prev evening .. 17:00 ET) from the cleaned 5-min bars,
plus per-day features. Output: data/clean/{SYM}_grid.npz"""
import argparse, re
import numpy as np, pandas as pd
from ..backtester import load_days
from ..paths import CLEAN_DIR, EVENTS_DIR
from .fomc import FOMC
NB = 276                      # slots: t = -360 + 5*k  (k=0 -> 18:00 prev evening, k=72 -> 00:00, k=114 -> 09:30, k=191 -> 15:55)
def slot(t): return (t + 360) // 5

def read_dates(path):
    out = []
    for ln in open(path):
        m = re.match(r'(20\d\d-\d\d-\d\d)\s*$', ln.strip())
        if m: out.append(m.group(1))
    return set(out)

def back_adjust_rolls(O, H, L, C, dates, th=0.0007):
    """The vendor's NQ series is an unadjusted front-month that switches contract in the evening (19:00/20:00 ET) in
    roll weeks (Mar/Jun/Sep/Dec, 8th-21st). Detect the biggest overnight bar-to-bar jump on those days and back-adjust
    (ratio-free, additive) so levels carried across days (prior-day high/low, overnight range) are continuous."""
    D = len(dates); J = np.zeros(D); K = np.zeros(D, int); n = 0
    for i in range(D):
        m, dd = int(dates[i][5:7]), int(dates[i][8:10])
        if m not in (3, 6, 9, 12) or not (8 <= dd <= 21): continue
        idx = np.where(~np.isnan(O[i, :60]))[0]
        if len(idx) < 3: continue
        j = O[i, idx[1:]] - C[i, idx[:-1]]
        k = int(np.argmax(np.abs(j)))
        if abs(j[k]) / np.nanmean(C[i]) > th:
            J[i] = j[k]; K[i] = idx[k + 1]; n += 1
    after = np.cumsum(J[::-1])[::-1] - J      # sum of jumps on strictly later days
    for i in range(D):
        for a in (O, H, L, C):
            a[i] += after[i]
            if J[i] != 0: a[i, :K[i]] += J[i]
    return n

def build(sym):
    days = load_days(sym)
    D = len(days)
    O = np.full((D, NB), np.nan); H = O.copy(); L = O.copy(); C = O.copy(); V = np.zeros((D, NB))
    for i, d in enumerate(days):
        k = (d.t + 360) // 5
        ok = (k >= 0) & (k < NB)
        O[i, k[ok]] = d.o[ok]; H[i, k[ok]] = d.h[ok]; L[i, k[ok]] = d.l[ok]; C[i, k[ok]] = d.c[ok]; V[i, k[ok]] = d.v[ok]
    dates = np.array([str(d.date.date()) for d in days])
    nroll = back_adjust_rolls(O, H, L, C, dates)
    adr = np.array([d.adr for d in days])
    rs, re_ = slot(570), slot(960)            # RTH 09:30-16:00
    with np.errstate(all="ignore"):
        rth_h = np.nanmax(H[:, rs:re_], axis=1); rth_l = np.nanmin(L[:, rs:re_], axis=1)
    # last RTH close = close of last valid bar before 16:00
    rth_c = np.array([C[i, rs:re_][~np.isnan(C[i, rs:re_])][-1] if (~np.isnan(C[i, rs:re_])).any() else np.nan for i in range(D)])
    # ---- the 'session date' of a grid day is the trade date (the Globex session that ends on that date)
    prev = lambda a: np.concatenate([[np.nan], a[:-1]])
    pdh, pdl, pdc = prev(rth_h), prev(rth_l), prev(rth_c)
    cpi = read_dates(EVENTS_DIR / "cpi_alfred.txt")
    nfp = read_dates(EVENTS_DIR / "nfp_alfred.txt")
    fomc = set(FOMC)
    ev = np.array([(1 if x in cpi else 0) | (2 if x in fomc else 0) | (4 if x in nfp else 0) for x in dates])
    np.savez_compressed(CLEAN_DIR / f"{sym}_grid.npz", O=O, H=H, L=L, C=C, V=V, dates=dates, adr=adr,
                        pdh=pdh, pdl=pdl, pdc=pdc, ev=ev)
    # sanity: FOMC 14:00 bar range vs normal day
    s14 = slot(840)
    rng = H[:, s14] - L[:, s14]
    print(sym, "roll jumps adjusted:", nroll)
    print(sym, D, dates[0], dates[-1], "| CPI days", (ev & 1 > 0).sum(), "FOMC", (ev & 2 > 0).sum(), "NFP", (ev & 4 > 0).sum(),
          "| 14:00 5m range ratio FOMC/normal = %.2f" % (np.nanmean(rng[(ev & 2) > 0]) / np.nanmean(rng[ev == 0])),
          "| 08:30 ratio CPI/normal = %.2f" % (np.nanmean((H - L)[(ev & 1) > 0, slot(510)]) / np.nanmean((H - L)[ev == 0, slot(510)])),
          "NFP %.2f" % (np.nanmean((H - L)[(ev & 4) > 0, slot(510)]) / np.nanmean((H - L)[ev == 0, slot(510)])))

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--symbols", nargs="+", default=["NQ", "GC"])
    for sym in ap.parse_args().symbols:
        build(sym)

if __name__ == "__main__":
    main()
