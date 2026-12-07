"""Fast-pass research engine (numba). 5-minute NY-time grid, [day x 276 slots], slot k <-> t = -360 + 5k minutes from midnight ET
(k=0 -> 18:00 previous evening, k=114 -> 09:30, k=191 -> 15:55).

Fill model (same spirit as ../backtester.py, tightened):
* signal on a bar CLOSE, entry at the NEXT bar OPEN, +1 tick adverse slippage;
* stops are stop-market: filled at the stop (or the gap open if worse), 1 tick slippage;
* time exits at the open of the exit bar, 1 tick slippage;
* targets are limit orders: only filled if price trades THROUGH the target by 1 tick (no slippage);
* if one bar touches both stop and target the STOP is taken first;
* within a bar the adverse extreme is assumed to come before the favourable one when building the intraday equity path.
Costs: $1.30 round trip per micro, $4.00 round trip per mini (10 micros = 1 mini); 1 tick slippage per side as above.
"""
import numpy as np
from numba import njit
from ..paths import CLEAN_DIR
NB = 276
TICK = {"NQ": 0.25, "GC": 0.10}
PV = {"NQ": 2.0, "GC": 10.0}            # $ per point per MICRO (MNQ, MGC)
COMM_MICRO, COMM_MINI, MAXQ = 1.30, 4.00, 20
NAN = np.nan

def load(sym):
    z = np.load(CLEAN_DIR / f"{sym}_grid.npz", allow_pickle=False)
    g = {k: z[k] for k in z.files}
    # drop the (possibly partial) last session
    return {k: (v[:-1] if hasattr(v, "__len__") and len(v) == len(g["dates"]) else v) for k, v in g.items()}

def S(t): return (int(t) + 360) // 5            # minute-of-day (ET) -> slot; hm(h,m) = h*60+m (<18h) or h*60+m-1440 (>=18h)

# ---------------------------------------------------------------------------------------------------------------- simulator
# record columns
R_DAY, R_SIDE, R_IIN, R_JOUT, R_ENTRY, R_EXIT, R_RISK, R_PTS, R_LOW, R_HIGH, R_DD, R_WHY, NF = range(13)

@njit(cache=True)
def sim(O, H, L, C, d, i, side, stop, target, exit_i, tick, rec, n):
    """Enter at open of slot i. Writes a record into rec[n] and returns True on success."""
    if i < 0 or i >= NB - 1 or exit_i <= i:
        return False
    o = O[d, i]
    if np.isnan(o) or np.isnan(stop):
        return False
    entry = o + side * tick
    risk = (entry - stop) * side
    if risk <= 2 * tick:
        return False
    peak = 0.0; low = 0.0; high = 0.0; dd = 0.0
    exit_px = np.nan; why = 2; jj = i; last_c = np.nan
    has_t = not np.isnan(target)
    for j in range(i, NB):
        if np.isnan(O[d, j]):
            continue
        if j >= exit_i:
            exit_px = O[d, j] - side * tick; why = 2; jj = j
            break
        hi = H[d, j]; lo = L[d, j]
        adv = (lo - entry) if side > 0 else (entry - hi)
        fav = (hi - entry) if side > 0 else (entry - lo)
        stop_hit = (lo <= stop) if side > 0 else (hi >= stop)
        tgt_hit = has_t and ((hi >= target + tick) if side > 0 else (lo <= target - tick))
        last_c = C[d, j]; jj = j
        if stop_hit:
            fill = stop
            if side > 0 and O[d, j] < stop: fill = O[d, j]
            if side < 0 and O[d, j] > stop: fill = O[d, j]
            exit_px = fill - side * tick; why = 0
            eq = (exit_px - entry) * side
            lw = min(adv, eq)
            low = min(low, lw); dd = max(dd, peak - lw)
            break
        low = min(low, adv); dd = max(dd, peak - adv)
        if tgt_hit:
            exit_px = target; why = 1
            peak = max(peak, (target - entry) * side); high = max(high, peak)
            break
        peak = max(peak, fav); high = max(high, fav)
    if np.isnan(exit_px):
        if np.isnan(last_c):
            return False
        exit_px = last_c - side * tick; why = 2
    pts = (exit_px - entry) * side
    low = min(low, pts); high = max(high, pts)
    rec[n, 0] = d; rec[n, 1] = side; rec[n, 2] = i; rec[n, 3] = jj; rec[n, 4] = entry; rec[n, 5] = exit_px
    rec[n, 6] = risk; rec[n, 7] = pts; rec[n, 8] = low; rec[n, 9] = high; rec[n, 10] = dd; rec[n, 11] = why
    return True

@njit(cache=True)
def _tgt(entry, side, risk, adr, kind, p):
    """kind 0: p x R from entry, 1: p x ADR from entry, else none"""
    if kind == 0: return entry + side * p * risk
    if kind == 1: return entry + side * p * adr
    return np.nan

@njit(cache=True)
def _evok(ev, evf):
    if evf == 0: return True
    if evf == 1: return ev != 0           # event days only
    return ev == 0                         # non-event days only

# ---------------------------------------------------------------------------------------------------------------- families
@njit(cache=True)
def k_orb(O, H, L, C, V, adr, pdh, pdl, pdc, ev, tick, p):
    """p: open_slot, or_n, stop_mode, stop_p, tgt_kind, tgt_p, cutoff_n (bars after OR in which a break may occur), exit_slot, mode(0 follow,1 fade), evf
    stop_mode 0: opposite OR extreme, 1: OR midpoint, 2: stop_p x ADR, 3: stop_p x OR range.  fade: enter against a break that closes back inside within 3 bars; stop = break extreme."""
    D = O.shape[0]
    rec = np.zeros((D * 4, NF)); n = 0
    s = int(p[0]); on = int(p[1]); sm = int(p[2]); sp = p[3]; tk = int(p[4]); tp = p[5]; cut = int(p[6]); ex = int(p[7]); mode = int(p[8]); evf = int(p[9])
    for d in range(D):
        if np.isnan(adr[d]) or not _evok(ev[d], evf): continue
        orh = -1e18; orl = 1e18; ok = True
        for k in range(s, s + on):
            if np.isnan(H[d, k]): ok = False; break
            orh = max(orh, H[d, k]); orl = min(orl, L[d, k])
        if not ok or orh <= orl: continue
        rng = orh - orl
        e0 = s + on
        for i in range(e0, min(e0 + cut, ex - 2)):
            if np.isnan(C[d, i]): continue
            side = 0
            if C[d, i] > orh: side = 1
            elif C[d, i] < orl: side = -1
            if side == 0: continue
            if mode == 0:
                est = O[d, i + 1]
                if sm == 0: stop = orl if side > 0 else orh
                elif sm == 1: stop = (orh + orl) / 2
                elif sm == 2: stop = est - side * sp * adr[d]
                else: stop = est - side * sp * rng
                risk = (est + side * tick - stop) * side
                tgt = _tgt(est + side * tick, side, risk, adr[d], tk, tp)
                if sim(O, H, L, C, d, i + 1, side, stop, tgt, ex, tick, rec, n): n += 1
            else:
                ext = H[d, i] if side > 0 else L[d, i]
                for m in range(i + 1, min(i + 4, ex - 2)):
                    if np.isnan(C[d, m]): continue
                    ext = max(ext, H[d, m]) if side > 0 else min(ext, L[d, m])
                    back = (C[d, m] <= orh) if side > 0 else (C[d, m] >= orl)
                    if back:
                        fs = -side
                        est = O[d, m + 1]
                        stop = ext + side * tick
                        risk = (est + fs * tick - stop) * fs
                        if tk == 3:   # target = opposite OR extreme
                            tgt = orl if fs < 0 else orh
                        else:
                            tgt = _tgt(est + fs * tick, fs, risk, adr[d], tk, tp)
                        if sim(O, H, L, C, d, m + 1, fs, stop, tgt, ex, tick, rec, n): n += 1
                        break
            break
    return rec[:n]

@njit(cache=True)
def k_drive(O, H, L, C, V, adr, pdh, pdl, pdc, ev, tick, p):
    """p: open_slot, n_bars, th (x ADR), mode(0 drive,1 fade), stop_p (x ADR), tgt_kind, tgt_p, exit_slot, evf"""
    D = O.shape[0]; rec = np.zeros((D * 4, NF)); n = 0
    s = int(p[0]); nb = int(p[1]); th = p[2]; mode = int(p[3]); sp = p[4]; tk = int(p[5]); tp = p[6]; ex = int(p[7]); evf = int(p[8])
    for d in range(D):
        if np.isnan(adr[d]) or not _evok(ev[d], evf): continue
        if np.isnan(O[d, s]) or np.isnan(C[d, s + nb - 1]): continue
        mv = C[d, s + nb - 1] - O[d, s]
        if abs(mv) < th * adr[d]: continue
        side = 1 if mv > 0 else -1
        if mode == 1: side = -side
        i = s + nb
        est = O[d, i]
        stop = est - side * sp * adr[d]
        risk = sp * adr[d] + tick
        tgt = _tgt(est + side * tick, side, risk, adr[d], tk, tp)
        if sim(O, H, L, C, d, i, side, stop, tgt, ex, tick, rec, n): n += 1
    return rec[:n]

@njit(cache=True)
def k_vwap(O, H, L, C, V, adr, pdh, pdl, pdc, ev, tick, p):
    """p: k (sd bands), stop_p (x ADR), tgt_kind (0: fraction f of the way back to VWAP, 1: x ADR), tgt_p, max_trades, start_slot, end_slot, exit_slot, evf, sd_floor (x ADR)"""
    D = O.shape[0]; rec = np.zeros((D * 4, NF)); n = 0
    kk = p[0]; sp = p[1]; tk = int(p[2]); tp = p[3]; mt = int(p[4]); st = int(p[5]); en = int(p[6]); ex = int(p[7]); evf = int(p[8]); sdf = p[9]
    r0 = 186
    for d in range(D):
        if np.isnan(adr[d]) or not _evok(ev[d], evf): continue
        cv = 0.0; cpv = 0.0; cpv2 = 0.0; trades = 0; busy_until = -1
        for i in range(r0, en):
            if np.isnan(C[d, i]): continue
            tp_ = (H[d, i] + L[d, i] + C[d, i]) / 3
            v = max(V[d, i], 1.0)
            cv += v; cpv += v * tp_; cpv2 += v * tp_ * tp_
            if i < st or i <= busy_until or trades >= mt: continue
            vw = cpv / cv; sd = np.sqrt(max(cpv2 / cv - vw * vw, 0.0))
            sd = max(sd, sdf * adr[d])
            z = (C[d, i] - vw) / sd
            if abs(z) < kk: continue
            side = -1 if z > 0 else 1
            est = O[d, i + 1]
            stop = est - side * sp * adr[d]
            if tk == 0: tgt = est + (vw - est) * tp
            else: tgt = est + side * tp * adr[d]
            if (tgt - est) * side <= 2 * tick: continue
            if sim(O, H, L, C, d, i + 1, side, stop, tgt, ex, tick, rec, n):
                busy_until = int(rec[n, 3]); n += 1; trades += 1
    return rec[:n]

@njit(cache=True)
def k_level(O, H, L, C, V, adr, pdh, pdl, pdc, ev, tick, p):
    """Break / sweep-and-reclaim of a reference range.  p:
    lvl (0 prior-day RTH H/L, 1 overnight 18:00-09:30 H/L, 2 Asia 18:00-03:00 H/L, 3 London 03:00-08:20 H/L),
    mode (0 break-follow, 1 sweep-reclaim fade), buf (x ADR), rb (bars allowed to reclaim), stop_mode (0 sweep extreme/opposite level, 1 stop_p x ADR),
    stop_p, tgt_kind, tgt_p, start_slot, end_slot, exit_slot, evf"""
    D = O.shape[0]; rec = np.zeros((D * 4, NF)); n = 0
    lvl = int(p[0]); mode = int(p[1]); buf = p[2]; rb = int(p[3]); sm = int(p[4]); sp = p[5]; tk = int(p[6]); tp = p[7]
    st = int(p[8]); en = int(p[9]); ex = int(p[10]); evf = int(p[11])
    for d in range(D):
        if np.isnan(adr[d]) or not _evok(ev[d], evf): continue
        if lvl == 0:
            hi = pdh[d]; lo = pdl[d]
        else:
            a, b = (0, 186) if lvl == 1 else ((0, 108) if lvl == 2 else (108, 172))
            hi = -1e18; lo = 1e18; cnt = 0
            for k in range(a, b):
                if not np.isnan(H[d, k]):
                    hi = max(hi, H[d, k]); lo = min(lo, L[d, k]); cnt += 1
            if cnt < (b - a) // 2: continue
        if np.isnan(hi) or np.isnan(lo) or hi <= lo: continue
        bf = buf * adr[d]
        for i in range(st, min(en, ex - 3)):
            if np.isnan(C[d, i]) or np.isnan(C[d, i - 1]): continue
            side = 0
            if mode == 0:
                if C[d, i] > hi + bf and C[d, i - 1] <= hi + bf: side = 1
                elif C[d, i] < lo - bf and C[d, i - 1] >= lo - bf: side = -1
                if side == 0: continue
                est = O[d, i + 1]
                stop = (lo if side > 0 else hi) if sm == 0 else est - side * sp * adr[d]
                risk = (est + side * tick - stop) * side
                tgt = _tgt(est + side * tick, side, risk, adr[d], tk, tp)
                if sim(O, H, L, C, d, i + 1, side, stop, tgt, ex, tick, rec, n): n += 1
                break
            else:
                # pierce from inside, then close back inside within rb bars
                if H[d, i] > hi + bf and C[d, i - 1] <= hi + bf: side = -1; ext = H[d, i]
                elif L[d, i] < lo - bf and C[d, i - 1] >= lo - bf: side = 1; ext = L[d, i]
                else: continue
                done = False
                for m in range(i, min(i + rb + 1, ex - 3)):
                    if np.isnan(C[d, m]): continue
                    ext = max(ext, H[d, m]) if side < 0 else min(ext, L[d, m])
                    back = (C[d, m] <= hi) if side < 0 else (C[d, m] >= lo)
                    if back:
                        est = O[d, m + 1]
                        stop = ext - side * tick if sm == 0 else est - side * sp * adr[d]
                        risk = (est + side * tick - stop) * side
                        tgt = _tgt(est + side * tick, side, risk, adr[d], tk, tp)
                        if sim(O, H, L, C, d, m + 1, side, stop, tgt, ex, tick, rec, n): n += 1
                        done = True
                        break
                if done: break
    return rec[:n]

@njit(cache=True)
def k_gap(O, H, L, C, V, adr, pdh, pdl, pdc, ev, tick, p):
    """RTH gap vs prior RTH close.  p: th (x ADR), mode (0 fade/fill, 1 go with gap), delay_bars, stop_p (x ADR), tgt_kind (0: fraction of the gap, 1 x ADR), tgt_p, exit_slot, evf"""
    D = O.shape[0]; rec = np.zeros((D * 4, NF)); n = 0
    th = p[0]; mode = int(p[1]); dl = int(p[2]); sp = p[3]; tk = int(p[4]); tp = p[5]; ex = int(p[6]); evf = int(p[7])
    s = 186
    for d in range(D):
        if np.isnan(adr[d]) or np.isnan(pdc[d]) or np.isnan(O[d, s]) or not _evok(ev[d], evf): continue
        gap = O[d, s] - pdc[d]
        if abs(gap) < th * adr[d]: continue
        side = -1 if gap > 0 else 1
        if mode == 1: side = -side
        i = s + dl
        est = O[d, i]
        stop = est - side * sp * adr[d]
        if tk == 0:
            tgt = est + side * abs(gap) * tp
        else:
            tgt = est + side * tp * adr[d]
        if (tgt - est) * side <= 2 * tick: continue
        if sim(O, H, L, C, d, i, side, stop, tgt, ex, tick, rec, n): n += 1
    return rec[:n]

@njit(cache=True)
def k_event(O, H, L, C, V, adr, pdh, pdl, pdc, ev, tick, p):
    """Macro release reaction.  p: evmask (1 CPI 08:30, 2 FOMC 14:00, 4 NFP 08:30; bitmask), n_bars of reaction, mode (0 follow, 1 fade),
    min_range (x ADR), stop_mode (0 reaction extreme, 1 stop_p x ADR), stop_p, tgt_kind, tgt_p, exit_slot"""
    D = O.shape[0]; rec = np.zeros((D * 4, NF)); n = 0
    em = int(p[0]); nb = int(p[1]); mode = int(p[2]); mr = p[3]; sm = int(p[4]); sp = p[5]; tk = int(p[6]); tp = p[7]; ex = int(p[8])
    for d in range(D):
        if np.isnan(adr[d]) or (ev[d] & em) == 0: continue
        if (ev[d] & em & 2) != 0: s = 240           # FOMC statement 14:00 ET
        else: s = 174                              # CPI / NFP 08:30 ET
        if np.isnan(O[d, s]) or np.isnan(C[d, s + nb - 1]): continue
        hi = -1e18; lo = 1e18
        for k in range(s, s + nb):
            hi = max(hi, H[d, k]); lo = min(lo, L[d, k])
        if hi - lo < mr * adr[d]: continue
        mv = C[d, s + nb - 1] - O[d, s]
        if mv == 0: continue
        side = 1 if mv > 0 else -1
        if mode == 1: side = -side
        i = s + nb
        est = O[d, i]
        if sm == 0: stop = (lo if side > 0 else hi) if mode == 0 else (hi + tick if side < 0 else lo - tick)
        else: stop = est - side * sp * adr[d]
        risk = (est + side * tick - stop) * side
        tgt = _tgt(est + side * tick, side, risk, adr[d], tk, tp)
        if sim(O, H, L, C, d, i, side, stop, tgt, ex, tick, rec, n): n += 1
    return rec[:n]

@njit(cache=True)
def k_donch(O, H, L, C, V, adr, pdh, pdl, pdc, ev, tick, p):
    """Intraday N-bar breakout momentum with VWAP filter.  p: n, stop_p (x ADR), tgt_kind, tgt_p, max_trades, start_slot, end_slot, exit_slot, evf, mode (0 follow, 1 fade)"""
    D = O.shape[0]; rec = np.zeros((D * 4, NF)); n = 0
    nn = int(p[0]); sp = p[1]; tk = int(p[2]); tp = p[3]; mt = int(p[4]); st = int(p[5]); en = int(p[6]); ex = int(p[7]); evf = int(p[8]); mode = int(p[9])
    for d in range(D):
        if np.isnan(adr[d]) or not _evok(ev[d], evf): continue
        cv = 0.0; cpv = 0.0; trades = 0; busy = -1
        for i in range(186, en):
            if np.isnan(C[d, i]): continue
            v = max(V[d, i], 1.0); cv += v; cpv += v * (H[d, i] + L[d, i] + C[d, i]) / 3
            if i < st or i <= busy or trades >= mt or i < nn + 1: continue
            hh = -1e18; ll = 1e18
            for k in range(i - nn, i):
                if not np.isnan(H[d, k]): hh = max(hh, H[d, k]); ll = min(ll, L[d, k])
            vw = cpv / cv; side = 0
            if C[d, i] > hh and C[d, i] > vw: side = 1
            elif C[d, i] < ll and C[d, i] < vw: side = -1
            if side == 0: continue
            if mode == 1: side = -side
            est = O[d, i + 1]; stop = est - side * sp * adr[d]
            risk = sp * adr[d] + tick
            tgt = _tgt(est + side * tick, side, risk, adr[d], tk, tp)
            if sim(O, H, L, C, d, i + 1, side, stop, tgt, ex, tick, rec, n):
                busy = int(rec[n, 3]); n += 1; trades += 1
    return rec[:n]

# ---------------------------------------------------------------------------------------------------------------- sizing / day aggregation
@njit(cache=True)
def comm(q):
    return (q // 10) * COMM_MINI + (q % 10) * COMM_MICRO

@njit(cache=True)
def aggregate(rec, D, pv, tick, sz, pcap, lcap, maxtr, demean):
    """Turn trade records into daily path stats.  sz>0: risk-based sizing in $ per trade (micros capped at 20, trade skipped if even 1 micro
    risks more than sz*1.5); sz<0: fixed |sz| micros.  pcap/lcap: stop trading for the day after realized P&L >= pcap or <= -lcap (0 = off).
    Returns arrays pnl, low, high, dd (per day) and ntr.  `demean` ($ per trade) is subtracted from every trade (zero-edge benchmark)."""
    pnl = np.zeros(D); low = np.zeros(D); high = np.zeros(D); dd = np.zeros(D); ntr = np.zeros(D)
    cur = -1; cum = 0.0; peak = 0.0; lw = 0.0; hg = 0.0; ddd = 0.0; cnt = 0
    N = rec.shape[0]
    for r in range(N):
        d = int(rec[r, 0])
        if d != cur:
            if cur >= 0:
                pnl[cur] = cum; low[cur] = lw; high[cur] = hg; dd[cur] = ddd; ntr[cur] = cnt
            cur = d; cum = 0.0; peak = 0.0; lw = 0.0; hg = 0.0; ddd = 0.0; cnt = 0
        if cnt >= maxtr: continue
        if pcap > 0 and cum >= pcap: continue
        if lcap > 0 and cum <= -lcap: continue
        per1 = rec[r, 6] * pv + tick * pv + COMM_MICRO
        if sz > 0:
            q = int(np.floor(sz / per1))
            if q > MAXQ: q = MAXQ
            if q < 1:
                if per1 <= sz * 1.5: q = 1
                else: continue
        else:
            q = int(-sz)
        cm = comm(q); slp = q * tick * pv
        t_pnl = q * rec[r, 7] * pv - cm - demean
        t_low = min(q * rec[r, 8] * pv - cm - demean, t_pnl)
        t_high = max(q * rec[r, 9] * pv - cm - demean, t_pnl)
        t_dd = q * rec[r, 10] * pv
        # daily caps applied INSIDE the trade (the loss cap is checked first = conservative when both are touched)
        if lcap > 0 and t_low <= -(lcap + cum) - slp:
            t_pnl = -(lcap + cum) - slp; t_low = t_pnl; t_high = max(0.0, min(t_high, t_pnl)); t_dd = max(t_dd, 0.0)
        elif pcap > 0 and t_high >= (pcap - cum) + slp:
            t_pnl = pcap - cum; t_high = t_pnl
        ddd = max(ddd, t_dd, peak - (cum + t_low))
        lw = min(lw, cum + t_low); hg = max(hg, cum + t_high)
        peak = max(peak, cum + t_high)
        cum += t_pnl; cnt += 1
        lw = min(lw, cum); peak = max(peak, cum); hg = max(hg, cum)
        ddd = max(ddd, peak - cum)
    if cur >= 0:
        pnl[cur] = cum; low[cur] = lw; high[cur] = hg; dd[cur] = ddd; ntr[cur] = cnt
    return pnl, low, high, dd, ntr

@njit(cache=True)
def aggregate_t(rec, D, pv, tick, sz, pcap, lcap, maxtr, demean):
    """Turn trade records into daily path stats.  sz>0: risk-based sizing in $ per trade (micros capped at 20, trade skipped if even 1 micro
    risks more than sz*1.5); sz<0: fixed |sz| micros.  pcap/lcap: stop trading for the day after realized P&L >= pcap or <= -lcap (0 = off).
    Returns arrays pnl, low, high, dd (per day) and ntr.  `demean` ($ per trade) is subtracted from every trade (zero-edge benchmark)."""
    tp = np.full((rec.shape[0], 3), np.nan)
    pnl = np.zeros(D); low = np.zeros(D); high = np.zeros(D); dd = np.zeros(D); ntr = np.zeros(D)
    cur = -1; cum = 0.0; peak = 0.0; lw = 0.0; hg = 0.0; ddd = 0.0; cnt = 0
    N = rec.shape[0]
    for r in range(N):
        d = int(rec[r, 0])
        if d != cur:
            if cur >= 0:
                pnl[cur] = cum; low[cur] = lw; high[cur] = hg; dd[cur] = ddd; ntr[cur] = cnt
            cur = d; cum = 0.0; peak = 0.0; lw = 0.0; hg = 0.0; ddd = 0.0; cnt = 0
        if cnt >= maxtr: continue
        if pcap > 0 and cum >= pcap: continue
        if lcap > 0 and cum <= -lcap: continue
        per1 = rec[r, 6] * pv + tick * pv + COMM_MICRO
        if sz > 0:
            q = int(np.floor(sz / per1))
            if q > MAXQ: q = MAXQ
            if q < 1:
                if per1 <= sz * 1.5: q = 1
                else: continue
        else:
            q = int(-sz)
        cm = comm(q); slp = q * tick * pv
        t_pnl = q * rec[r, 7] * pv - cm - demean
        t_low = min(q * rec[r, 8] * pv - cm - demean, t_pnl)
        t_high = max(q * rec[r, 9] * pv - cm - demean, t_pnl)
        t_dd = q * rec[r, 10] * pv
        # daily caps applied INSIDE the trade (the loss cap is checked first = conservative when both are touched)
        if lcap > 0 and t_low <= -(lcap + cum) - slp:
            t_pnl = -(lcap + cum) - slp; t_low = t_pnl; t_high = max(0.0, min(t_high, t_pnl)); t_dd = max(t_dd, 0.0)
        elif pcap > 0 and t_high >= (pcap - cum) + slp:
            t_pnl = pcap - cum; t_high = t_pnl
        ddd = max(ddd, t_dd, peak - (cum + t_low))
        lw = min(lw, cum + t_low); hg = max(hg, cum + t_high)
        peak = max(peak, cum + t_high)
        tp[r, 0] = t_pnl; tp[r, 1] = q; tp[r, 2] = cum + t_pnl
        cum += t_pnl; cnt += 1
        lw = min(lw, cum); peak = max(peak, cum); hg = max(hg, cum)
        ddd = max(ddd, peak - cum)
    if cur >= 0:
        pnl[cur] = cum; low[cur] = lw; high[cur] = hg; dd[cur] = ddd; ntr[cur] = cnt
    return tp

# ---------------------------------------------------------------------------------------------------------------- evaluation simulator
@njit(cache=True)
def prop_eval(pnl, low, high, dd, ntr, s_lo, s_hi, e_hi, max_days, mode, target=1250.0, mll=1000.0, lock=100.0, cons=0.40):
    """Rolling-start simulation of a Flex-25k-style prop-firm evaluation (defaults: target $1,250, $1,000 trailing drawdown, 40% consistency).  Start days s_lo..s_hi-1; paths may use days < e_hi.
    mode 0: EOD trailing MLL (floor = highest END-OF-DAY profit - 1000, locked at +100 once EOD profit >= 1100); breach if intraday equity touches the floor.
    mode 1: conservative -- floor trails the highest INTRADAY equity (equity dipping $1,000 below the high-water mark = fail).
    Pass when profit >= 1250 at the end of a day AND best single-day profit <= 40% of total profit.
    Returns outcome (1 pass, 0 fail, 2 still open after max_days or out of data), sessions elapsed, active trading days, final profit."""
    n = s_hi - s_lo
    out = np.zeros(n, np.int8); el = np.zeros(n, np.int32); act = np.zeros(n, np.int32); fin = np.zeros(n)
    for a in range(n):
        s = s_lo + a
        p = 0.0; hw = 0.0; best = 0.0; outc = 2; nact = 0; k = s
        while k < e_hi and k - s < max_days:
            if mode == 0:
                fl = min(hw - mll, lock)
                if p + low[k] <= fl:
                    outc = 0; break
            else:
                fl = min(hw - mll, lock)
                if p + low[k] <= fl or (hw - mll < lock and dd[k] >= mll):
                    outc = 0; break
            p += pnl[k]
            if ntr[k] > 0: nact += 1
            if pnl[k] > best: best = pnl[k]
            if mode == 0:
                hw = max(hw, p)
            else:
                hw = max(hw, p, p - pnl[k] + high[k])
            if p >= target and best <= cons * p:
                outc = 1; k += 1; break
            k += 1
        out[a] = outc; el[a] = k - s if outc != 0 else k - s + 1; act[a] = nact; fin[a] = p
        if outc == 2 and k >= e_hi: out[a] = 2
    return out, el, act, fin

@njit(cache=True)
def aggregate_port(rec, leg, szs, pv, tick, pcap, lcap, maxtr, maxq_total, D):
    """Several strategy legs on ONE account.  rec must be sorted by (day, entry slot).  Each leg sizes its trades from its own $ risk
    (szs[leg]); a trade is cut back (or skipped) so that open contracts never exceed maxq_total, and is skipped if an open position
    in the opposite direction exists (no hedging).  Daily caps / path logic as in aggregate()."""
    pnl = np.zeros(D); low = np.zeros(D); high = np.zeros(D); dd = np.zeros(D); ntr = np.zeros(D)
    cur = -1; cum = 0.0; peak = 0.0; lw = 0.0; hg = 0.0; ddd = 0.0; cnt = 0
    oj = np.zeros(32); oq = np.zeros(32); os_ = np.zeros(32); no = 0
    for r in range(rec.shape[0]):
        d = int(rec[r, 0])
        if d != cur:
            if cur >= 0:
                pnl[cur] = cum; low[cur] = lw; high[cur] = hg; dd[cur] = ddd; ntr[cur] = cnt
            cur = d; cum = 0.0; peak = 0.0; lw = 0.0; hg = 0.0; ddd = 0.0; cnt = 0; no = 0
        if cnt >= maxtr: continue
        if pcap > 0 and cum >= pcap: continue
        if lcap > 0 and cum <= -lcap: continue
        i_in = rec[r, 2]
        openq = 0.0; opp = False
        for k in range(no):
            if oj[k] > i_in:
                openq += oq[k]
                if os_[k] != rec[r, 1]: opp = True
        if opp: continue
        sz = szs[int(leg[r])]
        per1 = rec[r, 6] * pv + tick * pv + COMM_MICRO
        q = int(np.floor(sz / per1))
        if q > MAXQ: q = MAXQ
        if q < 1:
            if per1 <= sz * 1.5: q = 1
            else: continue
        room = int(maxq_total - openq)
        if q > room: q = room
        if q < 1: continue
        cm = comm(q); slp = q * tick * pv
        t_pnl = q * rec[r, 7] * pv - cm
        t_low = min(q * rec[r, 8] * pv - cm, t_pnl)
        t_high = max(q * rec[r, 9] * pv - cm, t_pnl)
        t_dd = q * rec[r, 10] * pv
        if lcap > 0 and t_low <= -(lcap + cum) - slp:
            t_pnl = -(lcap + cum) - slp; t_low = t_pnl; t_high = max(0.0, min(t_high, t_pnl))
        elif pcap > 0 and t_high >= (pcap - cum) + slp:
            t_pnl = pcap - cum; t_high = t_pnl
        # NOTE: an open overlapping position's floating P&L is not added to this trade's path (approximation; the daily-cap check uses realized P&L)
        ddd = max(ddd, t_dd, peak - (cum + t_low))
        lw = min(lw, cum + t_low); hg = max(hg, cum + t_high); peak = max(peak, cum + t_high)
        cum += t_pnl; cnt += 1
        lw = min(lw, cum); peak = max(peak, cum); hg = max(hg, cum); ddd = max(ddd, peak - cum)
        if no < 32:
            oj[no] = rec[r, 3]; oq[no] = q; os_[no] = rec[r, 1]; no += 1
    if cur >= 0:
        pnl[cur] = cum; low[cur] = lw; high[cur] = hg; dd[cur] = ddd; ntr[cur] = cnt
    return pnl, low, high, dd, ntr
