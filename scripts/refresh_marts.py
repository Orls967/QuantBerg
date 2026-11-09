"""Jalankan ulang sql/etl/50_refresh_marts.sql (alert + refresh MV) tanpa ETL. Dicatat sebagai batch 'repair'.
Pakai: PYTHONPATH=. python scripts/refresh_marts.py"""
import time
from qb.db import dw, run_sql_file
t0 = time.time()
with dw() as c:
    b = c.execute("INSERT INTO audit.etl_batch (dag_id, run_id, window_start, window_end) "
                  "VALUES ('repair', 'refresh_marts', '2020-12-01 00:00:00+07', now()) RETURNING batch_id", {}).fetchone()[0]
with dw() as c:
    run_sql_file(c, "sql/etl/50_refresh_marts.sql", batch_id=b)
    c.execute("UPDATE audit.etl_batch SET status='SUCCESS', finished_at=now() WHERE batch_id=%(b)s", {"b": b})
print(f"batch {b} selesai dalam {time.time() - t0:.0f} detik")
