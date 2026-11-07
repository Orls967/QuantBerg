"""Cek kelengkapan data harga hasil download_history.py.
Hasil: tabel di terminal dan docs/working/07_coverage.md (bukti kualitas sumber)."""
import pandas as pd
from qb.config import PROJECT_DIR, DATA_DIR
from qb.market.tickers import TICKERS, RESERVE, INDEX

PRICES = DATA_DIR / "raw" / "prices"
START, END = pd.Timestamp("2021-01-04"), pd.Timestamp("2026-09-30")
MIN_COVERAGE, SPIKE = 0.95, 0.35


def load(ticker):
    df = pd.read_csv(PRICES / f"{ticker.replace('^', 'IDX_')}.csv", parse_dates=["date"])
    return df.sort_values("date").reset_index(drop=True)


cal = load(INDEX)
cal = cal[(cal["date"] >= START) & (cal["date"] <= END)]["date"]
calendar = set(cal)

rows = []
for t in TICKERS + RESERVE:
    df = load(t)
    in_cal = df[df["date"].isin(calendar)]
    coverage = len(in_cal) / len(calendar)
    first = df["date"].min()
    bad_close = int((df["close"].isna() | (df["close"] <= 0)).sum())
    ret = df["close"].pct_change().abs()
    spikes = df.loc[ret > SPIKE, "date"].dt.strftime("%Y-%m-%d").tolist()
    ok = coverage >= MIN_COVERAGE and first <= START and bad_close == 0
    rows.append({
        "ticker": t, "grup": "cadangan" if t in RESERVE else "utama",
        "hari_ada": len(in_cal), "cakupan_%": round(coverage * 100, 1),
        "tanggal_pertama": first.strftime("%Y-%m-%d"), "close_bermasalah": bad_close,
        "lonjakan_>35%": ", ".join(spikes) if spikes else "-",
        "status": "LOLOS" if ok else "GANTI",
    })

res = pd.DataFrame(rows)
print(f"Hari bursa acuan (IHSG) {START.date()} s/d {END.date()}: {len(calendar)} hari\n")
print(res.to_string(index=False))

gagal = res[(res["grup"] == "utama") & (res["status"] != "LOLOS")]["ticker"].tolist()
lonjakan = res[res["lonjakan_>35%"] != "-"]["ticker"].tolist()
print("\nSaham utama yang harus diganti:", gagal if gagal else "tidak ada")
print("Saham dengan lonjakan harian >35% (cek manual):", lonjakan if lonjakan else "tidak ada")

out = PROJECT_DIR / "docs" / "working" / "07_coverage.md"
out.parent.mkdir(parents=True, exist_ok=True)
md = ["# Cek kelengkapan data harga (yfinance)\n",
      f"Acuan: {len(calendar)} hari bursa IHSG, {START.date()} s/d {END.date()}.",
      f"Ambang: cakupan >= {MIN_COVERAGE:.0%}, data mulai <= {START.date()}, tidak ada close kosong/<=0.\n",
      "| " + " | ".join(res.columns) + " |", "|" + "---|" * len(res.columns)]
md += ["| " + " | ".join(str(v) for v in r) + " |" for r in res.itertuples(index=False)]
out.write_text("\n".join(md) + "\n")
print(f"\nTersimpan: {out}")