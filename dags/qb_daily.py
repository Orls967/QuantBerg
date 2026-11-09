"""DAG harian QuantBerg: harga pasar -> simulasi aplikasi -> ETL -> mart -> CSV Tableau. Jalan 19:00 WIB."""
from datetime import datetime, timedelta
import pendulum
from airflow.sdk import dag, task, task_group, get_current_context

WIB = pendulum.timezone("Asia/Jakarta")


def _mark_failed(context):
    from qb.etl.tasks import mark_batch_failed
    mark_batch_failed(context["dag_run"].run_id)


@dag(
    dag_id="qb_daily",
    schedule="0 19 * * *",
    start_date=datetime(2026, 10, 1, tzinfo=WIB),
    catchup=False,
    max_active_runs=1,
    params={"run_date": ""},                       # isi YYYY-MM-DD saat trigger manual
    default_args={"retries": 2, "retry_delay": timedelta(minutes=10)},
    on_failure_callback=_mark_failed,
    tags=["quantberg"],
)
def qb_daily():

    @task
    def resolve_window() -> dict:
        from qb.etl.tasks import window_for
        ctx = get_current_context()
        if ctx["params"].get("run_date"):
            d = pendulum.parse(ctx["params"]["run_date"]).date()
        else:
            ld = ctx.get("logical_date") or ctx["dag_run"].run_after
            d = ld.in_timezone(WIB).date()
        return window_for(d)

    @task_group(group_id="pasar")
    def pasar(w):
        @task
        def fetch_prices(w):
            from qb.market.daily import fetch_prices_for
            fetch_prices_for(w["d"])

        @task
        def fetch_fx(w):
            from qb.market.daily import fetch_fx_for
            fetch_fx_for(w["d"])

        fetch_prices(w)
        fetch_fx(w)

    @task_group(group_id="simulasi_aplikasi")        # SIMULASI: di produksi data ini datang dari aplikasi
    def simulasi(w):
        @task
        def append_nav(w):
            from qb.market.daily import append_nav as f
            f(w["d"])

        @task
        def simulate_oltp_day(w):
            from datetime import date
            from qb.generator.daily import run
            run(date.fromisoformat(w["d"]))

        append_nav(w) >> simulate_oltp_day(w)       # tanpa return: grup harus dikembalikan sebagai TaskGroup

    @task_group(group_id="etl")
    def etl(w):
        from qb.etl import tasks as t

        @task
        def open_batch(w) -> int:
            ctx = get_current_context()
            return t.open_batch(w, "qb_daily", ctx["dag_run"].run_id)

        @task
        def extract_oltp(w, b): return t.extract_oltp(w, b)

        @task
        def load_files(w, b): return t.load_files(w, b)

        @task
        def stg_to_int(w, b): t.stg_to_int(w, b)

        @task
        def dq_checks(w, b): t.dq_checks(w, b)

        @task
        def dims(w, b): t.dims(w, b)

        @task
        def facts(w, b): t.facts(w, b)

        @task
        def portfolio_snapshot(w, b): t.portfolio_snapshot(w, b)

        @task
        def refresh_marts(b): t.refresh_marts(b)

        @task
        def export_csv(b): return t.export_csv(b)

        @task
        def close_batch(w, b): t.close_batch(b, w=w)

        b = open_batch(w)
        x, f = extract_oltp(w, b), load_files(w, b)
        i, q, dm, fc = stg_to_int(w, b), dq_checks(w, b), dims(w, b), facts(w, b)
        ps, rm, ex, cb = portfolio_snapshot(w, b), refresh_marts(b), export_csv(b), close_batch(w, b)
        [x, f] >> i >> q >> dm >> fc >> ps >> rm >> ex >> cb

    w = resolve_window()
    p = pasar(w)
    s = simulasi(w)
    e = etl(w)
    p >> s >> e


qb_daily()
