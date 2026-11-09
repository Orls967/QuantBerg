"""Rumus acuan quant. Angka 0,036023 sama dengan hasil SQL di tests/test_sql_pipeline.py (test_04)."""
import math
from qb.quant.reference import modified_dietz, compound, sharpe_annualized, volatility_annualized, drawdown_from_peak


def test_modified_dietz_matches_sql():
    assert round(modified_dietz(672_500, 2_860_000, 2_125_000), 6) == 0.036023


def test_modified_dietz_negative_and_tiny_portfolio():
    assert round(modified_dietz(1_000_000, 963_500, 0), 4) == -0.0365
    assert modified_dietz(50_000, 60_000, 0) is None            # di bawah Rp100 ribu diabaikan


def test_compound():
    assert math.isclose(compound([0.10, -0.10]), -0.01)


def test_sharpe_and_vol_need_12_months():
    r = [0.02, -0.01] * 6
    rf = [0.06 / 12] * 12
    assert sharpe_annualized(r[:11], rf[:11]) is None
    sd = math.sqrt(sum((x - 0.005) ** 2 for x in r) / 11)
    assert math.isclose(sharpe_annualized(r, rf), (0.005 - 0.005) / sd * math.sqrt(12), abs_tol=1e-12)
    assert math.isclose(volatility_annualized(r), sd * math.sqrt(12))


def test_drawdown():
    dd = drawdown_from_peak([0.10, -0.20, 0.05])
    assert dd[0] == 0
    assert math.isclose(dd[1], -0.20)
    assert math.isclose(dd[2], 1.1 * 0.8 * 1.05 / 1.1 - 1)
