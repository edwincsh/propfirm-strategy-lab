"""Fill-model conventions of the fast-pass engine, checked on a hand-made 5-minute grid."""
import numpy as np
import pytest
from propfirm_lab.fastpass import engine as E

TICK = 0.25
I = 110  # entry slot


def grid():
    O = np.full((1, E.NB), np.nan); Hh = O.copy(); L = O.copy(); C = O.copy()
    for k in range(100, 140):
        O[0, k] = Hh[0, k] = L[0, k] = C[0, k] = 100.0
    return O, Hh, L, C


def trade(O, Hh, L, C, side=1, stop=99.0, target=np.nan, exit_i=130):
    rec = np.zeros((4, E.NF))
    ok = E.sim(O, Hh, L, C, 0, I, side, stop, target, exit_i, TICK, rec, 0)
    return ok, rec[0]


def test_entry_is_next_open_plus_one_tick_adverse():
    ok, r = trade(*grid())
    assert ok and r[E.R_ENTRY] == 100.25
    ok, r = trade(*grid(), side=-1, stop=101.0)
    assert ok and r[E.R_ENTRY] == 99.75


def test_stop_fills_at_stop_minus_a_tick():
    O, Hh, L, C = grid(); L[0, 115] = 98.0
    ok, r = trade(O, Hh, L, C)
    assert r[E.R_WHY] == 0 and r[E.R_EXIT] == 98.75 and r[E.R_PTS] == pytest.approx(-1.5)


def test_gap_through_the_stop_fills_at_the_gap_open():
    O, Hh, L, C = grid(); O[0, 115] = 98.5; L[0, 115] = 98.0
    ok, r = trade(O, Hh, L, C)
    assert r[E.R_EXIT] == 98.25     # gap open 98.5 minus one tick, not the stop price


def test_limit_target_needs_price_to_trade_one_tick_through():
    O, Hh, L, C = grid(); Hh[0, 115] = 101.0              # touches the 101 target exactly: NOT filled
    ok, r = trade(O, Hh, L, C, target=101.0)
    assert r[E.R_WHY] == 2                                  # falls through to the time exit
    O, Hh, L, C = grid(); Hh[0, 115] = 101.25             # trades one tick through: filled at the limit
    ok, r = trade(O, Hh, L, C, target=101.0)
    assert r[E.R_WHY] == 1 and r[E.R_EXIT] == 101.0 and r[E.R_PTS] == pytest.approx(0.75)


def test_stop_wins_when_one_bar_touches_both():
    O, Hh, L, C = grid(); Hh[0, 115] = 102.0; L[0, 115] = 98.0
    ok, r = trade(O, Hh, L, C, target=101.0)
    assert r[E.R_WHY] == 0


def test_time_exit_at_next_open_minus_a_tick_and_degenerate_risk_is_rejected():
    ok, r = trade(*grid())
    assert r[E.R_WHY] == 2 and r[E.R_EXIT] == 99.75
    ok, _ = trade(*grid(), stop=100.0)                      # stop at the entry => no trade
    assert not ok
