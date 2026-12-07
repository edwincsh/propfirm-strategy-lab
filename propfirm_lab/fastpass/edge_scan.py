"""Is there any edge at all?  Trade-level expectancy (after costs) of every variant, in-sample vs out-of-sample.

Independent of the evaluation simulator: each trade is taken with 1 micro, net of $1.30 commission (slippage is already in
the fill model), and expressed in R = net $ / risked $ (stop distance + one tick + commission).

    python -m propfirm_lab.fastpass.edge_scan [--symbols NQ GC]
Writes  <results>/edge_scan_summary.csv  (one row per variant that has >=120 trades)  and prints a summary.
"""
import argparse, json
import numpy as np, pandas as pd
from ..paths import RESULTS_DIR, WORK_DIR, ensure
from . import evalkit as K
from .variants import gen

def scan(symbols=("NQ", "GC")):
    V = gen(); rows = []
    for sym in symbols:
        D = K.Data(sym)
        for vi, v in enumerate(V):
            rec = D.trades(v["kern"], v["p"])
            if len(rec) < 120: continue
            yr = D.yr[rec[:, 0].astype(int)]
            net = rec[:, 7] * D.pv - 1.3          # $ per micro, after commission (slippage already inside pts)
            risk = rec[:, 6] * D.pv + D.tick * D.pv + 1.3
            R = net / risk
            r = dict(sym=sym, vi=vi, fam=v["fam"], kern=v["kern"], p=json.dumps(v["p"]))
            for nm, m in (("IS", yr < 2018), ("OOS", yr >= 2018)):
                x = R[m]; y = net[m]
                r[f"n_{nm}"] = int(m.sum()); r[f"avgR_{nm}"] = x.mean() if len(x) else np.nan
                r[f"t_{nm}"] = x.mean() / (x.std() + 1e-9) * np.sqrt(len(x)) if len(x) else np.nan
                r[f"win_{nm}"] = (net[m] > 0).mean() * 100 if len(x) else np.nan
                r[f"usd_{nm}"] = y.mean() if len(y) else np.nan
                gp = y[y > 0].sum(); gl = -y[y < 0].sum(); r[f"pf_{nm}"] = gp / gl if gl > 0 else np.nan
            rows.append(r)
    return pd.DataFrame(rows)

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--symbols", nargs="+", default=["NQ", "GC"])
    df = scan(ap.parse_args().symbols)
    ensure(RESULTS_DIR, WORK_DIR)
    df.to_pickle(WORK_DIR / "edge_scan.pkl")
    df.drop(columns=["kern"]).round(4).to_csv(RESULTS_DIR / "edge_scan_summary.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print(len(df), "variants with >=120 trades")
    print("IS t-stat quantiles (50/90/99%)", df.t_IS.quantile([.5, .9, .99]).round(2).tolist(), "| OOS", df.t_OOS.quantile([.5, .9, .99]).round(2).tolist())
    print("corr IS/OOS avgR", round(df[["avgR_IS", "avgR_OOS"]].corr().iloc[0, 1], 3))
    print("OOS expectancy > 0 after costs: %d of %d variants (%.1f%%); OOS t>2: %d" % ((df.avgR_OOS > 0).sum(), len(df), 100 * (df.avgR_OOS > 0).mean(), (df.t_OOS > 2).sum()))
    sel = df[df.t_IS > 2.0].sort_values("t_IS", ascending=False)
    if len(sel):
        print(len(sel), "variants with IS t>2;  of which OOS avgR>0:", round((sel.avgR_OOS > 0).mean(), 2), " OOS t>1.65:", round((sel.t_OOS > 1.65).mean(), 2))
        print(sel[["sym", "fam", "n_IS", "n_OOS", "avgR_IS", "t_IS", "win_IS", "pf_IS", "avgR_OOS", "t_OOS", "win_OOS", "pf_OOS"]].head(15).round(2).to_string())

if __name__ == "__main__":
    main()
