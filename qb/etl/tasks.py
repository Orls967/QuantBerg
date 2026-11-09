"""Langkah ETL sebagai fungsi terpisah untuk task Airflow. Import berat dilakukan di dalam fungsi
(DAG processor mem-parse file DAG berulang kali). w = dict jendela dari task resolve_window."""
import json
from datetime import date
from pathlib import Path


def window_for(d: date) -> dict:
    from datetime import timedelta
    ws, we = f"{d.isoformat()} 00:00:00+07", f"{(d + timedelta(days=1)).isoformat()} 00:00:00+07"
    return {"d": d.isoformat(), "ws": ws, "we": we, "price_from": (d - timedelta(days=5)).isoformat()}


def initial_window() -> dict:
    return {"d": "2020-12-01", "ws": "2020-12-01 00:00:00+07", "we": "2026-10-01 00:00:00+07",
            "price_from": "2020-12-01"}


def open_batch(w, dag_id, run_id) -> int:
    from qb.db import dw
    with dw() as c:
        return c.execute("INSERT INTO audit.etl_batch (dag_id, run_id, window_start, window_end) "
                         "VALUES (%(d)s, %(r)s, %(ws)s, %(we)s) RETURNING batch_id",
                         {"d": dag_id, "r": run_id, "ws": w["ws"], "we": w["we"]}).fetchone()[0]


def extract_oltp(w, b) -> dict:
    from qb.extract.oltp import extract_oltp as f
    return f(w["ws"], w["we"])


def load_files(w, b) -> dict:
    from qb.extract import files
    return {"prices": files.load_prices(w["price_from"], w["we"]), "nav": files.load_nav(w["price_from"], w["we"]),
            "fx": files.load_fx(w["price_from"], w["we"]), **files.load_reference()}


def _sql(w, b, rel):
    from qb.db import dw, run_sql_file
    with dw() as c:
        run_sql_file(c, rel, batch_id=b, window_start=w["ws"], window_end=w["we"], price_from=w["price_from"])


def stg_to_int(w, b): _sql(w, b, "sql/etl/10_stg_to_int.sql")
def dims(w, b):       _sql(w, b, "sql/etl/20_dims.sql")
def facts(w, b):      _sql(w, b, "sql/etl/30_facts.sql")


def portfolio_snapshot(w, b):
    from qb.db import dw, run_sql_file
    from qb.etl.pipeline import _months
    for m in _months(date.fromisoformat(w["ws"][:10]), date.fromisoformat(w["we"][:10])):
        with dw() as c:
            run_sql_file(c, "sql/etl/40_portfolio_month.sql", batch_id=b, month_start=m.isoformat())


def refresh_marts(b):
    from qb.db import dw, run_sql_file
    with dw() as c:
        run_sql_file(c, "sql/etl/50_refresh_marts.sql", batch_id=b)


def dq_checks(w, b):
    """Cek kritis sederhana (Fase 8 menambah cek lain). Hasil dicatat di audit.dq_result; gagal kritis = hentikan run."""
    from qb.db import dw
    checks = [
        ("harga_trade_positif", "int.trades", "CRITICAL", "SELECT count(*) FROM int.trades WHERE price <= 0"),
        ("trade_punya_order", "int.trades", "CRITICAL",
         "SELECT count(*) FROM int.trades t WHERE NOT EXISTS (SELECT 1 FROM int.orders o WHERE o.order_id = t.order_id)"),
        ("order_punya_nasabah", "int.orders", "WARN", "SELECT count(*) FROM int.orders WHERE customer_id IS NULL"),
    ]
    failed = []
    with dw() as c:
        for name, table, sev, q in checks:
            n = c.execute(q, {}).fetchone()[0]
            c.execute("INSERT INTO audit.dq_result (batch_id, check_name, table_name, severity, failed_rows, passed) "
                      "VALUES (%(b)s, %(n)s, %(t)s, %(s)s, %(f)s, %(p)s)",
                      {"b": b, "n": name, "t": table, "s": sev, "f": n, "p": n == 0})
            if n and sev == "CRITICAL":
                failed.append(name)
    if failed:
        raise RuntimeError(f"cek DQ kritis gagal: {failed}")


EXCLUDE_EXPORT = {"compliance_alerts", "portfolio_performance_customer"}    # AML dan data per nasabah tidak diekspor


def export_csv(b) -> list:
    from qb.config import EXPORT_DIR
    from qb.db import dw
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    done = []
    with dw() as c:
        names = [r[0] for r in c.execute(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'mart' AND c.relkind IN ('r', 'm') ORDER BY 1", {}).fetchall()]
        for name in names:
            if name in EXCLUDE_EXPORT:
                continue
            tmp = Path(EXPORT_DIR) / f".{name}.csv.tmp"
            with c.cursor() as cur, open(tmp, "wb") as f:
                with cur.copy(f"COPY (SELECT * FROM mart.{name}) TO STDOUT WITH (FORMAT csv, HEADER true)") as cp:
                    for chunk in cp:
                        f.write(bytes(chunk))
            tmp.replace(Path(EXPORT_DIR) / f"{name}.csv")
            done.append(name)
    return done


def close_batch(b, extra=None):
    from qb.db import dw
    with dw() as c:
        counts = {f"quarantine.{r[0]}": r[1] for r in c.execute(
            "SELECT reason, count(*) FROM audit.dq_quarantine WHERE batch_id = %(b)s GROUP BY 1", {"b": b}).fetchall()}
        counts.update(extra or {})
        c.execute("UPDATE audit.etl_batch SET status = 'SUCCESS', finished_at = now(), row_counts = %(rc)s "
                  "WHERE batch_id = %(b)s", {"rc": json.dumps(counts), "b": b})


def mark_batch_failed(run_id: str):
    from qb.db import dw
    with dw() as c:
        c.execute("UPDATE audit.etl_batch SET status = 'FAILED', finished_at = now() "
                  "WHERE run_id = %(r)s AND status = 'RUNNING'", {"r": run_id})
