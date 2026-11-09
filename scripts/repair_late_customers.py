"""Perbaikan nasabah yang terlambat masuk DW. Jalankan SETELAH sql/oltp/90_stamp_opening_customers.sql dan
`run_etl.py --from 2020-12-01 --to 2020-12-02` (memuat dimensi nasabah yang tadinya hilang).
Langkah: (1) pasang customer_sk yang benar di fakta, (2) hitung ulang SEMUA snapshot bulanan berurutan,
(3) refresh mart. Dicatat sebagai satu batch di audit.etl_batch (dag_id = 'repair').
Pakai dari root proyek: PYTHONPATH=. python scripts/repair_late_customers.py"""
import json
import time
from datetime import date
from qb.db import dw, run_sql_file

t0 = time.time()
with dw() as c:
    before = {t: c.execute(f"SELECT count(*) FROM edw.{t} WHERE customer_sk = -1", {}).fetchone()[0]
              for t in ("fact_order", "fact_trade", "fact_cash_movement")}
    last_key = c.execute("SELECT max(trade_date_key) FROM edw.fact_trade", {}).fetchone()[0]
    b = c.execute("INSERT INTO audit.etl_batch (dag_id, run_id, window_start, window_end) "
                  "VALUES ('repair', 'repair_late_customers', '2020-12-01 00:00:00+07', now()) RETURNING batch_id",
                  {}).fetchone()[0]
print(f"batch {b}; customer_sk = -1 sebelum: {before}")

with dw() as c:
    run_sql_file(c, "sql/etl/90_repair_unknown_customers.sql")
with dw() as c:
    after = {t: c.execute(f"SELECT count(*) FROM edw.{t} WHERE customer_sk = -1", {}).fetchone()[0]
             for t in ("fact_order", "fact_trade", "fact_cash_movement")}
print(f"customer_sk = -1 sesudah: {after}")

m, end = date(2021, 1, 1), date(last_key // 10000, last_key // 100 % 100, 1)
while m <= end:
    with dw() as c:
        run_sql_file(c, "sql/etl/40_portfolio_month.sql", batch_id=b, month_start=m.isoformat())
    print(f"  snapshot {m:%Y-%m} selesai", flush=True)
    m = date(m.year + (m.month == 12), 1 if m.month == 12 else m.month + 1, 1)

with dw() as c:
    run_sql_file(c, "sql/etl/50_refresh_marts.sql", batch_id=b)
    c.execute("UPDATE audit.etl_batch SET status = 'SUCCESS', finished_at = now(), row_counts = %(rc)s "
              "WHERE batch_id = %(b)s", {"rc": json.dumps({"unknown_sebelum": before, "unknown_sesudah": after}), "b": b})
print(f"Selesai dalam {time.time() - t0:.0f} detik")
