"""Risk-based position sizing, contract cap and commissions."""
import numpy as np
import pytest
from propfirm_lab.fastpass import engine as E

NQ_TICK, NQ_PV = 0.25, 2.0       # MNQ: $2 per point


def one_trade(risk_pts, pts, sz):
    rec = np.zeros((1, E.NF))
    rec[0, E.R_DAY] = 0; rec[0, E.R_RISK] = risk_pts; rec[0, E.R_PTS] = pts
    rec[0, E.R_LOW] = min(pts, 0); rec[0, E.R_HIGH] = max(pts, 0)
    return E.aggregate_t(rec, 1, NQ_PV, NQ_TICK, float(sz), 0.0, 0.0, 3, 0.0)[0]


def test_commission_schedule_minis_vs_micros():
    assert E.comm(1) == pytest.approx(1.30)
    assert E.comm(10) == pytest.approx(4.00)       # ten micros = one mini
    assert E.comm(13) == pytest.approx(4.00 + 3 * 1.30)


def test_contracts_are_capped_at_20_micros():
    pnl, qty, _ = one_trade(risk_pts=2.0, pts=1.0, sz=500)   # $500 / $5.80 per micro = 86 -> capped
    assert qty == 20
    assert pnl == pytest.approx(20 * 1.0 * NQ_PV - E.comm(20))


def test_risk_sizing_floors_to_whole_contracts():
    pnl, qty, _ = one_trade(risk_pts=2.0, pts=-2.0, sz=100)  # 100 / (4 + 0.5 + 1.3) = 17.2 -> 17
    assert qty == 17


def test_trade_too_wide_for_one_micro_is_skipped():
    res = one_trade(risk_pts=400.0, pts=1.0, sz=100)         # one micro would risk ~$800 > 1.5 x $100
    assert np.isnan(res[0])
