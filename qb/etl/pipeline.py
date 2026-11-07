"""Satu run ETL: buka batch -> OLTP/file ke stg -> SQL stg->int->edw -> snapshot bulanan -> refresh mart -> tutup batch."""
import json
import time
from datetime import date, datetime, timedelta
from qb.db import dw, run_sql_file
from qb.extract import files
from qb.extract.oltp import extract_oltp

TZ = "+07"
FIRST_SNAPSHOT_MONTH = date(2021, 1, 1)
INITIAL_START = date(2020, 12, 1)


def _ts(d: date) -> str:
    return f"{d.isoformat()} 00:00:00{TZ}"


def _months(ws: date, we: date):
    """Bulan yang tersentuh jendela [ws, we), berurutan; snapshot mulai Januari 2021."""
    m = max(date(ws.year, ws.month, 1), FIRST_SNAPSHOT_MONTH)
    last = we - timedelta(days=1)
    while m <= last:
        yield m
        m = date(m.year + (m.month == 12), 1 if m.month == 12 else m.month + 1, 1)


def _log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def run(ws: date, we: date, dag_id: str = "manual", run_id: str | None = None) -> int:
    """Proses jendela [ws, we) (tanggal WIB). Idempoten: mengulang jendela yang sama menghasilkan data yang sama."""
    window_start, window_end = _ts(ws), _ts(we)
    price_from = (ws if ws <= INITIAL_START else ws - timedelta(days=5)).isoformat()
    run_id = run_id or f"{dag_id}__{ws}__{datetime.now():%Y%m%dT%H%M%S}"
    t0 = time.time()

    with dw() as c:
        batch_id = c.execute(
            "INSERT INTO audit.etl_batch (dag_id, run_id, window_start, window_end) "
            "VALUES (%(d)s, %(r)s, %(ws)s, %(we)s) RETURNING batch_id",
            {"d": dag_id, "r": run_id, "ws": window_start, "we": window_end}).fetchone()[0]
    _log(f"batch {batch_id}: {window_start} -> {window_end}, price_from={price_from}")
    p = dict(batch_id=batch_id, window_start=window_start, window_end=window_end, price_from=price_from)
    counts = {}
    try:
        counts.update({f"stg.{k}": v for k, v in extract_oltp(window_start, window_end).items()})
        _log("OLTP -> stg selesai")
        counts["stg.prices"] = files.load_prices(price_from, window_end)
        counts["stg.nav"] = files.load_nav(price_from, window_end)
        counts["stg.fx"] = files.load_fx(price_from, window_end)
        counts.update({f"stg.{k}": v for k, v in files.load_reference().items()})
        _log("file -> stg selesai")

        for f in ("sql/etl/10_stg_to_int.sql", "sql/etl/20_dims.sql", "sql/etl/30_facts.sql"):
            with dw() as c:
                run_sql_file(c, f, **p)
            _log(f"{f} selesai")
        for m in _months(ws, we):
            with dw() as c:
                run_sql_file(c, "sql/etl/40_portfolio_month.sql", batch_id=batch_id, month_start=m.isoformat())
            _log(f"snapshot bulanan {m:%Y-%m}")
        with dw() as c:
            run_sql_file(c, "sql/etl/50_refresh_marts.sql", batch_id=batch_id)
        _log("mart di-refresh")

        with dw() as c:
            for r in c.execute("SELECT reason, count(DISTINCT source_table || natural_key) FROM audit.dq_quarantine "
                               "WHERE batch_id = %(b)s GROUP BY reason", {"b": batch_id}).fetchall():
                counts[f"quarantine.{r[0]}"] = r[1]
            c.execute("UPDATE audit.etl_batch SET status = 'SUCCESS', finished_at = now(), row_counts = %(rc)s "
                      "WHERE batch_id = %(b)s", {"rc": json.dumps(counts), "b": batch_id})
    except Exception:
        with dw() as c:
            c.execute("UPDATE audit.etl_batch SET status = 'FAILED', finished_at = now() WHERE batch_id = %(b)s",
                      {"b": batch_id})
        raise
    _log(f"batch {batch_id} SUCCESS dalam {time.time() - t0:.0f} dtk")
    return batch_id
