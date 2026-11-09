"""DAG initial load: seluruh riwayat 2020-12-01 s.d. 2026-10-01 dari OLTP dan file ke DW. Jalankan manual sekali.
Riwayat OLTP diisi oleh scripts/generate_history.py (Fase 3), bukan oleh DAG ini."""
from datetime import datetime
import pendulum
from airflow.sdk import dag, task, get_current_context

WIB = pendulum.timezone("Asia/Jakarta")


@dag(dag_id="qb_initial_load", schedule=None, start_date=datetime(2026, 10, 1, tzinfo=WIB), catchup=False,
     max_active_runs=1, tags=["quantberg"])
def qb_initial_load():
    from qb.etl import tasks as t

    @task
    def open_batch() -> int:
        return t.open_batch(t.initial_window(), "qb_initial_load", get_current_context()["dag_run"].run_id)

    @task
    def extract_oltp(b): return t.extract_oltp(t.initial_window(), b)

    @task
    def load_files(b): return t.load_files(t.initial_window(), b)

    @task
    def stg_to_int(b): t.stg_to_int(t.initial_window(), b)

    @task
    def dq_checks(b): t.dq_checks(t.initial_window(), b)

    @task
    def dims(b): t.dims(t.initial_window(), b)

    @task
    def facts(b): t.facts(t.initial_window(), b)

    @task
    def portfolio_snapshot(b): t.portfolio_snapshot(t.initial_window(), b)

    @task
    def refresh_marts(b): t.refresh_marts(b)

    @task
    def export_csv(b): return t.export_csv(b)

    @task
    def close_batch(b): t.close_batch(b, w=t.initial_window())

    b = open_batch()
    x, f = extract_oltp(b), load_files(b)
    i, q, dm, fc = stg_to_int(b), dq_checks(b), dims(b), facts(b)
    ps, rm, ex, cb = portfolio_snapshot(b), refresh_marts(b), export_csv(b), close_batch(b)
    [x, f] >> i >> q >> dm >> fc >> ps >> rm >> ex >> cb


qb_initial_load()
