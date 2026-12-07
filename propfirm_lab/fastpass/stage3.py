"""Stage 3: family leaderboard.  For every (instrument, family) the variant AND its sizing/cap settings are chosen on 2010/13-2017 ONLY,
then frozen and evaluated on 2018-2026.  Two selection rules per family:
  SAFE: maximise min(IS pass% under the EOD rule, IS pass% under the intraday-high-water-mark rule)   -> robust sizing
  FAST: maximise IS pass% / mean sessions per attempt under the EOD rule                              -> fastest-pass sizing"""
import argparse, itertools, pickle, time, numpy as np
from ..paths import WORK_DIR, ensure, make_pool
from . import engine as E, evalkit as K
from .variants import gen
V = gen(); DATA = {}
SYMBOLS = ("NQ", "GC")
GRID = list(itertools.product((200, 300, 400, 500, 650, 800, 1000), (0, 450), (0, 500), (1, 3)))
def init(symbols=SYMBOLS):
    for s in symbols: DATA[s] = K.Data(s)

def group(args):
    sym, fam = args
    D = DATA[sym]
    cand = []
    for vi, v in enumerate(V):
        if v["fam"] != fam: continue
        rec = D.trades(v["kern"], v["p"])
        if len(rec) == 0: continue
        yr = D.yr[rec[:, 0].astype(int)]
        minn = 40 if fam.startswith("evt_") else 120
        if (yr < 2018).sum() < minn or (yr >= 2018).sum() < minn: continue
        cand.append((vi, rec))
    if not cand: return None
    best = {"SAFE": (-1, None), "FAST": (-1, None)}
    table = []
    for vi, rec in cand:
        for cfg in GRID:
            arr = D.day(rec, cfg[0], cfg[1], cfg[2], cfg[3])
            m0 = K.metrics(arr, D.win["IS"], 0); m1 = K.metrics(arr, D.win["IS"], 1)
            safe = min(m0["pass_pct"], m1["pass_pct"]) - 0.01 * m0["mean_sessions"]
            fast = m0["pass_pct"] / m0["mean_sessions"]
            if safe > best["SAFE"][0]: best["SAFE"] = (safe, (vi, cfg))
            if fast > best["FAST"][0]: best["FAST"] = (fast, (vi, cfg))
    out = dict(sym=sym, fam=fam, n_variants=len(cand), n_cfg=len(cand) * len(GRID), sel={})
    for rule, (sc, (vi, cfg)) in best.items():
        rec = dict(cand)[vi]; v = V[vi]
        arr = D.day(rec, *cfg)
        r = {}
        for w in ("IS", "OOS"):
            for mode in (0, 1): r[(w, mode)] = K.metrics(arr, D.win[w], mode)
            s_lo, s_hi, e_hi = D.win[w]
            a0 = D.day(rec, cfg[0], 0, 0, cfg[3]); mu = a0[0][s_lo:e_hi].sum() / max(a0[4][s_lo:e_hi].sum(), 1)
            r[(w, "zero")] = K.metrics(D.day(rec, cfg[0], cfg[1], cfg[2], cfg[3], demean=mu), D.win[w], 0)
        mask = D.yr >= 2018; pnl = arr[0][mask]; ntr = arr[4][mask]
        r["oos_net"] = float(pnl.sum()); r["oos_trades"] = int(ntr.sum()); r["oos_trade_days"] = int((ntr > 0).sum())
        r["oos_maxdd"] = float((np.maximum.accumulate(np.cumsum(pnl)) - np.cumsum(pnl)).max())
        s_lo, s_hi, e_hi = D.win["OOS"]
        o, el, act, fin = E.prop_eval(*arr, s_lo, s_hi, e_hi, K.HORIZON, 0)
        ys = D.yr[s_lo:s_hi]; r["by_year"] = {int(y): round(float((o[ys == y] == 1).mean() * 100), 1) for y in sorted(set(ys))}
        # robustness: OOS pass% across ALL variants of the family at the same sizing
        rob = []
        for vj, rc in cand:
            rob.append(K.metrics(D.day(rc, *cfg), D.win["OOS"], 0)["pass_pct"])
        r["family_oos_pass_median"] = float(np.median(rob)); r["family_oos_pass_p10"] = float(np.percentile(rob, 10)); r["family_oos_pass_p90"] = float(np.percentile(rob, 90))
        out["sel"][rule] = dict(vi=vi, p=v["p"], kern=v["kern"], cfg=cfg, r=r)
    return out

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--symbols", nargs="+", default=list(SYMBOLS))
    ap.add_argument("--families", nargs="*", default=None, help="restrict to these families (quick runs)")
    ap.add_argument("--workers", type=int, default=None)
    a = ap.parse_args()
    t0 = time.time()
    fams = sorted(set(v["fam"] for v in V))
    if a.families: fams = [f for f in fams if f in a.families]
    jobs = [(s, f) for s in a.symbols for f in fams]
    with make_pool(a.workers, init, (tuple(a.symbols),)) as pool:
        res = [r for r in pool.map(group, jobs, chunksize=1) if r]
    ensure(WORK_DIR)
    with open(WORK_DIR / "results_stage3.pkl", "wb") as f:
        pickle.dump(res, f)
    print(len(res), "groups |", sum(g["n_cfg"] for g in res), "sizing configurations evaluated for selection | %.0fs" % (time.time() - t0))

if __name__ == "__main__":
    main()
