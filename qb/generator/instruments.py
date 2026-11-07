"""Data induk instrumen: 1 indeks, 30 saham, 12 reksa dana (kolom array 0..41 -> instrument_id = kolom + 2)."""
import numpy as np
import pandas as pd
from qb.market.tickers import TICKERS

SYMBOLS = [t.replace(".JK", "") for t in TICKERS]
N_STOCK = len(SYMBOLS)                     # 30
MIS = ["ARK", "BNT", "LTR"]
FTYPES = ["PU", "PT", "CP", "SH"]
FUND_CODES = [f"{m}-{t}" for m in MIS for t in FTYPES]
N_FUND = len(FUND_CODES)                   # 12
N_INST = N_STOCK + N_FUND                  # 42 kolom
FUND_RISK = {"PU": 1, "PT": 2, "CP": 3, "SH": 4}
FUND_RISK_COL = np.array([FUND_RISK[c.split("-")[1]] for c in FUND_CODES])
MI_NAME = {"ARK": "Arunika", "BNT": "Bentala", "LTR": "Lentera"}
TYPE_NAME = {"PU": ("Pasar Uang", "PASAR_UANG"), "PT": ("Pendapatan Tetap", "PENDAPATAN_TETAP"),
             "CP": ("Campuran", "CAMPURAN"), "SH": ("Saham", "SAHAM")}

META = {  # simbol: (nama, sektor, bobot dasar popularitas)
    "BBCA": ("Bank Central Asia Tbk", "Keuangan", 10), "BBRI": ("Bank Rakyat Indonesia Tbk", "Keuangan", 9),
    "BMRI": ("Bank Mandiri Tbk", "Keuangan", 7), "BBNI": ("Bank Negara Indonesia Tbk", "Keuangan", 5),
    "BRIS": ("Bank Syariah Indonesia Tbk", "Keuangan", 4), "ARTO": ("Bank Jago Tbk", "Keuangan", 4),
    "TLKM": ("Telkom Indonesia Tbk", "Telekomunikasi", 8), "ISAT": ("Indosat Ooredoo Hutchison Tbk", "Telekomunikasi", 3),
    "EXCL": ("XL Axiata Tbk", "Telekomunikasi", 3), "TOWR": ("Sarana Menara Nusantara Tbk", "Telekomunikasi", 3),
    "ASII": ("Astra International Tbk", "Industri", 7), "UNTR": ("United Tractors Tbk", "Industri", 4),
    "UNVR": ("Unilever Indonesia Tbk", "Barang Konsumsi", 4), "ICBP": ("Indofood CBP Sukses Makmur Tbk", "Barang Konsumsi", 4),
    "INDF": ("Indofood Sukses Makmur Tbk", "Barang Konsumsi", 4), "KLBF": ("Kalbe Farma Tbk", "Kesehatan", 4),
    "CPIN": ("Charoen Pokphand Indonesia Tbk", "Barang Konsumsi", 3), "AMRT": ("Sumber Alfaria Trijaya Tbk", "Ritel", 4),
    "ACES": ("Aspirasi Hidup Indonesia Tbk", "Ritel", 3), "ANTM": ("Aneka Tambang Tbk", "Pertambangan", 7),
    "INCO": ("Vale Indonesia Tbk", "Pertambangan", 3), "MDKA": ("Merdeka Copper Gold Tbk", "Pertambangan", 5),
    "PTBA": ("Bukit Asam Tbk", "Pertambangan", 4), "ITMG": ("Indo Tambangraya Megah Tbk", "Pertambangan", 3),
    "PGAS": ("Perusahaan Gas Negara Tbk", "Energi", 3), "MEDC": ("Medco Energi Internasional Tbk", "Energi", 3),
    "SMGR": ("Semen Indonesia Tbk", "Bahan Dasar", 3), "INKP": ("Indah Kiat Pulp & Paper Tbk", "Bahan Dasar", 3),
    "BRPT": ("Barito Pacific Tbk", "Bahan Dasar", 4), "JSMR": ("Jasa Marga Tbk", "Infrastruktur", 3),
}
BASE_WEIGHT = np.array([META.get(s, (s, "Lainnya", 3))[2] for s in SYMBOLS], dtype=float)
INITIAL_NON_LQ45 = {"ARTO", "EXCL", "ACES", "INCO", "ITMG", "BRPT"}   # fiktif
EFFECTIVE_0 = "2021-01-01 00:00:00+07"


def initial_lq45():
    return np.array([s not in INITIAL_NON_LQ45 for s in SYMBOLS])


def lq45_revisions(rng, days):
    """Jadwal fiktif: tiap Februari dan Agustus, 1-2 saham masuk/keluar LQ45.
    Return list (day_idx, kolom_saham, is_lq45_baru) dan flag LQ45 awal."""
    flag = initial_lq45().copy()
    out = []
    for y in range(2021, 2027):
        for mth in (2, 8):
            dt = pd.Timestamp(y, mth, 1)
            if dt > days[-1]:
                continue
            di = int(days.searchsorted(dt))
            changed = set()
            for _ in range(int(rng.integers(1, 3))):
                n_non = int((~flag).sum())
                go_out = True if n_non <= 4 else (False if n_non >= 9 else bool(rng.random() < 0.5))
                cand = [j for j in range(N_STOCK) if flag[j] == go_out and j not in changed]
                j = int(rng.choice(cand))
                flag[j] = not go_out
                changed.add(j)
                out.append((di, j, bool(flag[j])))
    return out, initial_lq45()


def instrument_rows(lq):
    """Baris ops.instruments + baris baseline ops.instrument_history."""
    rows, hist = [(1, "IHSG", "Indeks Harga Saham Gabungan", "INDEKS", None, None, None, None, None, None, None,
                   False, "1983-04-01", EFFECTIVE_0)], [(1, 1, None, None, None, EFFECTIVE_0)]
    for j, s in enumerate(SYMBOLS):
        name, sector, _ = META.get(s, (s, "Lainnya", 3))
        risk = 4 if lq[j] else 5
        rows.append((j + 2, s, name, "SAHAM", sector, None, None, risk, bool(lq[j]), "UTAMA", 100, True,
                     "2000-01-01", EFFECTIVE_0))
        hist.append((len(hist) + 1, j + 2, risk, bool(lq[j]), "UTAMA", EFFECTIVE_0))
    for k, code in enumerate(FUND_CODES):
        mi, t = code.split("-")
        tname, ftype = TYPE_NAME[t]
        rows.append((N_STOCK + k + 2, code, f"{MI_NAME[mi]} {tname}", "REKSA_DANA", None, ftype, mi,
                     FUND_RISK[t], None, None, None, True, "2020-12-01", EFFECTIVE_0))
        hist.append((len(hist) + 1, N_STOCK + k + 2, FUND_RISK[t], None, None, EFFECTIVE_0))
    return rows, hist


PROMOS = [
    ("PROMO2111", "Bebas Fee Beli November 2021", "FREE_FEE_BUY", "2021-11-01", "2021-11-30", 100),
    ("PROMO2307", "Bebas Fee Beli Juli 2023", "FREE_FEE_BUY", "2023-07-01", "2023-07-31", 100),
    ("PROMO2502", "Bebas Fee Beli Februari 2025", "FREE_FEE_BUY", "2025-02-01", "2025-02-28", 100),
]
PROMO_BY_MONTH = {"2021-11": "PROMO2111", "2023-07": "PROMO2307", "2025-02": "PROMO2502"}
