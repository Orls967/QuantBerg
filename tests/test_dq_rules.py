"""Logika lulus/gagal cek DQ (tanpa database)."""
from qb.dq.checks import CHECKS, evaluate, passed


def test_limits():
    assert passed(0, 100, 0) and not passed(1, 100, 0)
    assert passed(5, 1000, 0.005) and not passed(6, 1000, 0.005)
    assert passed(999, 1000, None)
    assert passed(0, 0, 0.01)


def test_critical_failure_reported():
    res, crit = evaluate({"recon_orders": [(None, 1, 500)], "unknown_channel_share": [(None, 50, 1000)]})
    assert crit == ["recon_orders"]
    assert [r["passed"] for r in res] == [False, False]      # WARN gagal dicatat, tidak menghentikan run


def test_labels_and_unique_names():
    res, crit = evaluate({"quarantine_by_reason": [("INVALID_PRICE", 2, 2), ("FUTURE_TIMESTAMP", 1, 1)]})
    assert [r["check_name"] for r in res] == ["quarantine_by_reason.INVALID_PRICE",
                                              "quarantine_by_reason.FUTURE_TIMESTAMP"]
    assert not crit
    assert len({c.name for c in CHECKS}) == len(CHECKS) == 13
    assert all("%" not in c.sql.replace("%(", "") for c in CHECKS)   # aman untuk psycopg
