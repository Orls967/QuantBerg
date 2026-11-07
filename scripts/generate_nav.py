"""Membuat file NAV 12 reksa dana fiktif (3 MI x 4 jenis) dari harga saham asli dan BI-Rate.
Output: data/raw/nav/<MI>/nav_<MI>_<YYYYMM>.csv (207 file) dan kunci jawaban
masalah data di docs/working/06_planted_issues.md."""
import numpy as np
import pandas as pd
from qb.config import DATA_DIR, PROJECT_DIR
from qb.market.tickers import TICKERS, INDEX

SEED = 20260101
START, END = pd.Timestamp("2021-01-04"), pd.Timestamp("2026-09-30")
PRICES = DATA_DIR / "raw" / "prices"
OUT = DATA_DIR / "raw" / "nav"
rng = np.random.default_rng(SEED)

# ---- parameter per MI (selisih biaya dan skala dana dibuat beda supaya NAV tiap MI tidak identik)
MIS = {
    "ARK": {"fee_adj": 0.0000, "scale": 1.0},
    "BNT": {"fee_adj": -0.0015, "scale": 0.7},
    "LTR": {"fee_adj": 0.0010, "scale": 0.5},
}
TYPES = ["PU", "PT", "CP", "SH"]
AUM_BASE = {"PU": 800e9, "PT": 500e9, "CP": 300e9, "SH": 600e9}   # rupiah, sebelum skala MI

# ---- kalender hari bursa, BI-Rate, return saham
def read_close(name, col):
    df = pd.read_csv(PRICES / f"{name}.csv", parse_dates=["date"])
    return df.set_index("date")[col]

ihsg = read_close(INDEX.replace("^", "IDX_"), "close")
full_cal = ihsg.index[ihsg.index <= END]
days = full_cal[full_cal >= START]

bi = pd.read_excel(DATA_DIR / "reference" / "master_reference.xlsx", sheet_name="bi_rate",
                   dtype={"month": str}).set_index("month")["bi_rate_pct"] / 100

adj = pd.DataFrame({t: read_close(t, "adj_close") for t in TICKERS}).reindex(full_cal).ffill()
stock_ret = adj.pct_change().fillna(0.0).loc[days]

month = days.strftime("%Y-%m")
bi_day = pd.Series(bi.reindex(month).values, index=days)
prev_month = pd.Series(month, index=days).shift(1)
first_of_month = pd.Series(month, index=days) != prev_month
d_bi = pd.Series(0.0, index=days)
for dt in days[1:]:
    if first_of_month[dt]:
        d_bi[dt] = bi[month[days.get_loc(dt)]] - bi[prev_month[dt]]
cal_gap = pd.Series(days, index=days).diff().dt.days.fillna(0).astype(int)   # hari kalender sejak hari bursa sebelumnya

# ---- return harian per MI
def make_mi(mi):
    p = MIS[mi]
    picks = sorted(rng.choice(len(TICKERS), 10, replace=False))
    w = rng.dirichlet(np.ones(10) * 4)
    sh = stock_ret.iloc[:, picks].values @ w - 0.02 / 252 + rng.normal(0, 0.002, len(days))
    pt = ((bi_day + 0.01 + p["fee_adj"]) / 365 * cal_gap - 5 * d_bi).values + rng.normal(0, 0.0015, len(days))
    pu = ((bi_day - 0.0075 + p["fee_adj"]) / 365 * cal_gap).values
    cp = 0.5 * sh + 0.5 * pt
    ret = {"PU": pu, "PT": pt, "CP": cp, "SH": sh}
    rows = []
    for typ in TYPES:
        r = ret[typ].copy()
        r[0] = 0.0                                   # 4 Jan 2021 = hari dasar (NAB 1.000)
        nav = 1000 * np.cumprod(1 + r)
        flow = rng.normal(0.0008, 0.003, len(days))
        aum = AUM_BASE[typ] * p["scale"] * np.cumprod((1 + r) * (1 + flow))
        rows.append(pd.DataFrame({"date": days, "code": f"{mi}-{typ}", "nav": nav, "aum": aum.round(0)}))
    return pd.concat(rows).sort_values(["date", "code"]).reset_index(drop=True), picks

data, picks = {}, {}
for mi in MIS:
    data[mi], picks[mi] = make_mi(mi)

# ---- cek korelasi ARK-SH dengan IHSG pada data bersih
sh = data["ARK"].query("code == 'ARK-SH'").set_index("date")["nav"].pct_change()
corr = sh.corr(ihsg.pct_change().reindex(sh.index))

# ---- simpan NAB bersih (sebelum masalah ditanam); dipakai generator OLTP untuk harga eksekusi reksa dana
pd.concat(data.values())[["date", "code", "nav", "aum"]].sort_values(["date", "code"]).to_csv(
    DATA_DIR / "raw" / "nav_clean.csv", index=False)

# ---- masalah data yang sengaja ditanam (posisi tetap, bukan acak, supaya kunci jawaban pasti)
def nth_day(mi, ym, n):
    d = data[mi][data[mi]["date"].dt.strftime("%Y-%m") == ym]["date"].drop_duplicates().sort_values()
    return d.iloc[n - 1]

issues = []
d1 = nth_day("BNT", "2022-03", 8)                                   # 1) baris duplikat
row = data["BNT"].query("date == @d1 and code == 'BNT-SH'")
data["BNT"] = pd.concat([data["BNT"], row]).sort_values(["date", "code"], kind="stable").reset_index(drop=True)
issues.append(("Baris duplikat", f"nav_BNT_202203.csv", f"BNT-SH, {d1.date()}", "baris yang sama muncul 2 kali"))

d2 = nth_day("LTR", "2023-11", 10)                                  # 2) NAV negatif
m = (data["LTR"]["date"] == d2) & (data["LTR"]["code"] == "LTR-CP")
orig = data["LTR"].loc[m, "nav"].iloc[0]
data["LTR"].loc[m, "nav"] = -orig
issues.append(("NAB negatif", "nav_LTR_202311.csv", f"LTR-CP, {d2.date()}", f"nav = {-orig:.4f} (seharusnya {orig:.4f})"))

d3 = nth_day("ARK", "2024-05", 12)                                  # 3) satu hari hilang
data["ARK"] = data["ARK"][data["ARK"]["date"] != d3].reset_index(drop=True)
issues.append(("Hari hilang", "nav_ARK_202405.csv", f"semua dana ARK, {d3.date()}", "4 baris (satu hari bursa) tidak ada di file"))

d4 = nth_day("ARK", "2023-02", 10)                                  # 4) lonjakan NAB pasar uang
m = (data["ARK"]["date"] == d4) & (data["ARK"]["code"] == "ARK-PU")
orig = data["ARK"].loc[m, "nav"].iloc[0]
data["ARK"].loc[m, "nav"] = orig * 1.4
issues.append(("Lonjakan +40% di pasar uang", "nav_ARK_202302.csv", f"ARK-PU, {d4.date()}",
               f"nav {orig:.4f} -> {orig * 1.4:.4f} hanya pada hari itu"))

# ---- tulis file, tiap MI dengan format berbeda
def fmt_ark(df):
    o = pd.DataFrame({"tanggal": df["date"].dt.strftime("%Y-%m-%d"), "kode_reksa_dana": df["code"],
                      "nab_per_unit": df["nav"].map("{:.4f}".format), "total_aum": df["aum"].astype("int64")})
    return o.to_csv(index=False)

def fmt_bnt(df):
    o = pd.DataFrame({"tgl": df["date"].dt.strftime("%d/%m/%Y"), "kode": df["code"],
                      "nab": df["nav"].map("{:.4f}".format).str.replace(".", ",", regex=False),
                      "aum_idr": df["aum"].astype("int64")})
    return o.to_csv(index=False, sep=";")

def fmt_ltr(df):
    o = pd.DataFrame({"date": df["date"].dt.strftime("%Y-%m-%d"), "fund_code": df["code"],
                      "nav": df["nav"].map("{:.4f}".format), "aum": df["aum"].astype("int64")})
    return o.to_csv(index=False)

WRITERS = {"ARK": fmt_ark, "BNT": fmt_bnt, "LTR": fmt_ltr}
n_files = 0
for mi, df in data.items():
    (OUT / mi).mkdir(parents=True, exist_ok=True)
    for ym, part in df.groupby(df["date"].dt.strftime("%Y%m")):
        (OUT / mi / f"nav_{mi}_{ym}.csv").write_text(WRITERS[mi](part), encoding="utf-8")
        n_files += 1

# ---- kunci jawaban
key = PROJECT_DIR / "docs" / "working" / "06_planted_issues.md"
key.parent.mkdir(parents=True, exist_ok=True)
lines = ["# Kunci jawaban masalah data yang sengaja ditanam", "", "## NAV reksa dana (generate_nav.py, seed 20260101)", "",
         "| # | Masalah | File | Dana dan tanggal | Detail |", "|---|---|---|---|---|"]
lines += [f"| {i} | {a} | {b} | {c} | {d} |" for i, (a, b, c, d) in enumerate(issues, 1)]
lines += ["", "Saham penyusun dana SH (10 per MI, bobot acak Dirichlet):"]
lines += [f"- {mi}-SH: {', '.join(TICKERS[i] for i in picks[mi])}" for mi in MIS]
key.write_text("\n".join(lines) + "\n", encoding="utf-8")

print(f"File NAV: {n_files} (target 207)")
print(f"Hari bursa: {len(days)}; baris per MI: " + ", ".join(f"{mi}={len(df)}" for mi, df in data.items()))
print(f"Korelasi return harian ARK-SH vs IHSG: {corr:.2f}")
for mi in MIS:
    last = data[mi][data[mi]["date"] == days[-1]].set_index("code")["nav"]
    print(mi, "NAB akhir:", ", ".join(f"{c.split('-')[1]}={v:,.1f}" for c, v in last.items()))
print(f"Kunci jawaban: {key}")
