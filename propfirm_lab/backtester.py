"""Minimal intraday futures backtester for prop-firm evaluation research (stage 1 / "baseline" study).

Conventions
- Bars: 5-minute OHLC in America/New_York, built by prep_data.py.
- Session date: 18:00 ET anchor (Globex day). Minute-of-session `t`: 09:30 -> 570, 18:00 prev day -> -360.
- Signals enter at the OPEN of the next bar (no look-ahead). Stops are stop-market (filled at the
  stop or at a worse gap open, minus 1 tick slippage). Targets are limits filled at the price
  (no slippage). If a bar touches both stop and target, the STOP is assumed first (conservative).
- Costs per micro round trip: $1.50 commission + 1 tick slippage on entry and on stop/time exits.
- Sizing: fixed $ risk per trade -> micros = floor(risk / (stop distance $ + costs)), capped at 20 micros
  (= 2 minis). Trades needing more risk than allowed for 1 micro are skipped.
"""
from __future__ import annotations
import numpy as np, pandas as pd, json, os
from dataclasses import dataclass, asdict
from .paths import CLEAN_DIR, RESULTS_DIR, ensure

SPEC = {"NQ": dict(tick=0.25, pv=2.0), "GC": dict(tick=0.10, pv=10.0)}  # pv = $ per point per MICRO
COMM_RT = 1.50
MAX_MICROS = 20
SLIP_TICKS = 1  # per side, on entries and stop/time exits

def hm(h, m=0):
    """Minute-of-session for an ET clock time (18:00 and later count as the previous evening)."""
    t = h * 60 + m
    return t - 1440 if h >= 18 else t

@dataclass
class Day:
    date: pd.Timestamp
    t: np.ndarray; o: np.ndarray; h: np.ndarray; l: np.ndarray; c: np.ndarray; v: np.ndarray
    adr: float  # average RTH (09:30-16:00) range of the previous 20 sessions, points

def load_days(sym: str) -> list[Day]:
    import pickle
    cache = os.path.join(CLEAN_DIR, f"{sym}_days.pkl")
    src = os.path.join(CLEAN_DIR, f"{sym}_5m.parquet")
    if os.path.exists(cache) and os.path.getmtime(cache) > os.path.getmtime(src):
        with open(cache, "rb") as f:
            return pickle.load(f)
    days = _load_days(sym)
    with open(cache, "wb") as f:
        pickle.dump(days, f)
    return days

def _load_days(sym: str) -> list[Day]:
    df = pd.read_parquet(os.path.join(CLEAN_DIR, f"{sym}_5m.parquet"))
    idx = df.index
    mins = idx.hour * 60 + idx.minute
    t = np.where(idx.hour >= 18, mins - 1440, mins)
    sess = (idx + pd.Timedelta(hours=6)).normalize().tz_localize(None)
    df = df.assign(t=t, sess=sess)
    df = df[(df.t < hm(17))]
    days, rth_rng = [], []
    for d, g in df.groupby("sess", sort=True):
        r = g[(g.t >= 570) & (g.t < 960)]
        if len(r) < 60 or d.weekday() >= 5:
            continue  # skip holidays / short sessions / Sunday-only stubs
        rng = r.high.max() - r.low.min()
        adr = float(np.mean(rth_rng[-20:])) if len(rth_rng) >= 20 else np.nan
        rth_rng.append(rng)
        days.append(Day(d, g.t.values, g.open.values, g.high.values, g.low.values, g.close.values,
                        g.volume.values.astype(float), adr))
    return days

def first_idx(day: Day, tmin: int) -> int | None:
    k = np.searchsorted(day.t, tmin)
    return int(k) if k < len(day.t) else None

def simulate(day: Day, sym: str, i: int, side: int, stop: float, target: float | None,
             exit_t: int, setup: str = "") -> dict | None:
    """Enter at open of bar i. side=+1 long, -1 short. Returns a trade dict (points per 1 micro)."""
    tick, pv = SPEC[sym]["tick"], SPEC[sym]["pv"]
    if i is None or i >= len(day.t) or day.t[i] >= exit_t:
        return None
    entry = day.o[i] + side * tick * SLIP_TICKS  # slippage
    risk = (entry - stop) * side
    if risk <= tick:
        return None
    mae = 0.0; exit_px = None; reason = "time"; j = i
    for j in range(i, len(day.t)):
        if day.t[j] >= exit_t:
            exit_px = day.o[j] - side * tick * SLIP_TICKS; reason = "time"; break
        hi, lo = day.h[j], day.l[j]
        adverse = (lo - entry) if side > 0 else (entry - hi)
        mae = min(mae, adverse)
        stop_hit = lo <= stop if side > 0 else hi >= stop
        tgt_hit = target is not None and (hi >= target if side > 0 else lo <= target)
        if stop_hit:
            gap = day.o[j] if (side > 0 and day.o[j] < stop) or (side < 0 and day.o[j] > stop) else stop
            exit_px = gap - side * tick * SLIP_TICKS; reason = "stop"; mae = min(mae, (exit_px - entry) * side); break
        if tgt_hit:
            exit_px = target; reason = "target"; break
    if exit_px is None:  # data ended before exit time
        exit_px = day.c[j] - side * tick * SLIP_TICKS; reason = "eod"
    pts = (exit_px - entry) * side
    return dict(date=str(day.date.date()), setup=setup, side=side, t_in=int(day.t[i]), t_out=int(day.t[j]),
                entry=float(entry), exit=float(exit_px), stop=float(stop), risk_pts=float(risk),
                pts=float(pts), mae_pts=float(mae), reason=reason, hold_bars=int(j - i))

def size_trades(trades: pd.DataFrame, sym: str, risk_usd: float) -> pd.DataFrame:
    pv = SPEC[sym]["pv"]
    t = trades.copy()
    per_micro_risk = t.risk_pts * pv + COMM_RT
    t["qty"] = np.minimum(MAX_MICROS, np.floor(risk_usd / per_micro_risk)).astype(int)
    t["pnl1"] = t.pts * pv - COMM_RT                  # $ for 1 micro, net
    t["R"] = t.pnl1 / per_micro_risk                   # net R multiple
    t["pnl"] = t.qty * t.pnl1
    t["mae_usd"] = t.qty * (t.mae_pts * pv)
    return t[t.qty > 0]

def max_dd(x: np.ndarray) -> float:
    eq = np.cumsum(x); peak = np.maximum.accumulate(np.concatenate([[0], eq]))[1:]
    return float((peak - eq).max()) if len(x) else 0.0

def stats(t: pd.DataFrame) -> dict:
    if len(t) == 0:
        return dict(n=0)
    wins, losses = t.pnl[t.pnl > 0].sum(), -t.pnl[t.pnl < 0].sum()
    daily = t.groupby("date").pnl.sum()
    tot = daily.sum()
    years = max((pd.Timestamp(t.date.iloc[-1]) - pd.Timestamp(t.date.iloc[0])).days / 365.25, 0.1)
    return dict(n=int(len(t)), trades_per_year=round(len(t) / years, 1), win=round(float((t.pnl1 > 0).mean()) * 100, 1),
                avgR=round(float(t.R.mean()), 3), pf=round(float(wins / losses), 2) if losses > 0 else None,
                total_1micro=round(float(t.pnl1.sum())), maxdd_1micro=round(max_dd(t.pnl1.values)),
                total_sized=round(float(tot)), maxdd_sized=round(max_dd(t.pnl.values)),
                best_day_share=round(float(daily.max() / tot) * 100, 1) if tot > 0 else None,
                avg_qty=round(float(t.qty.mean()), 1))

def daily_paths(t: pd.DataFrame, all_dates: list[str]) -> pd.DataFrame:
    """Per calendar session: total pnl and the lowest intraday running pnl (using each trade's MAE)."""
    rows = {}
    for d, g in t.groupby("date", sort=False):
        cum, low = 0.0, 0.0
        for pnl, mae in zip(g.pnl.values, g.mae_usd.values):
            low = min(low, cum + mae); cum += pnl; low = min(low, cum)
        rows[d] = (cum, low)
    out = pd.DataFrame([(d, *rows.get(d, (0.0, 0.0))) for d in all_dates], columns=["date", "pnl", "low"])
    return out

def prop_eval(daily: pd.DataFrame, start=25000.0, target=1250.0, mll=1000.0, trail_until=26100.0,
               lock_at=25100.0, consistency=0.40, max_days=250) -> dict:
    """Simulate a Flex-25k-style prop-firm evaluation from every possible start day.
    EOD trailing MLL (raised from the highest end-of-day balance), locked at 25,100 once a close >= 26,100.
    Breach if intraday equity (approx. via trade MAE) touches the MLL. Pass when profit >= target AND the best
    single day is <= 40% of total profit. Attempts that reach neither within max_days are 'open'."""
    pnl, low = daily.pnl.values, daily.low.values
    res, days_to_pass, delayed = [], [], 0
    n = len(pnl)
    for s in range(n - 5):
        bal, peak, best, hit_target = start, start, 0.0, False
        outcome = "open"
        for k in range(s, min(n, s + max_days)):
            floor = lock_at if peak >= trail_until else peak - mll
            if bal + low[k] <= floor:
                outcome = "fail"; break
            bal += pnl[k]; best = max(best, pnl[k]); peak = max(peak, bal)
            prof = bal - start
            if prof >= target:
                if best <= consistency * prof:
                    outcome = "pass"; days_to_pass.append(k - s + 1); break
                hit_target = True
        if outcome == "pass" and hit_target:
            delayed += 1
        res.append(outcome)
    res = np.array(res)
    if len(res) == 0:
        return {}
    return dict(attempts=int(len(res)), pass_pct=round(float((res == "pass").mean()) * 100, 1),
                fail_pct=round(float((res == "fail").mean()) * 100, 1), open_pct=round(float((res == "open").mean()) * 100, 1),
                median_days_to_pass=float(np.median(days_to_pass)) if days_to_pass else None,
                passes_delayed_by_consistency_pct=round(float(100 * delayed) / max(1, (res == "pass").sum()), 1))

def run_grid(sym: str, days: list[Day], strat, grid: list[dict]) -> dict[str, pd.DataFrame]:
    out = {}
    for p in grid:
        tr = []
        for d in days:
            if np.isnan(d.adr):
                continue
            tr.extend([x for x in strat(d, sym, **p) if x])
        out[json.dumps(p, sort_keys=True)] = pd.DataFrame(tr)
    return out

def walk_forward(results: dict[str, pd.DataFrame], sym: str, test_years: range, min_train_years=3) -> tuple[pd.DataFrame, list]:
    """Anchored walk-forward: each test year uses the parameter set with the best t-stat of net R
    on ALL prior years (min 30 trades). Returns concatenated out-of-sample trades and the choice log."""
    picks, chunks = [], []
    for y in test_years:
        best, best_score = None, -1e9
        for k, df in results.items():
            if df.empty: continue
            r = size_trades(df, sym, 200.0)
            tr = r[pd.to_datetime(r.date).dt.year < y]
            if len(tr) < 30 or tr.date.str[:4].nunique() < min_train_years: continue
            score = tr.R.mean() / (tr.R.std() + 1e-9) * np.sqrt(len(tr))
            if score > best_score: best, best_score = k, score
        if best is None: continue
        df = results[best]
        chunks.append(df[pd.to_datetime(df.date).dt.year == y])
        picks.append(dict(year=y, params=json.loads(best), train_tstat=round(float(best_score), 2)))
    return (pd.concat(chunks) if chunks else pd.DataFrame()), picks

def report(name: str, sym: str, days: list[Day], results: dict[str, pd.DataFrame], test_from=2018,
           risks=(100, 150, 200, 250, 300)) -> dict:
    last_year = days[-1].date.year
    wf, picks = walk_forward(results, sym, range(test_from, last_year + 1))
    oos_dates = [str(d.date.date()) for d in days if d.date.year >= test_from]
    grid_oos = {}
    for k, df in results.items():
        if df.empty: continue
        r = size_trades(df[pd.to_datetime(df.date).dt.year >= test_from], sym, 200.0)
        ins = size_trades(df[pd.to_datetime(df.date).dt.year < test_from], sym, 200.0)
        grid_oos[k] = dict(oos=stats(r), insample=stats(ins))
    out = dict(strategy=name, symbol=sym, test_from=test_from, data_from=str(days[0].date.date()),
               data_to=str(days[-1].date.date()), wf_picks=picks, grid=grid_oos, by_risk={})
    if not wf.empty:
        for risk in risks:
            s = size_trades(wf, sym, float(risk))
            dp = daily_paths(s, oos_dates)
            # zero-edge benchmark: same trades, P&L de-meaned to an expectancy of exactly $0
            z = s.assign(pnl=s.pnl - s.pnl.mean())
            base = prop_eval(daily_paths(z, oos_dates))
            st = stats(s); st["signals"] = int(len(wf)); st["skipped_too_wide"] = int(len(wf) - len(s))
            out["by_risk"][risk] = dict(stats=st, eval=prop_eval(dp), zero_edge_eval=base)
        s = size_trades(wf, sym, 200.0)
        dp = daily_paths(s, oos_dates)
        out["equity_200"] = [(d, round(float(v))) for d, v in zip(dp.date, dp.pnl.cumsum())][::5]
        yr = s.assign(y=s.date.str[:4]).groupby("y").agg(n=("R", "size"), avgR=("R", "mean"), pnl=("pnl", "sum"))
        out["by_year_200"] = {k: dict(n=int(v.n), avgR=round(float(v.avgR), 3), pnl=round(float(v.pnl))) for k, v in yr.iterrows()}
        ensure(RESULTS_DIR / "baseline")
        s.to_csv(RESULTS_DIR / "baseline" / f"{name}_{sym}_wf_trades.csv", index=False)
    ensure(RESULTS_DIR / "baseline")
    with open(RESULTS_DIR / "baseline" / f"{name}_{sym}.json", "w") as f:
        json.dump(out, f, indent=1, default=str)
    h = out["by_risk"].get(200, {})
    print(f"{name:14s} {sym}  WF-OOS {test_from}+ :", h.get("stats"), "\n   eval@$200 risk:", h.get("eval"), "\n   zero-edge:", h.get("zero_edge_eval"))
    return out

# ---------- shared helpers for strategies ----------
def vwap_bands(day: Day, t0=570):
    m = day.t >= t0
    tp = (day.h + day.l + day.c) / 3
    v = np.where(m, np.maximum(day.v, 1), 0)
    cv = np.cumsum(v); cpv = np.cumsum(v * tp); cpv2 = np.cumsum(v * tp * tp)
    with np.errstate(invalid="ignore", divide="ignore"):
        vw = cpv / cv; sd = np.sqrt(np.maximum(cpv2 / cv - vw ** 2, 0))
    return vw, sd
