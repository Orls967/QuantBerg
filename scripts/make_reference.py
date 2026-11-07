"""Membuat data/reference/master_reference.xlsx (3 sheet).
BI-Rate = suku bunga yang berlaku pada akhir bulan tsb (setelah RDG bulan itu).
Setelah dibuat, file boleh dibuka dan dikoreksi manual di Excel."""
from openpyxl import Workbook
from openpyxl.styles import Font
from qb.config import DATA_DIR

# (bulan mulai berlaku, BI-Rate %) -- hanya bulan yang berubah
CHANGES = [
    ("2020-12", 3.75), ("2021-02", 3.50),
    ("2022-08", 3.75), ("2022-09", 4.25), ("2022-10", 4.75), ("2022-11", 5.25), ("2022-12", 5.50),
    ("2023-01", 5.75), ("2023-10", 6.00),
    ("2024-04", 6.25), ("2024-09", 6.00),
    ("2025-01", 5.75), ("2025-05", 5.50), ("2025-07", 5.25), ("2025-08", 5.00), ("2025-09", 4.75),
    ("2026-05", 5.25), ("2026-06", 5.75),   # Mei: +50bps; Juni: +25bps (9 Jun) dan +25bps (18 Jun)
]
months = [f"{y}-{m:02d}" for y in range(2020, 2027) for m in range(1, 13)
          if "2020-12" <= f"{y}-{m:02d}" <= "2026-09"]
chg, rate, bi_rows = dict(CHANGES), None, []
for mth in months:
    rate = chg.get(mth, rate)
    bi_rows.append((mth, rate))

FEES = [
    ("2021-01-01", "2023-06-30", "SAHAM", "BUY",  "BROKER",  0.0015, 0),
    ("2021-01-01", "2023-06-30", "SAHAM", "SELL", "BROKER",  0.0015, 0),
    ("2023-07-01", "9999-12-31", "SAHAM", "BUY",  "BROKER",  0.0013, 0),
    ("2023-07-01", "9999-12-31", "SAHAM", "SELL", "BROKER",  0.0013, 0),
    ("2021-01-01", "9999-12-31", "SAHAM", "SELL", "TAX_PPH", 0.0010, 0),
    ("2021-01-01", "9999-12-31", "REKSA_DANA", "BUY",  "BROKER", 0, 0),
    ("2021-01-01", "9999-12-31", "REKSA_DANA", "SELL", "BROKER", 0, 0),
]
RISK = [("konservatif", 2), ("moderat", 4), ("agresif", 5)]

wb = Workbook()
for name, header, rows in [
    ("bi_rate", ["month", "bi_rate_pct"], bi_rows),
    ("fee_schedule", ["effective_from", "effective_to", "asset_class", "side", "fee_type", "rate", "min_fee_idr"], FEES),
    ("risk_profile_matrix", ["risk_profile", "max_risk_level"], RISK),
]:
    ws = wb.create_sheet(name)
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append(list(r))
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 18
del wb["Sheet"]
out = DATA_DIR / "reference" / "master_reference.xlsx"
out.parent.mkdir(parents=True, exist_ok=True)
wb.save(out)
print(f"Tersimpan: {out}  (bi_rate: {len(bi_rows)} bulan)")