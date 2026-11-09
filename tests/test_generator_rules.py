"""Aturan generator yang tidak butuh database."""
from qb.generator.customers import monthly_registrations, PROMO_IDX
from qb.generator.market import tick


def test_registrations_total_and_promo_spike():
    regs = monthly_registrations(1.0)
    assert len(regs) == 69
    assert 61_500 <= regs.sum() <= 62_000
    for p in PROMO_IDX:                       # bulan promo lebih tinggi dari bulan sebelumnya
        assert regs[p] > regs[p - 1]


def test_idx_tick_size():
    assert list(tick([199.4, 333.4, 1_234, 4_321, 9_876])) == [199, 334, 1_235, 4_320, 9_875]
