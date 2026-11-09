"""Hapus baris NAB bertanggal >= tanggal tertentu dari semua file NAV (untuk mengulang simulasi dari tanggal itu).
Pakai: PYTHONPATH=. python scripts/fix_nav_after.py 2026-10-12
Hanya menyentuh baris data; header dan baris tanggal lebih awal tidak berubah."""
import sys
from datetime import datetime
from qb.extract.files import NAV_DIR, NAV_FORMATS

cut = datetime.strptime(sys.argv[1], "%Y-%m-%d").date()
total = 0
for mi, fmt in NAV_FORMATS.items():
    date_col = next(k for k, v in fmt["cols"].items() if v == "date")
    for f in sorted((NAV_DIR / mi).glob("*.csv")):
        lines = f.read_text(encoding="utf-8").splitlines()
        if not lines:
            continue
        i = lines[0].split(fmt["sep"]).index(date_col)
        keep, drop = [lines[0]], 0
        for ln in lines[1:]:
            if not ln.strip():
                continue
            if datetime.strptime(ln.split(fmt["sep"])[i], fmt["datefmt"]).date() >= cut:
                drop += 1
            else:
                keep.append(ln)
        if drop:
            f.write_text("\n".join(keep) + "\n", encoding="utf-8")
            print(f"{f.name}: {drop} baris dihapus")
            total += drop
print(f"Selesai: {total} baris NAB bertanggal >= {cut} dihapus")
