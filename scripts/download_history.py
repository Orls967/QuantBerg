import json, time
from datetime import datetime
import yfinance as yf
from qb.config import DATA_DIR
from qb.market.tickers import TICKERS, RESERVE, INDEX

OUT = DATA_DIR / "raw" / "prices"
OUT.mkdir(parents=True, exist_ok=True)

for t in TICKERS + RESERVE + [INDEX]:
    path = OUT / f"{t.replace('^', 'IDX_')}.csv"
    if path.exists():
        continue                       # riwayat tidak pernah diunduh ulang
    for attempt in range(4):
        try:
            df = yf.Ticker(t).history(start="2020-12-01", end="2026-10-01",
                                      auto_adjust=False, actions=True)
            break
        except Exception as e:         # rate limit / jaringan
            time.sleep(10 * (attempt + 1))
    else:
        raise RuntimeError(f"gagal unduh {t}")
    df.index = df.index.tz_localize(None).date
    df = df.rename(columns=str.lower).rename(columns={"adj close": "adj_close", "stock splits": "stock_splits"})
    df.index.name = "date"
    df["ticker"] = t
    df.to_csv(path)
    time.sleep(2)                      # sopan terhadap server

(OUT / "manifest.json").write_text(json.dumps({
    "source": "yfinance", "version": yf.__version__,
    "downloaded_at": datetime.now().isoformat(), "end_exclusive": "2026-10-01"}, indent=2))