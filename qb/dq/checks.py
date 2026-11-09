"""Cek kualitas data per batch. Setiap cek = satu query yang mengembalikan baris (label, gagal, total).
Hasil ditulis ke audit.dq_result. Cek CRITICAL yang gagal menghentikan run (AirflowFailException, tanpa retry,
karena masalah data tidak sembuh dengan dicoba ulang).

Tahap:
  post_int : dijalankan task dq_checks, setelah stg -> int
  close    : dijalankan task close_batch, setelah fakta dan mart selesai

Batas (limit):
  0      -> lulus jika gagal = 0
  0.005  -> lulus jika gagal / total <= 0,5 persen
  None   -> hanya dicatat (selalu lulus)

Catatan psycopg: query di file ini tidak boleh berisi tanda persen selain placeholder %(nama)s.
"""
from dataclasses import dataclass

# tanggal D = hari terakhir di jendela (jendela harian: hari itu sendiri)
D = "((%(window_end)s::timestamptz AT TIME ZONE 'Asia/Jakarta')::date - 1)"
IN_WINDOW = "updated_at >= %(window_start)s::timestamptz AND updated_at < %(window_end)s::timestamptz"


def _recon(stg: str, int_: str, key: str, source: str) -> str:
    """ID di staging yang tidak sampai ke int dan juga tidak dikarantina (hilang tanpa jejak).
    Karantina dicocokkan lewat natural_key, bukan batch_id: saat run ulang, baris karantina lama
    tidak ditulis ulang (UNIQUE), jadi pencocokan per batch akan gagal palsu."""
    return f"""
SELECT NULL::text,
       count(*) FILTER (WHERE i.{key} IS NULL AND q.natural_key IS NULL),
       count(*)
FROM (SELECT DISTINCT {key} FROM stg.{stg}) s
LEFT JOIN int.{int_} i ON i.{key} = s.{key}::bigint
LEFT JOIN (SELECT DISTINCT natural_key FROM audit.dq_quarantine WHERE source_table = '{source}') q
       ON q.natural_key = s.{key}"""


@dataclass(frozen=True)
class Check:
    name: str
    stage: str
    severity: str        # CRITICAL | WARN
    table: str
    sql: str
    limit: float | None


CHECKS = [
    Check("recon_orders", "post_int", "CRITICAL", "int.orders", _recon("orders", "orders", "order_id", "orders"), 0),
    Check("recon_trades", "post_int", "CRITICAL", "int.trades", _recon("trades", "trades", "trade_id", "trades"), 0),
    Check("recon_cash", "post_int", "CRITICAL", "int.cash_movements",
          _recon("cash_movements", "cash_movements", "movement_id", "cash_movements"), 0),

    Check("price_estimated_today", "post_int", "WARN", "int.market_price_daily", f"""
SELECT NULL::text, count(*) FILTER (WHERE is_price_estimated), count(*)
FROM int.market_price_daily WHERE date = {D}""", None),

    Check("price_stale_3d", "post_int", "WARN", "int.market_price_daily", f"""
WITH td AS (SELECT full_date FROM edw.dim_date
            WHERE is_trading_day AND full_date <= {D} ORDER BY full_date DESC LIMIT 3),
x AS (SELECT p.instrument_id, count(*) FILTER (WHERE p.is_price_estimated) AS n_est
      FROM int.market_price_daily p WHERE p.date IN (SELECT full_date FROM td) GROUP BY 1)
SELECT NULL::text, count(*) FILTER (WHERE n_est = 3), count(*) FROM x""", 0),

    Check("ihsg_missing_weekday", "post_int", "WARN", "int.market_price_daily", f"""
SELECT NULL::text,
       CASE WHEN extract(isodow FROM {D}) < 6 AND NOT EXISTS (
              SELECT 1 FROM int.market_price_daily p JOIN int.instruments i USING (instrument_id)
              WHERE i.symbol = 'IHSG' AND p.date = {D} AND NOT p.is_price_estimated) THEN 1 ELSE 0 END,
       1""", None),

    Check("invalid_email", "post_int", "WARN", "int.customers", """
SELECT NULL::text, count(*) FILTER (WHERE is_email_valid IS FALSE), count(*) FROM int.customers""", None),

    Check("quarantine_by_reason", "post_int", "WARN", "audit.dq_quarantine", """
SELECT reason, count(*), count(*) FROM audit.dq_quarantine WHERE batch_id = %(batch_id)s GROUP BY 1""", None),

    Check("fact_vs_int_orders", "close", "CRITICAL", "edw.fact_order", f"""
SELECT NULL::text,
       count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM edw.fact_order f WHERE f.order_id = o.order_id)),
       count(*)
FROM int.orders o WHERE o.{IN_WINDOW}""", 0),

    Check("unknown_customer_share", "close", "WARN", "edw.fact_order", f"""
SELECT NULL::text, count(*) FILTER (WHERE customer_sk = -1), count(*)
FROM edw.fact_order WHERE {IN_WINDOW}""", 0.005),

    Check("unknown_channel_share", "close", "WARN", "edw.fact_order", f"""
SELECT NULL::text, count(*) FILTER (WHERE channel_sk = -1), count(*)
FROM edw.fact_order WHERE {IN_WINDOW}""", 0.01),

    Check("unknown_cash_profile_share", "close", "CRITICAL", "edw.fact_cash_movement", f"""
SELECT NULL::text, count(*) FILTER (WHERE cash_profile_sk = -1), count(*)
FROM edw.fact_cash_movement WHERE created_at >= %(window_start)s::timestamptz AND created_at < %(window_end)s::timestamptz""", 0),

    Check("negative_units", "close", "WARN", "edw.fact_portfolio_monthly", f"""
SELECT NULL::text, count(*) FILTER (WHERE units_end < 0), count(*)
FROM edw.fact_portfolio_monthly
WHERE month_end_date_key = (SELECT month_end_key FROM edw.dim_date WHERE full_date = {D})""", 0),
]


def passed(failed: int, total: int, limit: float | None) -> bool:
    if limit is None:
        return True
    if limit == 0:
        return failed == 0
    return total == 0 or failed <= limit * total


def evaluate(rows_by_check: dict) -> tuple[list[dict], list[str]]:
    """Logika murni (tanpa database), dipakai run() dan unit test.
    rows_by_check: {nama_cek: [(label, gagal, total), ...]} -> (hasil, daftar CRITICAL yang gagal)."""
    results, critical = [], []
    by_name = {c.name: c for c in CHECKS}
    for name, rows in rows_by_check.items():
        c = by_name[name]
        for label, failed, total in rows:
            ok = passed(int(failed), int(total), c.limit)
            results.append({"check_name": name if label is None else f"{name}.{label}", "table_name": c.table,
                            "severity": c.severity, "failed_rows": int(failed), "total_rows": int(total), "passed": ok})
            if not ok and c.severity == "CRITICAL":
                critical.append(name)
    return results, critical


def run(stage: str, w: dict, batch_id: int) -> list[dict]:
    from qb.db import dw
    params = {"window_start": w["ws"], "window_end": w["we"], "batch_id": batch_id}
    checks = [c for c in CHECKS if c.stage == stage]
    with dw() as conn:
        raw = {c.name: conn.execute(c.sql, params).fetchall() for c in checks}
        results, critical = evaluate(raw)
        for c in checks:      # retry task tidak menggandakan hasil cek
            conn.execute("DELETE FROM audit.dq_result WHERE batch_id = %(b)s "
                         "AND (check_name = %(n)s OR check_name LIKE %(p)s)",
                         {"b": batch_id, "n": c.name, "p": c.name + ".%"})
        for r in results:
            conn.execute("INSERT INTO audit.dq_result (batch_id, check_name, table_name, severity, failed_rows, passed) "
                         "VALUES (%(b)s, %(check_name)s, %(table_name)s, %(severity)s, %(failed_rows)s, %(passed)s)",
                         {"b": batch_id, **r})
        conn.commit()
    for r in results:
        print(f"[DQ {stage}] {r['check_name']:<36} {r['severity']:<8} gagal={r['failed_rows']:>8} "
              f"total={r['total_rows']:>9} {'LULUS' if r['passed'] else 'GAGAL'}")
    if critical:
        try:
            from airflow.sdk.exceptions import AirflowFailException
        except ImportError:
            try:
                from airflow.exceptions import AirflowFailException
            except ImportError:
                AirflowFailException = RuntimeError
        raise AirflowFailException(f"cek DQ kritis gagal: {sorted(set(critical))}")
    return results
