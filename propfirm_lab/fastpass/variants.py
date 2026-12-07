"""Candidate generator. Every variant = (family, kernel name, parameter vector, label). Slots: see engine.S"""
import itertools, numpy as np
from .engine import S

LONDON, COMEX, RTH = S(180), S(500), S(570)          # 108, 172, 186
EXIT = {LONDON: S(570), COMEX: S(810), RTH: S(955)}   # 09:30, 13:30, 15:55

def gen():
    V = []
    def add(fam, kern, p, **kw): V.append(dict(fam=fam, kern=kern, p=[float(x) for x in p], **kw))
    # ---- 1. ORB follow / fade (3 session opens x 4 OR lengths)
    for s0, on, (sm, sp), (tk, tp) in itertools.product((LONDON, COMEX, RTH), (1, 3, 6, 12), ((0, 0), (1, 0), (2, .15), (2, .3)),
                                                        [(0, .5), (0, 1), (0, 2), (0, 3), (1, .1), (1, .25), (2, 0)]):
        add("orb_follow", "k_orb", [s0, on, sm, sp, tk, tp, 24, EXIT[s0], 0, 0])
    for s0, on, (tk, tp) in itertools.product((LONDON, COMEX, RTH), (1, 3, 6, 12), [(0, .5), (0, 1), (0, 2), (1, .15), (1, .3), (3, 0)]):
        add("orb_fade", "k_orb", [s0, on, 0, 0, tk, tp, 24, EXIT[s0], 1, 0])
    # ---- 2. opening drive / fade
    for s0, nb, th, mode, sp, (tk, tp) in itertools.product((LONDON, COMEX, RTH), (1, 3, 6, 12), (.15, .3), (0, 1), (.15, .3),
                                                            [(0, .5), (0, 1), (0, 2), (2, 0)]):
        add("drive" if mode == 0 else "drive_fade", "k_drive", [s0, nb, th, mode, sp, tk, tp, EXIT[s0], 0])
    # ---- 3. RTH VWAP reversion
    for k, sp, (tk, tp), mt in itertools.product((1.5, 2, 2.5, 3), (.15, .3, .5), [(0, .5), (0, 1), (1, .1), (1, .2)], (1, 3)):
        add("vwap_mr", "k_vwap", [k, sp, tk, tp, mt, S(600), S(900), S(955), 0, 0.03])
    # ---- 4. reference-level break / sweep-reclaim  (PDH/PDL, overnight, Asia, London)
    win = {0: (187, 240, 263), 1: (187, 240, 263), 2: (108, 132, 186), 3: (172, 216, 263)}
    names = {0: "pdhl", 1: "on", 2: "asia", 3: "london"}
    for lvl, buf, (sm, sp), (tk, tp) in itertools.product(range(4), (0, .05), ((0, 0), (1, .15), (1, .3)), [(0, .5), (0, 1), (0, 2), (1, .15), (2, 0)]):
        a, b, c = win[lvl]
        add(f"{names[lvl]}_break", "k_level", [lvl, 0, buf, 0, sm, sp, tk, tp, a, b, c, 0])
    for lvl, buf, rb, (sm, sp), (tk, tp) in itertools.product(range(4), (0, .05), (1, 3), ((0, 0), (1, .15), (1, .3)), [(0, .5), (0, 1), (0, 2), (1, .15), (2, 0)]):
        a, b, c = win[lvl]
        add(f"{names[lvl]}_sweep", "k_level", [lvl, 1, buf, rb, sm, sp, tk, tp, a, b, c, 0])
    # ---- 5. RTH gap
    for th, mode, dl, sp, (tk, tp) in itertools.product((.1, .2, .35), (0, 1), (0, 1), (.2, .4), [(0, .5), (0, 1), (1, .15)]):
        add("gap_fade" if mode == 0 else "gap_go", "k_gap", [th, mode, dl, sp, tk, tp, S(955), 0])
    # ---- 6. macro release reaction (CPI, FOMC, NFP, CPI+NFP)
    for em, nb, mode, (sm, sp), (tk, tp) in itertools.product((1, 2, 4, 5), (1, 2), (0, 1), ((0, 0), (1, .2), (1, .4)), [(0, 1), (0, 2), (1, .3), (2, 0)]):
        nm = {1: "cpi", 2: "fomc", 4: "nfp", 5: "cpi_nfp"}[em]
        add(f"evt_{nm}_{'follow' if mode == 0 else 'fade'}", "k_event", [em, nb, mode, 0.0, sm, sp, tk, tp, S(955)])
    # ---- 7. intraday N-bar breakout momentum / fade
    for n, sp, (tk, tp), mt, mode in itertools.product((12, 24, 48), (.15, .3), [(0, 1), (0, 2), (2, 0), (1, .2)], (1, 2), (0, 1)):
        add("donch" if mode == 0 else "donch_fade", "k_donch", [n, sp, tk, tp, mt, S(600), S(900), S(955), 0, mode])
    return V

if __name__ == "__main__":
    v = gen(); print(len(v))
    import collections; print(collections.Counter(x['fam'] for x in v))
