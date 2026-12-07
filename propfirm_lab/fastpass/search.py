"""Stage 1: screen every candidate variant on both instruments with a small sizing grid.

Every (variant x sizing screen) is scored on the in-sample (<=2017) AND the out-of-sample (2018+) start windows, under
two drawdown rules (mode 0 = end-of-day trailing, mode 1 = conservative intraday high-water mark).
Selection happens later (stage3) on in-sample numbers only; this table is the raw material and the 'how many things did I try' log.

    python -m propfirm_lab.fastpass.search [--symbols NQ GC] [--stride N] [--workers W]
"""
import argparse, json, time
import numpy as np, pandas as pd
from ..paths import WORK_DIR, ensure, make_pool
from . import evalkit as K
from .variants import gen

# (risk $ per trade, daily profit cap, daily loss cap)
SIZ = [(sz, pc, lc) for sz in (300, 500, 800, 1200) for pc in (0, 450) for lc in (0, 500)]
V = gen()
DATA = {}
SYMBOLS = ("NQ", "GC")

def init(symbols=SYMBOLS):
    for s in symbols:
        DATA[s] = K.Data(s)

def work(args):
    sym, vi = args
    D = DATA[sym]; v = V[vi]
    rec = D.trades(v["kern"], v["p"])
    yr = D.yr[rec[:, 0].astype(int)] if len(rec) else np.array([])
    nis, noos = int((yr < 2018).sum()), int((yr >= 2018).sum())
    rows = []
    if nis < 60 or noos < 60:
        return [dict(sym=sym, vi=vi, fam=v["fam"], nis=nis, noos=noos, skipped=True)]
    pts = rec[:, 7]
    base = dict(sym=sym, vi=vi, fam=v["fam"], kern=v["kern"], p=v["p"], nis=nis, noos=noos,
                win_is=float((pts[yr < 2018] > 0).mean() * 100), win_oos=float((pts[yr >= 2018] > 0).mean() * 100),
                avgpts_is=float(pts[yr < 2018].mean()), avgpts_oos=float(pts[yr >= 2018].mean()))
    for sz, pc, lc in SIZ:
        arr = D.day(rec, sz, pc, lc)
        r = dict(base, sz=sz, pcap=pc, lcap=lc, skipped=False)
        for w in ("IS", "OOS"):
            for mode in (0, 1):
                m = K.metrics(arr, D.win[w], mode)
                for k, x in m.items(): r[f"{w}{mode}_{k}"] = x
        rows.append(r)
    return rows

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--symbols", nargs="+", default=list(SYMBOLS))
    ap.add_argument("--stride", type=int, default=1, help="only run every Nth variant (quick smoke runs)")
    ap.add_argument("--workers", type=int, default=None)
    a = ap.parse_args()
    t0 = time.time()
    jobs = [(s, i) for s in a.symbols for i in range(0, len(V), a.stride)]
    with make_pool(a.workers, init, (tuple(a.symbols),)) as pool:
        res = pool.map(work, jobs, chunksize=8)
    rows = [r for rr in res for r in rr]
    df = pd.DataFrame(rows)
    df["p"] = df["p"].apply(lambda x: json.dumps(x) if isinstance(x, list) else x)
    ensure(WORK_DIR)
    df.to_pickle(WORK_DIR / "results_stage1.pkl")
    ok = df[~df.skipped]
    print(f"variants x symbols: {len(jobs)} | with >=60 trades in-sample and out-of-sample: {ok.groupby(['sym', 'vi']).ngroups}"
          f" | (variant, sizing) configurations scored: {len(ok)} | {time.time() - t0:.0f}s")

if __name__ == "__main__":
    main()
