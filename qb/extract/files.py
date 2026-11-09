"""File -> stg. Python hanya membaca dan menormalkan format; tidak ada pembersihan bisnis (itu tugas SQL)."""
import pandas as pd
from qb.config import DATA_DIR
from qb.db import dw

PRICES = DATA_DIR / "raw" / "prices"
NAV_DIR = DATA_DIR / "raw" / "nav"
FX_FILE = DATA_DIR / "raw" / "fx" / "usd_idr.csv"
FX_DAILY = DATA_DIR / "raw" / "fx" / "daily"
REF_FILE = DATA_DIR / "reference" / "master_reference.xlsx"

NAV_FORMATS = {   # format tiap MI sesuai scripts/generate_nav.py
    "ARK": dict(sep=",", decimal=".", datefmt="%Y-%m-%d",
                cols={"tanggal": "date", "kode_reksa_dana": "fund_code", "nab_per_unit": "nav", "total_aum": "aum"}),
    "BNT": dict(sep=";", decimal=",", datefmt="%d/%m/%Y",
                cols={"tgl": "date", "kode": "fund_code", "nab": "nav", "aum_idr": "aum"}),
    "LTR": dict(sep=",", decimal=".", datefmt="%Y-%m-%d",
                cols={"date": "date", "fund_code": "fund_code", "nav": "nav", "aum": "aum"}),
}


def _symbol(stem: str) -> str:
    if stem == "IDX_JKSE":
        return "IHSG"
    return stem.replace(".JK", "")


def _copy(table: str, df: pd.DataFrame) -> int:
    df = df.astype(object).where(df.notna(), None)
    with dw() as conn:
        with conn.cursor() as cur:
            cur.execute(f"TRUNCATE stg.{table}", {})
            with cur.copy(f"COPY stg.{table} FROM STDIN") as cp:
                for row in df.itertuples(index=False, name=None):
                    cp.write_row(row)
        conn.commit()
    return len(df)


def read_prices(price_from, we) -> pd.DataFrame:
    frames = []
    for f in sorted(PRICES.glob("*.csv")):
        df = pd.read_csv(f, dtype=str)
        df["symbol"], df["source_file"] = _symbol(f.stem), f.name
        frames.append(df)
    for f in sorted((PRICES / "daily").glob("*.csv")):          # file harian dari DAG (symbol sudah dipetakan)
        df = pd.read_csv(f, dtype=str)
        df["source_file"] = f"daily/{f.name}"
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    df = df.drop_duplicates(["symbol", "date"], keep="last")    # file harian saling tumpang tindih (d-5..d)
    df = df[(df["date"] >= price_from[:10]) & (df["date"] < we[:10])]
    return df[["symbol", "date", "open", "high", "low", "close", "adj_close", "volume", "source_file"]]


def read_daily_prices(d) -> pd.DataFrame:
    """Harga satu tanggal dari file harian (kosong jika hari libur / belum diunduh)."""
    frames = [pd.read_csv(f, dtype=str) for f in sorted((PRICES / "daily").glob("*.csv"))]
    if not frames:
        return pd.DataFrame(columns=["symbol", "date", "open", "high", "low", "close", "adj_close", "volume"])
    df = pd.concat(frames).drop_duplicates(["symbol", "date"], keep="last")
    return df[df["date"] == str(d)]


def read_nav(price_from, we) -> pd.DataFrame:
    frames = []
    for mi, fmt in NAV_FORMATS.items():
        for f in sorted((NAV_DIR / mi).glob("*.csv")):
            df = pd.read_csv(f, sep=fmt["sep"], dtype=str)[list(fmt["cols"])].rename(columns=fmt["cols"])
            df["date"] = pd.to_datetime(df["date"], format=fmt["datefmt"]).dt.strftime("%Y-%m-%d")
            if fmt["decimal"] != ".":
                df["nav"] = df["nav"].str.replace(fmt["decimal"], ".", regex=False)
            df["source_file"] = f.name
            frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    df = df[(df["date"] >= price_from[:10]) & (df["date"] < we[:10])]
    return df[["fund_code", "date", "nav", "aum", "source_file"]]


def read_fx(price_from, we) -> pd.DataFrame:
    cols = ["date", "currency", "idr_per_unit"]
    frames = [pd.read_csv(FX_FILE, dtype=str)[cols]]
    frames += [pd.read_csv(f, dtype=str)[cols] for f in sorted(FX_DAILY.glob("*.csv"))]
    df = pd.concat(frames, ignore_index=True)
    df["date"] = df["date"].str[:10]
    df = df.drop_duplicates(["currency", "date"], keep="last")   # file harian tumpang tindih; juga cacat unduhan kurs
    return df[(df["date"] >= price_from[:10]) & (df["date"] < we[:10])]


def read_reference() -> dict:
    sheets = pd.read_excel(REF_FILE, sheet_name=None, dtype=str)
    bi = sheets["bi_rate"][["month", "bi_rate_pct"]].dropna().copy()
    bi["month"] = pd.to_datetime(bi["month"].str.strip().str[:10]).dt.strftime("%Y-%m")
    fee = sheets["fee_schedule"][["effective_from", "effective_to", "asset_class", "side", "fee_type",
                                  "rate", "min_fee_idr"]].dropna(how="all").copy()
    for c in ("effective_from", "effective_to"):
        fee[c] = fee[c].str[:10]
    risk = sheets["risk_profile_matrix"][["risk_profile", "max_risk_level"]].dropna()
    return {"ref_bi_rate": bi, "ref_fee_schedule": fee, "ref_risk_matrix": risk}


def load_prices(price_from, we): return _copy("prices", read_prices(price_from, we))
def load_nav(price_from, we):    return _copy("nav", read_nav(price_from, we))
def load_fx(price_from, we):     return _copy("fx", read_fx(price_from, we))


def load_reference() -> dict:
    return {t: _copy(t, df) for t, df in read_reference().items()}
