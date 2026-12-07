"""The evaluation simulator is the heart of the repo: these tests pin down each rule on tiny hand-made paths.

Rules modelled (Flex-25k-style defaults): profit target $1,250; trailing drawdown $1,000 measured from the highest end-of-day
balance and locked once profit reaches +$1,100 (floor stays at +$100); pass only if the best single day is <= 40% of total profit.
"""
import numpy as np
from propfirm_lab.fastpass import engine as E

H = 60


def run(pnl, low=None, high=None, dd=None, mode=0, s=(0, 1)):
    pnl = np.asarray(pnl, float); n = len(pnl)
    low = np.minimum(pnl, 0.0) if low is None else np.asarray(low, float)
    high = np.maximum(pnl, 0.0) if high is None else np.asarray(high, float)
    dd = np.zeros(n) if dd is None else np.asarray(dd, float)
    ntr = (np.abs(pnl) > 0).astype(float) + (low < 0)
    ntr = np.where(ntr > 0, 1.0, 0.0)
    o, el, act, fin = E.prop_eval(pnl, low, high, dd, ntr, s[0], s[1], n, H, mode)
    return int(o[0]), int(el[0]), float(fin[0])


def test_steady_profit_passes_on_day_three():
    out, days, final = run([500, 500, 500])
    assert (out, days) == (1, 3) and final == 1500


def test_no_pass_in_one_or_two_days_with_40pct_rule():
    # Even a huge first day cannot pass: best day / total = 100% > 40%. Two equal days = 50% > 40%.
    assert run([5000])[0] == 2
    assert run([2000, 2000])[0] == 2


def test_consistency_rule_boundary_is_inclusive():
    # 1500 + 1250 + 1000 = 3750 and the best day is exactly 40% of it -> passes on day 3, not before.
    assert run([1500, 1250, 1000])[:2] == (1, 3)
    # one cent short of the boundary keeps it open
    assert run([1500, 1250, 999.99])[0] == 2


def test_target_reached_but_consistency_blocks_then_more_days_fix_it():
    out, days, _ = run([1500, 0, 0, 0, 0])
    assert out == 2  # profit target met, still 'open'


def test_trailing_drawdown_floor_follows_end_of_day_high():
    # day 0 closes +600 -> floor = 600 - 1000 = -400. Day 1 dips to -401 => breach; -399 survives.
    assert run([600, 0], low=[0, -1001])[0] == 0
    assert run([600, 0], low=[0, -999])[0] == 2


def test_floor_locks_at_plus_100_once_profit_reaches_1100():
    # +1100 at the close -> floor stops trailing and sits at +100.
    assert run([1100, 0], low=[0, -1000])[0] == 0      # +100 touched -> fail
    assert run([1100, 0], low=[0, -999])[0] == 2       # +101 -> alive
    # and it does NOT keep trailing higher after the lock
    assert run([1100, 800, 0], low=[0, 0, -1799])[0] == 2    # 1900 - 1799 = 101 > 100
    assert run([1100, 800, 0], low=[0, 0, -1800])[0] == 0    # 1900 - 1800 = 100 -> breach (floor did not rise with profit)


def test_conservative_mode_trails_the_intraday_high_water_mark():
    # Flat close but an intraday spike to +800: conservative floor = 800 - 1000 = -200.
    pnl, low, high = [0, 0], [0, -201], [800, 0]
    assert run(pnl, low=low, high=high, mode=0)[0] == 2   # end-of-day rule: floor still -1000
    assert run(pnl, low=low, high=high, mode=1)[0] == 0   # intraday rule: breach


def test_attempt_that_never_resolves_is_open():
    assert run([10, -10, 10, -10])[0] == 2
