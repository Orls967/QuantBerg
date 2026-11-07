"""Jalankan ETL untuk satu jendela tanggal [from, to).
Initial load penuh : PYTHONPATH=. python scripts/run_etl.py
Per tahun (hemat RAM): --from 2020-12-01 --to 2022-01-01, lalu --from 2022-01-01 --to 2023-01-01, dst.
Satu hari D        : --from D --to D+1"""
import argparse
from datetime import date
from qb.etl.pipeline import run

ap = argparse.ArgumentParser()
ap.add_argument("--from", dest="ws", type=date.fromisoformat, default=date(2020, 12, 1))
ap.add_argument("--to", dest="we", type=date.fromisoformat, default=date(2026, 10, 1))
ap.add_argument("--dag-id", default="manual")
a = ap.parse_args()
run(a.ws, a.we, dag_id=a.dag_id)
