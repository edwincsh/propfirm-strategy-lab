"""Collapse results/baseline/*.json into one small CSV: results/baseline_summary.csv

One row per (strategy, instrument) at $200 risk per trade: walk-forward out-of-sample trade stats and the simulated
evaluation outcome next to the zero-edge benchmark (same trades, P&L shifted to $0 expectancy)."""
import json, sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from propfirm_lab.paths import RESULTS_DIR


def main():
    rows = []
    for f in sorted((RESULTS_DIR / "baseline").glob("s[1-8]_*.json")):
        d = json.load(open(f))
        h = d.get("by_risk", {}).get("200") or d.get("by_risk", {}).get(200)
        if not h:
            continue
        st, ev, z = h["stats"], h.get("eval", {}), h.get("zero_edge_eval", {})
        rows.append(dict(strategy=d.get("strategy", f.stem), symbol=d.get("symbol"), oos_from=d.get("test_from"), trades=st.get("n"),
                         win_pct=st.get("win"), avg_R=st.get("avgR"), profit_factor=st.get("pf"), net_usd_sized=st.get("total_sized"),
                         maxdd_usd_sized=st.get("maxdd_sized"), eval_pass_pct=ev.get("pass_pct"), eval_fail_pct=ev.get("fail_pct"),
                         eval_open_pct=ev.get("open_pct"), median_days_to_pass=ev.get("median_days_to_pass"),
                         zero_edge_pass_pct=z.get("pass_pct"), zero_edge_fail_pct=z.get("fail_pct")))
    df = pd.DataFrame(rows)
    out = RESULTS_DIR / "baseline_summary.csv"
    df.to_csv(out, index=False)
    print(df.to_string(index=False))
    print("->", out)


if __name__ == "__main__":
    main()
