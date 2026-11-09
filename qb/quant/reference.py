"""Implementasi acuan rumus quant dalam Python murni. Tidak dipakai pipeline; gunanya memeriksa
hasil SQL di mart.portfolio_performance_customer dengan hitungan independen (lihat tests/test_quant_reference.py)."""
import math

MIN_BASE_IDR = 100_000      # portofolio dengan MV awal + 0,5 x CF di bawah ini diabaikan


def modified_dietz(mv_begin: float, mv_end: float, cash_flow: float) -> float | None:
    """Return bulanan dengan asumsi arus kas di tengah bulan. cash_flow = pembelian - penjualan."""
    base = mv_begin + 0.5 * cash_flow
    if base < MIN_BASE_IDR:
        return None
    return (mv_end - mv_begin - cash_flow) / base


def compound(returns: list[float]) -> float:
    """Return kumulatif: prod(1 + r) - 1."""
    return math.prod(1 + r for r in returns) - 1


def sharpe_annualized(returns: list[float], rf_monthly: list[float]) -> float | None:
    """Sharpe 12 bulan: rata-rata excess return / stdev sampel return x akar 12. Butuh tepat 12 bulan."""
    if len(returns) != 12 or len(rf_monthly) != 12:
        return None
    excess = [r - f for r, f in zip(returns, rf_monthly)]
    mean_r = sum(returns) / 12
    sd = math.sqrt(sum((r - mean_r) ** 2 for r in returns) / 11)
    if sd == 0:
        return None
    return (sum(excess) / 12) / sd * math.sqrt(12)


def volatility_annualized(returns: list[float]) -> float | None:
    if len(returns) != 12:
        return None
    m = sum(returns) / 12
    return math.sqrt(sum((r - m) ** 2 for r in returns) / 11) * math.sqrt(12)


def drawdown_from_peak(returns: list[float], window: int = 12) -> list[float]:
    """Untuk tiap bulan t: I_t / max(I_{t-11..t}) - 1, dengan I = indeks kumulatif (1 + r)."""
    idx, out, level = [], [], 1.0
    for r in returns:
        level *= 1 + r
        idx.append(level)
        out.append(level / max(idx[-window:]) - 1)
    return out
