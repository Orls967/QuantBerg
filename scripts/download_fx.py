import requests, pandas as pd
from qb.config import DATA_DIR

rows = []
for y in range(2020, 2027):
    start, end = (f"{y}-12-01" if y == 2020 else f"{y}-01-01"), (f"{y}-09-30" if y == 2026 else f"{y}-12-31")
    r = requests.get(f"https://api.frankfurter.dev/v1/{start}..{end}",
                     params={"base": "USD", "symbols": "IDR"}, timeout=30)
    r.raise_for_status()
    rows += [{"date": d, "currency": "USD", "idr_per_unit": v["IDR"]}
             for d, v in r.json()["rates"].items()]

(DATA_DIR / "raw" / "fx").mkdir(parents=True, exist_ok=True)
pd.DataFrame(rows).to_csv(DATA_DIR / "raw" / "fx" / "usd_idr.csv", index=False)