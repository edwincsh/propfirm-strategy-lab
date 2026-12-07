import numpy as np
import pandas as pd
from propfirm_lab.fastpass.variants import gen
from propfirm_lab.fastpass.build_grid import read_dates
from propfirm_lab.paths import EVENTS_DIR
from propfirm_lab.sample_data import make_symbol


def test_candidate_count_and_families():
    v = gen()
    assert len(v) == 1608                      # x 2 instruments = 3,216 candidates
    fams = {x["fam"] for x in v}
    assert len(fams) == 25 and {"drive", "donch", "evt_cpi_nfp_fade", "orb_follow"} <= fams


def test_event_calendars_ship_with_the_repo():
    cpi, nfp = read_dates(EVENTS_DIR / "cpi_alfred.txt"), read_dates(EVENTS_DIR / "nfp_alfred.txt")
    assert len(cpi) > 150 and len(nfp) > 150
    assert "2022-06-10" in cpi and "2022-07-08" in nfp      # 2022-06 CPI and 2022-07 jobs report days


def test_synthetic_sample_has_the_expected_shape():
    df = make_symbol("NQ", 2016, 2016, seed=1)
    assert df.index.tz is not None and str(df.index.tz) == "America/New_York"
    assert not df.index.duplicated().any()
    assert (df.index.weekday != 5).all()                                    # no Saturday bars
    assert ((df.index.hour != 17)).all()                                    # daily 17:00-18:00 break
    assert ((df.high >= df[["open", "close"]].max(axis=1)) & (df.low <= df[["open", "close"]].min(axis=1))).all()
    assert np.allclose(df.close / 0.25, np.round(df.close / 0.25))          # prices sit on the 0.25 tick grid
