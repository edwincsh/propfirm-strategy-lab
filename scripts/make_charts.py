"""Draw the README charts from the small result files in results/ (no market data needed).

    python scripts/make_charts.py [--results results] [--out docs/img]

Reads  fastpass_final.json, fastpass_oos_daily_pnl.csv, fastpass_days_to_pass.csv, edge_scan_summary.csv
Writes pass_rate_by_candidate.png, t1_oos_equity.png, days_to_pass.png, edge_scan_oos_expectancy.png
"""
import argparse, json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
COL = {"pass": "#2e7d32", "fail": "#c62828", "open": "#9e9e9e", "T1": "#1565c0", "T2": "#ef6c00", "T3": "#6a1b9a", "zero": "#455a64"}
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.25,
                     "figure.dpi": 100, "savefig.dpi": 150, "savefig.bbox": "tight"})
NOTE = "Out-of-sample 2018-2026, parameters frozen on <=2017. Costs + slippage included. Research only, not advice."


def chart_pass_rates(res, out):
    tags = [t for t in ("T1", "T2", "T3") if t in res]
    if not tags: return False
    fig, ax = plt.subplots(1, 2, figsize=(12, 5.4), gridspec_kw={"width_ratios": [1, 1.25]})
    x = np.arange(len(tags))
    p = np.array([res[t]["OOS_mode0"]["pass_pct"] for t in tags]); f = np.array([res[t]["OOS_mode0"]["fail_pct"] for t in tags]); o = np.array([res[t]["OOS_mode0"]["open_pct"] for t in tags])
    ax[0].bar(x, p, color=COL["pass"], label="passed"); ax[0].bar(x, f, bottom=p, color=COL["fail"], label="failed (drawdown breach)"); ax[0].bar(x, o, bottom=p + f, color=COL["open"], label="still open after 60 sessions")
    for i in range(len(tags)):
        ax[0].text(x[i], p[i] / 2, f"{p[i]:.0f}%", ha="center", va="center", color="white", fontweight="bold")
        if f[i] > 6: ax[0].text(x[i], p[i] + f[i] / 2, f"{f[i]:.0f}%", ha="center", va="center", color="white")
    ax[0].set_xticks(x, tags); ax[0].set_ylabel("% of rolling start days"); ax[0].set_ylim(0, 100); ax[0].set_title("Simulated evaluation outcomes")
    ax[0].legend(loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=1, frameon=False, fontsize=8)
    w = 0.26
    eod = p; cons = np.array([res[t]["OOS_mode1"]["pass_pct"] for t in tags]); zero = np.array([res[t]["OOS_zero_edge"]["pass_pct"] for t in tags])
    ci = np.array([res[t]["OOS_pass_ci90"] for t in tags])
    ax[1].bar(x - w, eod, w, color=COL["pass"], label="pass %, end-of-day drawdown rule", yerr=[eod - ci[:, 0], ci[:, 1] - eod], capsize=3, ecolor="#1b5e20")
    ax[1].bar(x, cons, w, color="#81c784", label="pass %, conservative intraday rule")
    ax[1].bar(x + w, zero, w, color=COL["zero"], label="zero-edge benchmark (same trades, P&L shifted to $0 expectancy)")
    for xs, vals in ((x - w, eod), (x, cons), (x + w, zero)):
        for xi, v in zip(xs, vals): ax[1].text(xi, v + 0.8, f"{v:.0f}", ha="center", fontsize=8, bbox=dict(fc="white", ec="none", pad=0.5, alpha=0.8), zorder=5)
    ax[1].set_xticks(x, [f"{t}\n{res[t]['name'].split('(')[0].strip()}" for t in tags], fontsize=8); ax[1].set_ylabel("% of attempts that pass"); ax[1].set_ylim(0, max(55, ci[:, 1].max() + 10))
    ax[1].set_title("Pass rate vs a zero-edge version of the same trades"); ax[1].legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), frameon=False, fontsize=8)
    fig.suptitle("Three nominated NQ candidates: a pass rate is mostly structure, edge is the (small) gap to the dark bar", y=1.06, fontsize=11, fontweight="bold")
    fig.text(0.5, 1.005, NOTE + " Error bars: 90% block-bootstrap CI.", fontsize=8, color="#555", ha="center")
    fig.savefig(out / "pass_rate_by_candidate.png"); plt.close(fig); return True


def chart_equity(daily, res, out):
    if "T1" not in daily: return False
    s = daily["T1"].dropna(); eq = s.cumsum(); dd = eq - eq.cummax(); d = pd.to_datetime(eq.index)
    fig, ax = plt.subplots(2, 1, figsize=(11, 5.6), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    ax[0].plot(d, eq.values, color=COL["T1"], lw=1.4)
    ax[0].fill_between(d, 0, eq.values, color=COL["T1"], alpha=0.08)
    ax[0].axhline(0, color="#999", lw=0.8)
    ax[0].set_ylabel("cumulative net P&L ($)")
    t = res.get("T1", {}); tv = t.get("tv_full", {}); rc = t.get("tv_recent", {})
    txt = f"{tv.get('trades', '?')} trades | {tv.get('pct_profitable', '?')}% win | profit factor {tv.get('profit_factor', '?')} | max closed-trade drawdown ${tv.get('max_drawdown_closed', 0):,.0f}"
    ax[0].set_title(f"T1 NQ opening-drive trend, out-of-sample equity (MNQ, $500 risk/trade)\n{txt}", fontsize=10, loc="left")
    if rc:
        ax[0].annotate(f"Apr-Nov 2026: {'-' if rc.get('net_profit', 0) < 0 else '+'}${abs(rc.get('net_profit', 0)):,.0f} (profit factor {rc.get('profit_factor')})", xy=(d[-1], eq.values[-1]), xytext=(-90, -95), textcoords="offset points",
                       arrowprops=dict(arrowstyle="->", color="#c62828"), color="#c62828", fontsize=9)
    ax[1].fill_between(d, dd.values, 0, color=COL["fail"], alpha=0.5); ax[1].set_ylabel("drawdown ($)")
    fig.text(0.01, -0.02, NOTE + " Equity is the sum of daily P&L at fixed risk sizing, not a live account.", fontsize=8, color="#555")
    fig.tight_layout(); fig.savefig(out / "t1_oos_equity.png"); plt.close(fig); return True


def chart_days(dtp, res, out):
    tags = [t for t in ("T1", "T2", "T3") if t in set(dtp.tag)]
    if not tags: return False
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.4))
    bins = np.arange(0.5, 61.5, 1)
    for t in tags:
        g = dtp[dtp.tag == t]; ps = g[g.outcome == "pass"].sessions.values
        if len(ps): ax[0].hist(ps, bins=bins, histtype="stepfilled", alpha=0.35, color=COL[t], label=f"{t}  median {np.median(ps):.0f} sessions")
        if len(ps): ax[0].axvline(np.median(ps), color=COL[t], ls="--", lw=1)
    ax[0].set_xlabel("sessions until the evaluation is passed"); ax[0].set_ylabel("number of passing attempts"); ax[0].set_title("Days-to-pass distribution (passing attempts only)"); ax[0].legend(frameon=False)
    ax[0].axvline(3, color="#999", lw=1, ls=":"); ax[0].text(9, ax[0].get_ylim()[1] * 0.55, "dotted line: 3 sessions, the fastest\npossible pass under a 40% consistency rule", fontsize=8, color="#666", va="top")
    xs = np.arange(1, 61)
    for t in tags:
        g = dtp[dtp.tag == t]; n = len(g)
        cum = [100 * ((g.outcome == "pass") & (g.sessions <= k)).sum() / n for k in xs]
        ax[1].plot(xs, cum, color=COL[t], lw=2, label=t)
    ax[1].set_xlabel("sessions since the start day"); ax[1].set_ylabel("% of all attempts passed by then"); ax[1].set_ylim(0, 50); ax[1].set_title("Cumulative pass probability (every rolling start day counts)"); ax[1].legend(frameon=False)
    fig.text(0.01, -0.04, NOTE, fontsize=8, color="#555")
    fig.tight_layout(); fig.savefig(out / "days_to_pass.png"); plt.close(fig); return True


def chart_edge(es, out):
    if len(es) < 10: return False
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.6))
    lo, hi = es.avgR_OOS.quantile([0.005, 0.995]); bins = np.linspace(lo, hi, 60)
    ax[0].hist(es.avgR_OOS, bins=bins, color="#546e7a")
    pos = int((es.avgR_OOS > 0).sum())
    ax[0].axvline(0, color=COL["fail"], lw=1.5)
    ax[0].set_xlabel("average net R per trade, out-of-sample (after costs; 0.5-99.5th percentile shown)"); ax[0].set_ylabel("number of strategy variants")
    ax[0].set_title(f"{len(es):,} variants: {pos:,} ({100 * pos / len(es):.0f}%) have positive out-of-sample expectancy", loc="left", fontsize=10)
    ax[0].text(0.98, 0.95, f"median {es.avgR_OOS.median():+.2f} R", transform=ax[0].transAxes, ha="right", va="top", fontsize=9)
    sub = es.sample(min(len(es), 3000), random_state=1)
    ax[1].scatter(sub.avgR_IS, sub.avgR_OOS, s=7, alpha=0.35, color="#546e7a")
    lim = [min(es.avgR_IS.quantile(0.01), es.avgR_OOS.quantile(0.01)), max(es.avgR_IS.quantile(0.99), es.avgR_OOS.quantile(0.99))]
    ax[1].plot(lim, lim, color="#999", ls="--", lw=1); ax[1].axhline(0, color=COL["fail"], lw=1); ax[1].axvline(0, color=COL["fail"], lw=1)
    ax[1].set_xlim(lim); ax[1].set_ylim(lim)
    c = es[["avgR_IS", "avgR_OOS"]].corr().iloc[0, 1]
    ax[1].set_xlabel("average net R per trade, in-sample (<=2017)"); ax[1].set_ylabel("average net R per trade, out-of-sample (2018+)")
    best = es[es.t_IS > 2]
    ax[1].set_title(f"In-sample vs out-of-sample expectancy (correlation {c:.2f})", loc="left", fontsize=10)
    ax[1].text(0.02, 0.97, f"{len(best)} of {len(es):,} variants reached in-sample t-stat > 2", transform=ax[1].transAxes, va="top", fontsize=9)
    fig.text(0.01, -0.04, "1 contract, 1 tick slippage per side, $1.30 round-trip commission. 5-minute bars, NQ and gold futures. Research only, not advice.", fontsize=8, color="#555")
    fig.tight_layout(); fig.savefig(out / "edge_scan_oos_expectancy.png"); plt.close(fig); return True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--results", default=str(ROOT / "results")); ap.add_argument("--out", default=str(ROOT / "docs" / "img"))
    a = ap.parse_args(); R = Path(a.results); O = Path(a.out); O.mkdir(parents=True, exist_ok=True)
    res = json.load(open(R / "fastpass_final.json")) if (R / "fastpass_final.json").exists() else {}
    done = []
    if res: done.append(("pass_rate_by_candidate.png", chart_pass_rates(res, O)))
    if (R / "fastpass_oos_daily_pnl.csv").exists(): done.append(("t1_oos_equity.png", chart_equity(pd.read_csv(R / "fastpass_oos_daily_pnl.csv", index_col=0), res, O)))
    if (R / "fastpass_days_to_pass.csv").exists(): done.append(("days_to_pass.png", chart_days(pd.read_csv(R / "fastpass_days_to_pass.csv"), res, O)))
    if (R / "edge_scan_summary.csv").exists(): done.append(("edge_scan_oos_expectancy.png", chart_edge(pd.read_csv(R / "edge_scan_summary.csv"), O)))
    for n, ok in done: print(("wrote " if ok else "skipped ") + str(O / n))

if __name__ == "__main__":
    main()
