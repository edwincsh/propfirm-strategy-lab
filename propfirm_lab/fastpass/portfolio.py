"""Multi-strategy 'desk' on ONE evaluation account: in-sample-selected NQ legs traded together
(max 20 micros in total, no opposite-side overlap = no hedging).  Reads <work>/results_stage3.pkl.
Writes <work>/results_portfolio.pkl and <results>/fastpass_portfolio.json."""
import json, pickle, itertools, numpy as np
from ..paths import RESULTS_DIR, WORK_DIR, ensure
from . import engine as E, evalkit as K
from .variants import gen

def main():
    V = gen(); D = K.Data("NQ")
    with open(WORK_DIR / "results_stage3.pkl", "rb") as f:
        res = pickle.load(f)
    legs = []
    for g in res:
        if g["sym"] != "NQ": continue
        s = g["sel"]["SAFE"]; r = s["r"]
        legs.append((min(r[("IS", 0)]["pass_pct"], r[("IS", 1)]["pass_pct"]), g["fam"], s["vi"]))
    legs.sort(reverse=True)
    print("NQ legs ranked by IS safe pass% :", [(round(a, 1), b, c) for a, b, c in legs[:10]])

    def build(vis):
        recs = []; lg = []
        for k, vi in enumerate(vis):
            rc = D.trades(V[vi]["kern"], V[vi]["p"]); recs.append(rc); lg.append(np.full(len(rc), k))
        rec = np.vstack(recs); leg = np.concatenate(lg)
        o = np.lexsort((rec[:, 2], rec[:, 0])); return rec[o], leg[o]

    def evalp(rec, leg, szs, pc, lc, mt, maxq=20):
        return E.aggregate_port(rec, leg.astype(np.int64), np.array(szs, float), D.pv, D.tick, float(pc), float(lc), int(mt), float(maxq), D.D)

    out = {}; summary = {}
    for k in (1, 2, 3, 4, 6):
        if len(legs) < k: break
        vis = [c for _, _, c in legs[:k]]
        rec, leg = build(vis)
        best = (-1, None)
        for sz, pc, lc, mt in itertools.product((200, 300, 400, 500, 650, 800), (0, 450), (0, 500), (1, 3)):
            arr = evalp(rec, leg, [sz] * k, pc, lc, mt)
            m0 = K.metrics(arr, D.win["IS"], 0); m1 = K.metrics(arr, D.win["IS"], 1)
            sc = min(m0["pass_pct"], m1["pass_pct"]) - 0.01 * m0["mean_sessions"]
            if sc > best[0]: best = (sc, (sz, pc, lc, mt))
        cfg = best[1]; arr = evalp(rec, leg, [cfg[0]] * k, *cfg[1:])
        r = {(w, m): K.metrics(arr, D.win[w], m) for w in ("IS", "OOS") for m in (0, 1)}
        pnl = arr[0][D.yr >= 2018]
        out[k] = dict(legs=[(f, c) for _, f, c in legs[:k]], cfg=cfg, r=r, net=float(pnl.sum()))
        o = r[("OOS", 0)]
        summary[k] = dict(families=[f for _, f, _ in legs[:k]], cfg=dict(risk_usd=cfg[0], daily_profit_cap=cfg[1], daily_loss_cap=cfg[2], max_trades_day=cfg[3]),
                          IS_pass_eod=r[("IS", 0)]["pass_pct"], IS_pass_conservative=r[("IS", 1)]["pass_pct"], OOS_pass_eod=o["pass_pct"], OOS_fail_eod=o["fail_pct"],
                          OOS_open_eod=o["open_pct"], OOS_pass_conservative=r[("OOS", 1)]["pass_pct"], median_sessions_to_pass=o["med_days"], OOS_net_usd=float(pnl.sum()))
        print(k, [f for _, f, _ in legs[:k]], cfg, "IS %.1f/%.1f | OOS pass %.1f fail %.1f open %.1f med %s w3 %.1f w5 %.1f w10 %.1f | cons %.1f | net %.0f" % (
            r[("IS", 0)]["pass_pct"], r[("IS", 1)]["pass_pct"], o["pass_pct"], o["fail_pct"], o["open_pct"], o["med_days"], o["w3"], o["w5"], o["w10"], r[("OOS", 1)]["pass_pct"], out[k]["net"]))
    ensure(WORK_DIR, RESULTS_DIR)
    with open(WORK_DIR / "results_portfolio.pkl", "wb") as f:
        pickle.dump(out, f)
    with open(RESULTS_DIR / "fastpass_portfolio.json", "w") as f:
        json.dump(summary, f, indent=1)

if __name__ == "__main__":
    main()
