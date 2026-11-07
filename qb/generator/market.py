"""Harga saham, IHSG, dan NAB reksa dana yang dibaca dari data/raw/ untuk menggerakkan perilaku nasabah."""
import numpy as np
import pandas as pd
from qb.config import DATA_DIR
from qb.market.tickers import TICKERS, INDEX
from qb.generator.instruments import FUND_CODES

START, END = pd.Timestamp("2021-01-04"), pd.Timestamp("2026-09-30")
PRICES = DATA_DIR / "raw" / "prices"


def load_days():
    ih = pd.read_csv(PRICES / f"{INDEX.replace('^', 'IDX_')}.csv", parse_dates=["date"])
    d = pd.DatetimeIndex(sorted(ih["date"].unique()))
    return d[(d >= START) & (d <= END)]


def extended(days, extra=15):
    out, cur = list(days), days[-1]
    while len(out) < len(days) + extra:
        cur += pd.Timedelta(days=1)
        if cur.weekday() < 5:
            out.append(cur)
    return pd.DatetimeIndex(out)


def tick(p):
    """Pembulatan ke fraksi harga BEI."""
    p = np.asarray(p, dtype=float)
    t = np.where(p < 200, 1, np.where(p < 500, 2, np.where(p < 2000, 5, np.where(p < 5000, 10, 25))))
    return np.round(p / t) * t


class Market:
    def __init__(self, days):
        self.days = days
        self.ext = extended(days)
        full = pd.read_csv(PRICES / f"{INDEX.replace('^', 'IDX_')}.csv", parse_dates=["date"])
        cal = pd.DatetimeIndex(sorted(full["date"].unique()))
        cal = cal[cal <= END]

        def grid(col):
            cols = {}
            for t in TICKERS:
                df = pd.read_csv(PRICES / f"{t}.csv", parse_dates=["date"]).set_index("date")
                cols[t] = df[col]
            return pd.DataFrame(cols).reindex(cal).ffill().bfill()

        self.close = grid("close").loc[days].to_numpy()
        self.high = np.maximum(grid("high").loc[days].to_numpy(), self.close)
        self.low = np.minimum(grid("low").loc[days].to_numpy(), self.close)
        allc = grid("close").to_numpy()
        pos = cal.get_indexer(days)
        lag1, lag21 = allc[pos - 1], allc[pos - 21]
        self.ret20 = np.where(pos[:, None] >= 21, lag1 / lag21 - 1, 0.0)       # hanya info sampai kemarin
        ih = full.set_index("date")["close"].reindex(cal).ffill()
        ihs = ih.to_numpy()
        self.ihsg_ret1 = ihs[pos] / ihs[pos - 1] - 1
        self.ihsg_ret5 = ihs[pos] / ihs[pos - 5] - 1
        nav = pd.read_csv(DATA_DIR / "raw" / "nav_clean.csv", parse_dates=["date"])
        nav = nav.pivot(index="date", columns="code", values="nav")[FUND_CODES].reindex(days).ffill()
        self.nav = nav.to_numpy()
        # hari kejadian panic (rule 5): IHSG -3% sehari atau -5% dalam 5 hari bursa
        self.panic_event = (self.ihsg_ret1 <= -0.03) | (self.ihsg_ret5 <= -0.05)

    def date_str(self, di):
        return self.ext[di].strftime("%Y-%m-%d")
