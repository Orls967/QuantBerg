"""Perbaikan bank_code 'Mandiri' -> profil kas yang benar, lalu refresh mart (alert AML bergantung pada profil ini).
Pakai dari root proyek: PYTHONPATH=. python scripts/repair_cash_profile.py"""
import json
import time
from qb.db import dw, run_sql_file

t0 = time.time()
q = "SELECT count(*) FROM edw.fact_cash_movement WHERE cash_profile_sk = -1"
with dw() as c:
    before = c.execute(q, {}).fetchone()[0]
    b = c.execute("INSERT INTO audit.etl_batch (dag_id, run_id, window_start, window_end) "
                  "VALUES ('repair', 'repair_cash_profile', '2020-12-01 00:00:00+07', now()) RETURNING batch_id",
                  {}).fetchone()[0]
print(f"batch {b}; cash_profile_sk = -1 sebelum: {before}")
with dw() as c:
    run_sql_file(c, "sql/etl/91_repair_cash_profile.sql")
with dw() as c:
    after = c.execute(q, {}).fetchone()[0]
print(f"cash_profile_sk = -1 sesudah: {after}")
with dw() as c:
    run_sql_file(c, "sql/etl/50_refresh_marts.sql", batch_id=b)
    c.execute("UPDATE audit.etl_batch SET status='SUCCESS', finished_at=now(), row_counts=%(rc)s WHERE batch_id=%(b)s",
              {"rc": json.dumps({"cash_profile_unknown_sebelum": before, "sesudah": after}), "b": b})
print(f"Selesai dalam {time.time() - t0:.0f} detik")
