"""Family leaderboard: one row per (instrument, family, selection rule) with in-sample and out-of-sample pass rates.
Reads <work>/results_stage3.pkl, writes <results>/fastpass_leaderboard.csv."""
import pickle
import pandas as pd
from ..paths import RESULTS_DIR, WORK_DIR, ensure

def main():
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 50); pd.set_option("display.max_rows", 200)
    with open(WORK_DIR / "results_stage3.pkl", "rb") as f:
        res = pickle.load(f)
    rows = []
    for g in res:
        for rule, s in g["sel"].items():
            r = s["r"]; o = r[("OOS", 0)]; i = r[("IS", 0)]; z = r[("OOS", "zero")]; c = r[("OOS", 1)]
            rows.append(dict(sym=g["sym"], fam=g["fam"], rule=rule, nvar=g["n_variants"], vi=s["vi"], cfg=s["cfg"], IS=i["pass_pct"],
                             IS_c=r[("IS", 1)]["pass_pct"], OOS=o["pass_pct"], OOS_fail=o["fail_pct"], OOS_open=o["open_pct"], med=o["med_days"],
                             w3=o["w3"], w5=o["w5"], w10=o["w10"], OOS_c=c["pass_pct"], zero=z["pass_pct"], fam_med=r["family_oos_pass_median"],
                             net=r["oos_net"]))
    df = pd.DataFrame(rows)
    ensure(RESULTS_DIR)
    df.round(2).to_csv(RESULTS_DIR / "fastpass_leaderboard.csv", index=False)
    print(df[df.rule == "SAFE"].sort_values("OOS", ascending=False).round(1).to_string(index=False))
    print(df[df.rule == "FAST"].sort_values("OOS", ascending=False).head(15).round(1).to_string(index=False))

if __name__ == "__main__":
    main()
