"""Stage 4: final write-up numbers for the three nominated candidates (+ the zero-edge reference).

Writes <results>/fastpass_final.json, fastpass_oos_daily_pnl.csv (daily $ P&L of each candidate at its frozen sizing, 2018+)
and fastpass_days_to_pass.csv (outcome and sessions elapsed for every rolling out-of-sample start day)."""
import json, pickle, numpy as np, pandas as pd
from ..paths import RESULTS_DIR, WORK_DIR, ensure
from . import engine as E, evalkit as K
from .variants import gen
V = gen(); D = None; s3 = None          # filled in by main()
def sel(sym, fam, rule):
    g = [x for x in s3 if x["sym"] == sym and x["fam"] == fam]
    return g[0]["sel"][rule] if g else None
CANDS = [
  ("T1", "NQ opening-drive trend (hold to the close)", "NQ", "drive", "SAFE"),
  ("T2", "NQ Donchian + VWAP burst (fast lottery)", "NQ", "donch", "FAST"),
  ("T3", "NQ CPI/NFP release fade", "NQ", "evt_cpi_nfp_fade", "SAFE"),
]
rng = np.random.default_rng(7)
def boot_ci(arr, win, mode=0, n=300, block=20):
    s_lo, s_hi, e_hi = win; m = e_hi - s_lo
    cols = [a[s_lo:e_hi] for a in arr]; ps = []
    for _ in range(n):
        idx = np.concatenate([np.arange(st, st + block) % m for st in rng.integers(0, m, size=m // block + 1)])[:m]
        b = [c[idx] for c in cols]
        o, el, act, fin = E.prop_eval(*b, 0, m - K.HORIZON, m, K.HORIZON, mode)
        ps.append((o == 1).mean() * 100)
    return float(np.percentile(ps, 5)), float(np.percentile(ps, 95))

def tv_like(rec, cfg, d0, d1):
    """Closed-trade statistics for the chosen sizing over [d0, d1] (what TradingView's Strategy Tester summary shows, MNQ contracts)."""
    sz, pc, lc, mt = cfg
    tp = E.aggregate_t(rec, D.D, D.pv, D.tick, float(sz), float(pc), float(lc), int(mt), 0.0)
    day = D.dates[rec[:, 0].astype(int)]
    m = (day >= d0) & (day <= d1) & ~np.isnan(tp[:, 0])
    p = tp[m, 0]
    if len(p) == 0: return {}
    eq = np.cumsum(p); dd = float((np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max())
    gp, gl = p[p > 0].sum(), -p[p < 0].sum()
    return dict(range=f"{d0} to {d1}", net_profit=round(float(p.sum())), gross_profit=round(float(gp)), gross_loss=round(float(-gl)), profit_factor=round(float(gp / gl), 2) if gl > 0 else None,
                trades=int(len(p)), pct_profitable=round(float((p > 0).mean() * 100), 1), avg_trade=round(float(p.mean()), 1),
                avg_win=round(float(p[p > 0].mean()), 1), avg_loss=round(float(p[p < 0].mean()), 1), max_drawdown_closed=round(dd), avg_contracts=round(float(tp[m, 1].mean()), 1),
                largest_win=round(float(p.max())), largest_loss=round(float(p.min())))

def main():
    global D, s3
    D = K.Data("NQ")
    with open(WORK_DIR / "results_stage3.pkl", "rb") as f:
        s3 = pickle.load(f)
    out = {}; daily = {}; dtp = []
    s_lo, s_hi, e_hi = D.win["OOS"]
    for tag, name, sym, fam, rule in CANDS:
        s = sel(sym, fam, rule)
        if s is None:
            print(tag, name, "-> family not present in stage3 results, skipped"); continue
        cfg = s["cfg"]; v = V[s["vi"]]
        rec = D.trades(v["kern"], v["p"]); arr = D.day(rec, *cfg)
        row = dict(tag=tag, name=name, fam=fam, rule=rule, vi=s["vi"], kern=s["kern"], params=s["p"], cfg=dict(risk_usd=cfg[0], daily_profit_cap=cfg[1], daily_loss_cap=cfg[2], max_trades_day=cfg[3]))
        for w in ("IS", "OOS"):
            for mode in (0, 1):
                m = K.metrics(arr, D.win[w], mode)
                # days-to-pass distribution
                lo, hi, eh = D.win[w]
                o, el, act, fin = E.prop_eval(*arr, lo, hi, eh, K.HORIZON, mode)
                q = np.percentile(el[o == 1], [10, 25, 50, 75, 90]).tolist() if (o == 1).any() else None
                m["days_quantiles_p10_25_50_75_90"] = q
                m["fail_day_median"] = float(np.median(el[o == 0])) if (o == 0).any() else None
                row[f"{w}_mode{mode}"] = m
            row[f"{w}_zero_edge"] = s["r"][(w, "zero")]
        row["OOS_pass_ci90"] = boot_ci(arr, D.win["OOS"], 0); row["OOS_cons_pass_ci90"] = boot_ci(arr, D.win["OOS"], 1)
        row["by_year_oos_pass"] = s["r"]["by_year"]
        row["family_oos_pass_median"] = s["r"]["family_oos_pass_median"]
        d_first, d_last = str(D.dates[0]), str(D.dates[-1]); d_oos = str(D.dates[int(np.argmax(D.yr >= 2018))])
        ly, lm = int(d_last[:4]), int(d_last[5:7]); lm -= 7                       # "recent" = the last 8 calendar months
        if lm < 1: ly, lm = ly - 1, lm + 12
        row["tv_full"] = tv_like(rec, cfg, d_oos, d_last); row["tv_recent"] = tv_like(rec, cfg, f"{ly}-{lm:02d}-01", d_last)
        row["tv_is"] = tv_like(rec, cfg, d_first, "2017-12-31")
        out[tag] = row
        daily[tag] = pd.Series(arr[0][s_lo:e_hi], index=D.dates[s_lo:e_hi])
        o, el, act, fin = E.prop_eval(*arr, s_lo, s_hi, e_hi, K.HORIZON, 0)
        dtp.append(pd.DataFrame(dict(tag=tag, start_date=D.dates[s_lo:s_hi], outcome=np.where(o == 1, "pass", np.where(o == 0, "fail", "open")), sessions=el)))
        o = row["OOS_mode0"]; c = row["OOS_mode1"]
        print(f"{tag} {name}\n  cfg {row['cfg']} params {s['p']}\n  IS pass {row['IS_mode0']['pass_pct']:.1f}/cons {row['IS_mode1']['pass_pct']:.1f} | OOS pass {o['pass_pct']:.1f} [90% CI {row['OOS_pass_ci90'][0]:.0f}-{row['OOS_pass_ci90'][1]:.0f}] fail {o['fail_pct']:.1f} open {o['open_pct']:.1f} med {o['med_days']} q {o['days_quantiles_p10_25_50_75_90']} w3 {o['w3']:.1f} w5 {o['w5']:.1f} w10 {o['w10']:.1f} w20 {o['w20']:.1f} | conservative pass {c['pass_pct']:.1f} fail {c['fail_pct']:.1f} | zero-edge {row['OOS_zero_edge']['pass_pct']:.1f} | EV(V=500) {o['ev']:.0f} cost/pass {o['cost_per_pass']:.0f} sess/pass {o['sess_per_pass']:.1f}")
        print("  by-year", row["by_year_oos_pass"]); print("  TV full", row["tv_full"]); print("  TV recent", row["tv_recent"])
    ensure(RESULTS_DIR)
    with open(RESULTS_DIR / "fastpass_final.json", "w") as f:
        json.dump(out, f, indent=1, default=str)
    if daily:
        df = pd.DataFrame(daily); df.index.name = "date"; df.round(2).to_csv(RESULTS_DIR / "fastpass_oos_daily_pnl.csv")
        pd.concat(dtp).to_csv(RESULTS_DIR / "fastpass_days_to_pass.csv", index=False)

if __name__ == "__main__":
    main()
