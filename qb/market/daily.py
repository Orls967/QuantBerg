"""Data harian untuk DAG: harga (yfinance), kurs (Frankfurter), NAB reksa dana (simulasi).
Semua fungsi idempoten: menjalankan ulang tanggal yang sama menimpa/melewati, tidak menggandakan."""
import time
from datetime import date, timedelta
import numpy as np
import pandas as pd
from qb.config import DATA_DIR
from qb.extract import files
from qb.market.tickers import TICKERS, INDEX

PRICES_DAILY = DATA_DIR / "raw" / "prices" / "daily"
FX_DAILY = DATA_DIR / "raw" / "fx" / "daily"


def fetch_prices_for(d: str) -> int:
    """Unduh harga d-5 s.d. d (yfinance, end eksklusif) -> data/raw/prices/daily/<d>.csv. Hari libur = file hanya header."""
    import yfinance as yf
    d0 = date.fromisoformat(d)
    syms = [*TICKERS, INDEX]
    df = yf.download(syms, start=(d0 - timedelta(days=5)).isoformat(), end=(d0 + timedelta(days=1)).isoformat(),
                     auto_adjust=False, progress=False, group_by="ticker", threads=True)
    rows = []
    for t in syms:
        try:
            sub = df[t].dropna(subset=["Close"])
        except KeyError:
            continue
        for idx, r in sub.iterrows():
            rows.append({"symbol": files._symbol(t.replace("^", "IDX_")), "date": idx.strftime("%Y-%m-%d"),
                         "open": r["Open"], "high": r["High"], "low": r["Low"], "close": r["Close"],
                         "adj_close": r["Adj Close"], "volume": r["Volume"]})
    out = pd.DataFrame(rows, columns=["symbol", "date", "open", "high", "low", "close", "adj_close", "volume"])
    PRICES_DAILY.mkdir(parents=True, exist_ok=True)
    tmp = PRICES_DAILY / f".{d}.tmp"                       # tulis atomik: pembaca tidak pernah melihat file setengah jadi
    out.to_csv(tmp, index=False)
    tmp.replace(PRICES_DAILY / f"{d}.csv")
    print(f"harga {d}: {len(out)} baris, IHSG hari ini: {bool(((out.symbol == 'IHSG') & (out.date == d)).any())}")
    return len(out)


def fetch_fx_for(d: str) -> int:
    import requests
    d0 = date.fromisoformat(d)
    r = requests.get(f"https://api.frankfurter.dev/v1/{(d0 - timedelta(days=5)).isoformat()}..{d}",
                     params={"base": "USD", "symbols": "IDR"}, timeout=30)
    r.raise_for_status()
    rows = [{"date": k, "currency": "USD", "idr_per_unit": v["IDR"]} for k, v in r.json()["rates"].items()]
    FX_DAILY.mkdir(parents=True, exist_ok=True)
    FX_DAILY.mkdir(parents=True, exist_ok=True)
    tmp = FX_DAILY / f".{d}.tmp"
    pd.DataFrame(rows, columns=["date", "currency", "idr_per_unit"]).to_csv(tmp, index=False)
    tmp.replace(FX_DAILY / f"{d}.csv")
    return len(rows)


def _ihsg_closes() -> pd.Series:
    h = pd.read_csv(files.PRICES / "IDX_JKSE.csv", dtype=str)[["date", "close"]]
    frames = [h]
    for f in sorted(PRICES_DAILY.glob("*.csv")):
        x = pd.read_csv(f, dtype=str)
        frames.append(x[x["symbol"] == "IHSG"][["date", "close"]])
    s = pd.concat(frames).drop_duplicates("date", keep="last").sort_values("date")
    return pd.Series(s["close"].astype(float).values, index=s["date"].values)


def _wait_for_prices(d: str, timeout: int = 300):
    """append_nav butuh file harga hari d. Antar-task sudah diberi ketergantungan di DAG; ini pengaman kedua."""
    f = PRICES_DAILY / f"{d}.csv"
    t0 = time.time()
    while not f.exists():
        if time.time() - t0 > timeout:
            raise RuntimeError(f"{f.name} belum ada setelah {timeout} detik: jalankan fetch_prices dulu")
        time.sleep(3)


def append_nav(d: str) -> int:
    """SIMULASI: menambah NAB hari d ke file bulan berjalan tiap MI (dana pasar uang/pendapatan tetap dari BI-Rate,
    dana saham mengikuti IHSG). Dilewati jika d bukan hari bursa atau sudah ada."""
    _wait_for_prices(d)
    ih = _ihsg_closes()
    if d not in ih.index:
        print(f"{d} bukan hari bursa, NAB tidak ditambah")
        return 0
    nav = files.read_nav("2020-12-01", (date.fromisoformat(d) + timedelta(days=1)).isoformat())
    if (nav["date"] == d).any():
        print(f"NAB {d} sudah ada")
        return 0
    pos = list(ih.index).index(d)
    prev_td = str(ih.index[pos - 1])                      # hari bursa sebelumnya
    hist = nav[nav["date"] < d]
    last = hist.groupby("fund_code")["date"].max()
    if len(last) < 12 or (last != prev_td).any():
        raise RuntimeError(f"NAB hari bursa sebelumnya ({prev_td}) belum lengkap (terakhir: {last.min()}); "
                           f"jalankan tanggal berurutan")
    prev = hist.sort_values("date").groupby("fund_code").tail(1).set_index("fund_code")
    gap = (date.fromisoformat(d) - date.fromisoformat(prev_td)).days
    r_ihsg = ih.iloc[pos] / ih.iloc[pos - 1] - 1
    bi = files.read_reference()["ref_bi_rate"].set_index("month")["bi_rate_pct"].astype(float) / 100
    m = d[:7]
    rate = float(bi.get(m, bi.iloc[-1] if m > bi.index.max() else bi.loc[:m].iloc[-1]))
    if m not in bi.index:
        print(f"PERINGATAN: BI-Rate {m} belum diisi di Excel, memakai {rate:.4f} (bulan terakhir)")
    rng = np.random.default_rng(20261001 + date.fromisoformat(d).toordinal())
    adj = {"ARK": 0.0, "BNT": -0.0015, "LTR": 0.0010}
    n = 0
    for mi, fmt in files.NAV_FORMATS.items():
        sh = 0.9 * r_ihsg - 0.02 / 252 + rng.normal(0, 0.002)
        pt = (rate + 0.01 + adj[mi]) / 365 * gap + rng.normal(0, 0.0015)
        ret = {"PU": (rate - 0.0075 + adj[mi]) / 365 * gap, "PT": pt, "SH": sh, "CP": 0.5 * sh + 0.5 * pt}
        lines = []
        for typ, r in ret.items():
            code = f"{mi}-{typ}"
            nv = float(prev.loc[code, "nav"]) * (1 + r)
            aum = float(prev.loc[code, "aum"]) * (1 + r) * (1 + rng.normal(0.0008, 0.003))
            dt = pd.Timestamp(d).strftime(fmt["datefmt"])
            nav_s = f"{nv:.4f}".replace(".", fmt["decimal"])
            lines.append(fmt["sep"].join([dt, code, nav_s, str(int(round(aum)))]))
        path = files.NAV_DIR / mi / f"nav_{mi}_{d[:4]}{d[5:7]}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(fmt["sep"].join(fmt["cols"]) + "\n", encoding="utf-8")
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        n += len(lines)
    print(f"NAB {d}: {n} baris ditambahkan")
    return n
