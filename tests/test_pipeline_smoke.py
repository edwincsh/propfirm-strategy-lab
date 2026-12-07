"""End-to-end smoke test on a small synthetic sample (a few seconds after numba has compiled)."""
import os, subprocess, sys
from pathlib import Path
import pandas as pd

REPO = Path(__file__).resolve().parents[1]


def run(env, *args):
    r = subprocess.run([sys.executable, "-m", *args], cwd=REPO, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def test_sample_pipeline_runs(tmp_path):
    env = dict(os.environ, PFL_DATA_DIR=str(tmp_path / "data"), PFL_RESULTS_DIR=str(tmp_path / "results"))
    run(env, "propfirm_lab.sample_data", "--start", "2016", "--end", "2019")
    run(env, "propfirm_lab.fastpass.build_grid", "--symbols", "NQ")
    out = run(env, "propfirm_lab.fastpass.search", "--symbols", "NQ", "--stride", "40", "--workers", "2")
    assert "variants x symbols" in out
    df = pd.read_pickle(tmp_path / "data" / "work" / "results_stage1.pkl")
    assert len(df) > 0 and {"sym", "vi", "fam"} <= set(df.columns)
