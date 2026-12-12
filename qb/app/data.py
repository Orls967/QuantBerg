"""Lapisan akses data read-only untuk skema mart dan audit.

PENTING: Modul ini dilarang mengimpor streamlit agar tetap murni dan dapat dipakai ulang
oleh antarmuka lain (misalnya Tkinter atau CLI). Semua agregasi dilakukan di SQL.
Catatan psycopg 3: jangan menaruh karakter '%' mentah di string SQL selain %(nama)s.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any, Iterable, Sequence

import pandas as pd

from qb.app.pages_registry import can_access_mart, can_view_aml

logger = logging.getLogger("qb.app.data")

MAX_DETAIL_ROWS = 1000


class DataAccessError(RuntimeError):
    """Kesalahan akses basis data yang aman ditampilkan lewat pesan umum di UI."""


def _clamp_limit(limit: int = MAX_DETAIL_ROWS) -> int:
    return max(1, min(int(limit), MAX_DETAIL_ROWS))


def _date_to_key(d: date) -> int:
    return d.year * 10000 + d.month * 100 + d.day


def _date_to_month_end_key(d: date) -> int:
    """Kunci YYYYMMDD hari kalender terakhir pada bulan `d` agar bulan parsial tetap tercakup."""
    if d.month == 12:
        last_d = date(d.year, 12, 31)
    else:
        last_d = date.fromordinal(date(d.year, d.month + 1, 1).toordinal() - 1)
    return _date_to_key(last_d)


def _date_to_ym(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _key_to_date(k: Any, fallback: date) -> date:
    if k is None:
        return fallback
    s = str(int(k))
    if len(s) == 8:
        return date(int(s[0:4]), int(s[4:6]), int(s[6:8]))
    return fallback


def _ym_to_date(ym: Any, is_end: bool, fallback: date) -> date:
    if not ym:
        return fallback
    s = str(ym).strip()
    if len(s) == 7 and s[4] == "-":
        y, m = int(s[0:4]), int(s[5:7])
        if not is_end:
            return date(y, m, 1)
        if m == 12:
            return date(y, 12, 31)
        return date.fromordinal(date(y, m + 1, 1).toordinal() - 1)
    return fallback


def _like_pattern(search: str | None) -> str | None:
    clean = (search or "").strip()
    return f"%{clean}%" if clean else None


def _require_mart(roles: Iterable[str], mart_name: str) -> None:
    if not can_access_mart(roles, mart_name):
        raise PermissionError(f"Role tidak memiliki izin baca ke {mart_name}")


def query_df(conn: Any, sql: str, params: dict[str, Any] | None = None) -> pd.DataFrame:
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            if cur.description is None:
                return pd.DataFrame()
            cols = [col.name if hasattr(col, "name") else col[0] for col in cur.description]
            rows = cur.fetchall()
        return pd.DataFrame(rows, columns=cols)
    except Exception as exc:
        logger.error("Kegagalan eksekusi query (%s)", type(exc).__name__)
        raise DataAccessError("Gagal mengambil data dari Data Warehouse") from exc


def query_one(conn: Any, sql: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    df = query_df(conn, sql, params)
    if df.empty:
        return {}
    return df.iloc[0].to_dict()


def _extract_detail_df(df: pd.DataFrame) -> pd.DataFrame:
    """Pisahkan kolom window `_total_rows` (jika ada) ke df.attrs['total_rows']."""
    if "_total_rows" in df.columns:
        total = int(df["_total_rows"].iloc[0]) if not df.empty else 0
        out = df.drop(columns=["_total_rows"]).copy()
    else:
        total = len(df)
        out = df.copy()
    out.attrs["total_rows"] = total
    return out


def detail_total_rows(df: pd.DataFrame) -> int:
    """Total baris yang cocok di basis data sebelum pemotongan LIMIT tabel detail."""
    return int(df.attrs.get("total_rows", len(df)))


# =========================================================================
# Kesegaran data global (Tugas 5: mart.app_freshness + fallback aman)
# =========================================================================

def _to_date_or_none(val: Any) -> date | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    try:
        s = str(val).strip()
        if len(s) >= 10 and s[4] == "-" and s[7] == "-":
            return date(int(s[0:4]), int(s[5:7]), int(s[8:10]))
    except Exception:
        return None
    return None


def fetch_app_freshness(conn: Any) -> dict[str, Any] | None:
    """Baca view mart.app_freshness; kembalikan None tanpa error bila view belum dibuat."""
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT last_success_at, data_until FROM mart.app_freshness LIMIT 1")
            row = cur.fetchone()
        if not row:
            return None
        return {
            "last_success_at": row[0],
            "data_until": _to_date_or_none(row[1]),
        }
    except Exception as exc:
        logger.debug("mart.app_freshness belum tersedia (%s), memakai fallback", type(exc).__name__)
        if not getattr(conn, "autocommit", True):
            try:
                conn.rollback()
            except Exception:
                pass
        return None


def clamp_monthly_end_date(raw_max: date, data_until: date | None) -> date:
    """Jangan pakai kunci akhir bulan parsial (mis. 30 Nov) bila melebihi tanggal data aktual."""
    if data_until is not None and raw_max > data_until:
        return data_until
    return raw_max


def resolve_global_freshness(
    conn: Any,
    roles: Iterable[str],
    fallback_date: date | None = None,
) -> tuple[date | None, datetime | None]:
    """Perbaikan 10 butir 10: kembalikan (data_until, last_success_at) tanpa mengurangi 1 hari di aplikasi."""
    fresh = fetch_app_freshness(conn)
    if fresh and fresh.get("data_until") is not None:
        raw_ts = fresh.get("last_success_at")
        return fresh["data_until"], (raw_ts if isinstance(raw_ts, datetime) else None)
    return resolve_global_data_until(conn, roles, fallback_date=fallback_date), None


def resolve_global_data_until(
    conn: Any,
    roles: Iterable[str],
    fallback_date: date | None = None,
) -> date | None:
    """Tanggal kesegaran data global untuk lencana header (sama di seluruh halaman).

    Urutan sumber:
    1. mart.app_freshness.data_until (view dimiliki qb_etl dari audit.etl_batch SUCCESS)
    2. Fallback saat view belum diterapkan: audit.etl_batch (r_ops) -> market_daily -> brokerage_daily
    3. Fallback terakhir: tanggal halaman (perilaku lama).
    """
    fresh = fetch_app_freshness(conn)
    if fresh and fresh.get("data_until") is not None:
        return fresh["data_until"]

    # Fallback aman bila view 72_app_freshness.sql belum dijalankan di DW
    fallback_queries: list[tuple[str, str]] = [
        ("audit.etl_batch", "SELECT max(window_end)::date AS d FROM audit.etl_batch WHERE status = 'SUCCESS'"),
        ("market_daily", "SELECT max(full_date) AS d FROM mart.market_daily"),
        ("brokerage_daily", "SELECT max(full_date) AS d FROM mart.brokerage_daily"),
    ]
    for mart_name, sql in fallback_queries:
        if can_access_mart(roles, mart_name):
            try:
                row = query_one(conn, sql)
                d_val = _to_date_or_none(row.get("d"))
                if d_val is not None:
                    return d_val
            except Exception:
                continue
    return _to_date_or_none(fallback_date)


# =========================================================================
# Rentang tanggal per mart (untuk nilai awal filter periode)
# =========================================================================

def get_date_bounds_for_overview(conn: Any, roles: Iterable[str]) -> tuple[date, date]:
    default_bounds = (date(2021, 1, 1), date(2026, 10, 31))
    data_until = resolve_global_data_until(conn, roles)
    if can_access_mart(roles, "executive_monthly"):
        row = query_one(
            conn,
            "SELECT min(month_end_date_key) AS min_k, max(month_end_date_key) AS max_k "
            "FROM mart.executive_monthly",
        )
        if row.get("min_k") and row.get("max_k"):
            min_d = _key_to_date(row["min_k"], default_bounds[0]).replace(day=1)
            raw_max = _key_to_date(row["max_k"], default_bounds[1])
            max_d = clamp_monthly_end_date(raw_max, data_until)
            return min(min_d, max_d), max_d
    if can_access_mart(roles, "brokerage_daily"):
        row = query_one(
            conn,
            "SELECT min(full_date) AS min_d, max(full_date) AS max_d FROM mart.brokerage_daily",
        )
        if row.get("min_d") and row.get("max_d"):
            return row["min_d"], row["max_d"]
    return default_bounds


def get_date_bounds_for_portfolio(conn: Any, roles: Iterable[str]) -> tuple[date, date]:
    default_bounds = (date(2021, 1, 1), date(2026, 10, 31))
    data_until = resolve_global_data_until(conn, roles)
    for mart in ("portfolio_performance", "risk_concentration", "customer_concentration", "portfolio_performance_customer"):
        if can_access_mart(roles, mart):
            row = query_one(
                conn,
                f"SELECT min(month_end_date_key) AS min_k, max(month_end_date_key) AS max_k FROM mart.{mart}",
            )
            if row.get("min_k") and row.get("max_k"):
                min_d = _key_to_date(row["min_k"], default_bounds[0]).replace(day=1)
                raw_max = _key_to_date(row["max_k"], default_bounds[1])
                max_d = clamp_monthly_end_date(raw_max, data_until)
                return min(min_d, max_d), max_d
    return default_bounds


def get_date_bounds_for_compliance(conn: Any, roles: Iterable[str]) -> tuple[date, date]:
    """Perbaikan 10 butir 9a: batas tanggal halaman Kepatuhan = gabungan min/max alert & suitability mismatch."""
    default_bounds = (date(2021, 1, 1), date(2026, 10, 31))
    _require_mart(roles, "compliance_alerts")
    include_aml = can_view_aml(roles)
    mins: list[date] = []
    maxs: list[date] = []

    row = query_one(
        conn,
        "SELECT min(alert_date) AS min_d, max(alert_date) AS max_d "
        "FROM mart.compliance_alerts "
        "WHERE (%(include_aml)s OR sensitivity <> 'AML')",
        {"include_aml": include_aml},
    )
    al_min = _to_date_or_none(row.get("min_d"))
    al_max = _to_date_or_none(row.get("max_d"))
    if al_min and al_max:
        mins.append(al_min)
        maxs.append(al_max)

    if can_access_mart(roles, "suitability_mismatch"):
        data_until = resolve_global_data_until(conn, roles)
        ym = query_one(
            conn,
            "SELECT min(year_month) AS min_ym, max(year_month) AS max_ym FROM mart.suitability_mismatch",
        )
        if ym.get("min_ym") and ym.get("max_ym"):
            mm_min = _ym_to_date(ym["min_ym"], False, default_bounds[0])
            mm_max = clamp_monthly_end_date(_ym_to_date(ym["max_ym"], True, default_bounds[1]), data_until)
            mins.append(min(mm_min, mm_max))
            maxs.append(mm_max)

    if mins and maxs:
        lo, hi = min(mins), max(maxs)
        return min(lo, hi), hi
    return default_bounds


def get_date_bounds_for_fee(conn: Any, roles: Iterable[str]) -> tuple[date, date]:
    default_bounds = (date(2021, 1, 1), date(2026, 10, 31))
    data_until = resolve_global_data_until(conn, roles)
    for mart, col in (("fee_revenue", "year_month"), ("promo_uplift", "year_month"), ("churn_cohort", "activity_month")):
        if can_access_mart(roles, mart):
            row = query_one(conn, f"SELECT min({col}) AS min_ym, max({col}) AS max_ym FROM mart.{mart}")
            if row.get("min_ym") and row.get("max_ym"):
                min_d = _ym_to_date(row["min_ym"], False, default_bounds[0])
                max_d = clamp_monthly_end_date(_ym_to_date(row["max_ym"], True, default_bounds[1]), data_until)
                return min(min_d, max_d), max_d
    return default_bounds


def get_date_bounds_for_market(conn: Any, roles: Iterable[str]) -> tuple[date, date]:
    default_bounds = (date(2021, 1, 1), date(2026, 10, 31))
    _require_mart(roles, "market_daily")
    row = query_one(conn, "SELECT min(full_date) AS min_d, max(full_date) AS max_d FROM mart.market_daily")
    if row.get("min_d") and row.get("max_d"):
        return row["min_d"], row["max_d"]
    return default_bounds


def get_date_bounds_for_dq(conn: Any, roles: Iterable[str]) -> tuple[date, date]:
    """Rentang bawaan = seluruh tanggal eksekusi batch (min..max started_at), mencakup semua batch."""
    default_bounds = (date(2021, 1, 1), date(2026, 10, 31))
    _require_mart(roles, "audit.etl_batch")
    row = query_one(
        conn,
        "SELECT min(started_at::date) AS min_d, max(started_at::date) AS max_d FROM audit.etl_batch",
    )
    if row.get("min_d") and row.get("max_d"):
        return row["min_d"], row["max_d"]
    return default_bounds


def fetch_dq_batch_span(conn: Any, roles: Iterable[str]) -> dict[str, Any]:
    """Ringkasan rentang batch: jumlah, tanggal eksekusi, dan jendela data yang diproses."""
    _require_mart(roles, "audit.etl_batch")
    return query_one(
        conn,
        "SELECT count(*) AS total_batches, min(started_at::date) AS run_min, max(started_at::date) AS run_max, "
        "min(window_start::date) AS window_min, max(window_end::date) AS window_max FROM audit.etl_batch",
    )


# =========================================================================
# Halaman 3: Kepatuhan (compliance_alerts, compliance_alert_summary, suitability_mismatch)
# =========================================================================

COMPLIANCE_RULES: tuple[str, ...] = ("STRUCTURING", "PASS_THROUGH", "REPEATED_MISMATCH")
AML_RULES: tuple[str, ...] = ("STRUCTURING", "PASS_THROUGH")


def fetch_compliance_kpis(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    rules: Sequence[str] | None = None,
) -> dict[str, Any]:
    _require_mart(roles, "compliance_alerts")
    _require_mart(roles, "suitability_mismatch")
    selected_rules = list(rules) if rules else list(COMPLIANCE_RULES)
    include_aml = can_view_aml(roles)

    sql_alerts = """
    SELECT
        count(*) AS total_alerts,
        count(DISTINCT customer_id) AS affected_customers,
        coalesce(sum(amount_idr), 0) AS total_amount_idr,
        max(alert_date) AS latest_alert_date
    FROM mart.compliance_alerts
    WHERE alert_date BETWEEN %(start_date)s AND %(end_date)s
      AND rule_code = ANY(%(rules)s)
      AND (%(include_aml)s OR sensitivity <> 'AML')
    """
    alert_kpi = query_one(
        conn,
        sql_alerts,
        {
            "start_date": start_date,
            "end_date": end_date,
            "rules": selected_rules,
            "include_aml": include_aml,
        },
    )

    sql_mm = """
    SELECT
        coalesce(sum(mismatch_orders), 0) AS mismatch_orders,
        coalesce(sum(mismatch_with_override), 0) AS override_orders
    FROM mart.suitability_mismatch
    WHERE year_month BETWEEN %(start_ym)s AND %(end_ym)s
    """
    mm_kpi = query_one(
        conn,
        sql_mm,
        {"start_ym": _date_to_ym(start_date), "end_ym": _date_to_ym(end_date)},
    )
    return {**alert_kpi, **mm_kpi}


def fetch_compliance_rule_options(conn: Any, roles: Iterable[str]) -> list[str]:
    """Daftar jenis aturan yang BOLEH dilihat peran ini, diambil dari data ber-RLS.

    Sumbernya mart.compliance_alerts (RLS: r_risk hanya melihat sensitivity <> 'AML'),
    bukan konstanta COMPLIANCE_RULES dan bukan compliance_alert_summary (MV tanpa RLS).
    Saringan AML di aplikasi tetap dipasang sebagai lapisan pertahanan kedua.
    """
    _require_mart(roles, "compliance_alerts")
    include_aml = can_view_aml(roles)
    sql = """
    SELECT DISTINCT rule_code
    FROM mart.compliance_alerts
    WHERE (%(include_aml)s OR sensitivity <> 'AML')
    ORDER BY rule_code ASC
    """
    df = query_df(conn, sql, {"include_aml": include_aml})
    if df.empty:
        return []
    options = [str(r) for r in df["rule_code"].tolist() if r is not None]
    if not include_aml:
        options = [r for r in options if r not in AML_RULES]
    return options


SUMMARY_COLUMNS: tuple[str, ...] = ("year_month", "rule_code", "alerts", "customers")


def fetch_compliance_monthly_summary(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    rules: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Ringkasan alert bulanan per jenis aturan.

    - r_compliance: membaca mart.compliance_alert_summary (MV agregat, berisi AML).
    - Peran lain (r_risk): MV itu TIDAK ber-RLS sehingga dilarang dibaca; ringkasan
      dihitung ulang dari mart.compliance_alerts yang sudah disaring RLS.
    """
    _require_mart(roles, "compliance_alerts")
    include_aml = can_view_aml(roles)
    selected_rules = list(rules) if rules else list(COMPLIANCE_RULES)
    if not include_aml:
        selected_rules = [r for r in selected_rules if r not in AML_RULES]
    if not selected_rules:
        return pd.DataFrame(columns=list(SUMMARY_COLUMNS))

    if include_aml and can_access_mart(roles, "compliance_alert_summary"):
        sql = """
        SELECT year_month, rule_code, alerts, customers
        FROM mart.compliance_alert_summary
        WHERE year_month BETWEEN %(start_ym)s AND %(end_ym)s
          AND rule_code = ANY(%(rules)s)
        ORDER BY year_month ASC, rule_code ASC
        """
    else:
        sql = """
        SELECT
            to_char(alert_date, 'YYYY-MM') AS year_month,
            rule_code,
            count(*) AS alerts,
            count(DISTINCT customer_id) AS customers
        FROM mart.compliance_alerts
        WHERE to_char(alert_date, 'YYYY-MM') BETWEEN %(start_ym)s AND %(end_ym)s
          AND rule_code = ANY(%(rules)s)
          AND sensitivity <> 'AML'
        GROUP BY 1, 2
        ORDER BY 1 ASC, 2 ASC
        """
    df = query_df(
        conn,
        sql,
        {
            "start_ym": _date_to_ym(start_date),
            "end_ym": _date_to_ym(end_date),
            "rules": selected_rules,
        },
    )
    if df.empty:
        return pd.DataFrame(columns=list(SUMMARY_COLUMNS))
    if not include_aml:
        df = df[~df["rule_code"].isin(AML_RULES)].reset_index(drop=True)
    return df


def fetch_suitability_mismatch_monthly(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    _require_mart(roles, "suitability_mismatch")
    sql = """
    SELECT
        year_month,
        sum(buy_orders) AS buy_orders,
        sum(mismatch_orders) AS mismatch_orders,
        sum(mismatch_with_override) AS mismatch_with_override,
        coalesce(sum(mismatch_value_idr), 0) AS mismatch_value_idr
    FROM mart.suitability_mismatch
    WHERE year_month BETWEEN %(start_ym)s AND %(end_ym)s
    GROUP BY year_month
    ORDER BY year_month ASC
    """
    return query_df(
        conn,
        sql,
        {"start_ym": _date_to_ym(start_date), "end_ym": _date_to_ym(end_date)},
    )


def fetch_compliance_alerts_detail(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    rules: Sequence[str] | None = None,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
) -> pd.DataFrame:
    _require_mart(roles, "compliance_alerts")
    selected_rules = list(rules) if rules else list(COMPLIANCE_RULES)
    if not selected_rules:
        return pd.DataFrame(
            columns=["alert_id", "alert_date", "rule_code", "sensitivity", "customer_id", "amount_idr", "detail"]
        )
    include_aml = can_view_aml(roles)
    pattern = _like_pattern(search)
    sql = """
    SELECT
        alert_id,
        alert_date,
        rule_code,
        sensitivity,
        customer_id,
        amount_idr,
        detail,
        count(*) OVER () AS _total_rows
    FROM mart.compliance_alerts
    WHERE alert_date BETWEEN %(start_date)s AND %(end_date)s
      AND rule_code = ANY(%(rules)s)
      AND (%(include_aml)s OR sensitivity <> 'AML')
      AND (
          %(search)s::text IS NULL
          OR customer_id::text ILIKE %(search)s
          OR rule_code ILIKE %(search)s
          OR coalesce(detail, '') ILIKE %(search)s
      )
    ORDER BY alert_date DESC, alert_id DESC
    LIMIT %(limit)s
    """
    df = _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_date": start_date,
                "end_date": end_date,
                "rules": selected_rules,
                "include_aml": include_aml,
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )
    if not include_aml and not df.empty and "sensitivity" in df.columns:
        before = len(df)
        total_before = detail_total_rows(df)
        df = df[df["sensitivity"] != "AML"].reset_index(drop=True)
        df.attrs["total_rows"] = len(df) if len(df) != before else total_before
    return df


def fetch_suitability_mismatch_detail(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
) -> pd.DataFrame:
    _require_mart(roles, "suitability_mismatch")
    pattern = _like_pattern(search)
    sql = """
    SELECT
        year_month,
        risk_profile,
        asset_class,
        instrument_risk_level,
        buy_orders,
        mismatch_orders,
        mismatch_with_override,
        coalesce(mismatch_value_idr, 0) AS mismatch_value_idr,
        count(*) OVER () AS _total_rows
    FROM mart.suitability_mismatch
    WHERE year_month BETWEEN %(start_ym)s AND %(end_ym)s
      AND (
          %(search)s::text IS NULL
          OR risk_profile ILIKE %(search)s
          OR asset_class ILIKE %(search)s
          OR year_month ILIKE %(search)s
      )
    ORDER BY year_month DESC, mismatch_orders DESC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_ym": _date_to_ym(start_date),
                "end_ym": _date_to_ym(end_date),
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


# =========================================================================
# Halaman 2: Portofolio Nasabah
# =========================================================================

def fetch_portfolio_aggregate_series(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    risk_profile: str | None = None,
) -> pd.DataFrame:
    """Seri lengkap kinerja portofolio agregat (tanpa LIMIT) untuk grafik dan KPI."""
    _require_mart(roles, "portfolio_performance")
    rp = None if not risk_profile or risk_profile == "ALL" else risk_profile
    sql = """
    SELECT
        month_end_date_key,
        risk_profile,
        customers,
        return_m_p25,
        return_m_median,
        return_m_p75,
        share_positive,
        sharpe_12m_median,
        drawdown_median,
        ihsg_return_m
    FROM mart.portfolio_performance
    WHERE month_end_date_key BETWEEN %(start_k)s AND %(end_k)s
      AND (%(rp)s::text IS NULL OR risk_profile = %(rp)s)
    ORDER BY month_end_date_key ASC, risk_profile ASC
    """
    return query_df(
        conn,
        sql,
        {
            "start_k": _date_to_key(start_date),
            "end_k": _date_to_month_end_key(end_date),
            "rp": rp,
        },
    )


def fetch_portfolio_aggregate(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    risk_profile: str | None = None,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
) -> pd.DataFrame:
    _require_mart(roles, "portfolio_performance")
    pattern = _like_pattern(search)
    rp = None if not risk_profile or risk_profile == "ALL" else risk_profile
    sql = """
    SELECT
        month_end_date_key,
        risk_profile,
        customers,
        return_m_p25,
        return_m_median,
        return_m_p75,
        share_positive,
        sharpe_12m_median,
        drawdown_median,
        ihsg_return_m,
        count(*) OVER () AS _total_rows
    FROM mart.portfolio_performance
    WHERE month_end_date_key BETWEEN %(start_k)s AND %(end_k)s
      AND (%(rp)s::text IS NULL OR risk_profile = %(rp)s)
      AND (
          %(search)s::text IS NULL
          OR risk_profile ILIKE %(search)s
          OR month_end_date_key::text ILIKE %(search)s
      )
    ORDER BY month_end_date_key DESC, risk_profile ASC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_k": _date_to_key(start_date),
                "end_k": _date_to_month_end_key(end_date),
                "rp": rp,
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


def fetch_risk_concentration(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    asset_class: str | None = None,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
) -> pd.DataFrame:
    _require_mart(roles, "risk_concentration")
    pattern = _like_pattern(search)
    ac = None if not asset_class or asset_class == "ALL" else asset_class
    sql = """
    SELECT
        month_end_date_key,
        symbol,
        asset_class,
        sector,
        market_value_idr,
        share_of_aum,
        holders,
        rank_in_month,
        vol_annualized,
        count(*) OVER () AS _total_rows
    FROM mart.risk_concentration
    WHERE month_end_date_key BETWEEN %(start_k)s AND %(end_k)s
      AND (%(ac)s::text IS NULL OR asset_class = %(ac)s)
      AND (
          %(search)s::text IS NULL
          OR symbol ILIKE %(search)s
          OR sector ILIKE %(search)s
          OR asset_class ILIKE %(search)s
      )
    ORDER BY month_end_date_key DESC, rank_in_month ASC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_k": _date_to_key(start_date),
                "end_k": _date_to_month_end_key(end_date),
                "ac": ac,
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


def fetch_top_instruments_latest_month(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    asset_class: str | None = None,
    top_n: int = 10,
) -> pd.DataFrame:
    _require_mart(roles, "risk_concentration")
    ac = None if not asset_class or asset_class == "ALL" else asset_class
    sql = """
    WITH latest AS (
        SELECT max(month_end_date_key) AS me
        FROM mart.risk_concentration
        WHERE month_end_date_key BETWEEN %(start_k)s AND %(end_k)s
    )
    SELECT
        r.month_end_date_key,
        r.symbol,
        r.asset_class,
        r.sector,
        r.market_value_idr,
        r.share_of_aum,
        r.holders,
        r.vol_annualized
    FROM mart.risk_concentration r
    JOIN latest l ON r.month_end_date_key = l.me
    WHERE (%(ac)s::text IS NULL OR r.asset_class = %(ac)s)
    ORDER BY r.market_value_idr DESC
    LIMIT %(top_n)s
    """
    return query_df(
        conn,
        sql,
        {
            "start_k": _date_to_key(start_date),
            "end_k": _date_to_month_end_key(end_date),
            "ac": ac,
            "top_n": max(1, min(int(top_n), 50)),
        },
    )


def fetch_customer_concentration_series(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    """Seri lengkap konsentrasi nasabah (tanpa LIMIT) untuk grafik tren dan KPI."""
    _require_mart(roles, "customer_concentration")
    sql = """
    SELECT
        month_end_date_key,
        risk_profile,
        customers,
        customers_over_50pct,
        round(customers_over_50pct::numeric / nullif(customers, 0), 4) AS share_over_50pct
    FROM mart.customer_concentration
    WHERE month_end_date_key BETWEEN %(start_k)s AND %(end_k)s
    ORDER BY month_end_date_key ASC, risk_profile ASC
    """
    return query_df(
        conn,
        sql,
        {
            "start_k": _date_to_key(start_date),
            "end_k": _date_to_month_end_key(end_date),
        },
    )


def fetch_customer_concentration(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
) -> pd.DataFrame:
    _require_mart(roles, "customer_concentration")
    pattern = _like_pattern(search)
    sql = """
    SELECT
        month_end_date_key,
        risk_profile,
        customers,
        customers_over_50pct,
        round(customers_over_50pct::numeric / nullif(customers, 0), 4) AS share_over_50pct,
        count(*) OVER () AS _total_rows
    FROM mart.customer_concentration
    WHERE month_end_date_key BETWEEN %(start_k)s AND %(end_k)s
      AND (
          %(search)s::text IS NULL
          OR risk_profile ILIKE %(search)s
          OR month_end_date_key::text ILIKE %(search)s
      )
    ORDER BY month_end_date_key DESC, risk_profile ASC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_k": _date_to_key(start_date),
                "end_k": _date_to_month_end_key(end_date),
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


def fetch_portfolio_customer_detail(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
) -> pd.DataFrame:
    _require_mart(roles, "portfolio_performance_customer")
    pattern = _like_pattern(search)
    sql = """
    SELECT
        month_end_date_key,
        customer_id,
        mv_begin,
        mv_end,
        net_flow_idr,
        return_m,
        return_12m,
        sharpe_12m,
        vol_12m_annualized,
        drawdown_from_12m_peak,
        count(*) OVER () AS _total_rows
    FROM mart.portfolio_performance_customer
    WHERE month_end_date_key BETWEEN %(start_k)s AND %(end_k)s
      AND (
          %(search)s::text IS NULL
          OR customer_id::text ILIKE %(search)s
          OR month_end_date_key::text ILIKE %(search)s
      )
    ORDER BY month_end_date_key DESC, mv_end DESC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_k": _date_to_key(start_date),
                "end_k": _date_to_month_end_key(end_date),
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


# =========================================================================
# Halaman 4: Pendapatan Fee (fee_revenue, promo_uplift, churn_cohort)
# =========================================================================

def fetch_fee_monthly_trend(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    _require_mart(roles, "fee_revenue")
    sql = """
    SELECT
        year_month,
        sum(trades) AS trades,
        sum(gross_value_idr) AS gross_value_idr,
        sum(fee_actual_idr) AS fee_actual_idr,
        sum(fee_expected_idr) AS fee_expected_idr,
        sum(fee_waived_idr) AS fee_waived_idr,
        sum(fee_variance_idr) AS fee_variance_idr,
        sum(trades_with_variance) AS trades_with_variance,
        sum(tax_idr) AS tax_idr
    FROM mart.fee_revenue
    WHERE year_month BETWEEN %(start_ym)s AND %(end_ym)s
    GROUP BY year_month
    ORDER BY year_month ASC
    """
    return query_df(
        conn,
        sql,
        {"start_ym": _date_to_ym(start_date), "end_ym": _date_to_ym(end_date)},
    )


def fetch_fee_by_channel_asset(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    _require_mart(roles, "fee_revenue")
    sql = """
    SELECT
        channel_group,
        asset_class,
        sum(trades) AS trades,
        sum(gross_value_idr) AS gross_value_idr,
        sum(fee_actual_idr) AS fee_actual_idr,
        sum(fee_waived_idr) AS fee_waived_idr
    FROM mart.fee_revenue
    WHERE year_month BETWEEN %(start_ym)s AND %(end_ym)s
    GROUP BY channel_group, asset_class
    ORDER BY fee_actual_idr DESC
    """
    return query_df(
        conn,
        sql,
        {"start_ym": _date_to_ym(start_date), "end_ym": _date_to_ym(end_date)},
    )


def fetch_fee_detail(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
) -> pd.DataFrame:
    _require_mart(roles, "fee_revenue")
    pattern = _like_pattern(search)
    sql = """
    SELECT
        year_month,
        asset_class,
        side,
        channel_group,
        promo_code,
        trades,
        gross_value_idr,
        fee_actual_idr,
        fee_expected_idr,
        fee_waived_idr,
        fee_variance_idr,
        trades_with_variance,
        tax_idr,
        count(*) OVER () AS _total_rows
    FROM mart.fee_revenue
    WHERE year_month BETWEEN %(start_ym)s AND %(end_ym)s
      AND (
          %(search)s::text IS NULL
          OR asset_class ILIKE %(search)s
          OR channel_group ILIKE %(search)s
          OR promo_code ILIKE %(search)s
          OR year_month ILIKE %(search)s
      )
    ORDER BY year_month DESC, fee_actual_idr DESC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_ym": _date_to_ym(start_date),
                "end_ym": _date_to_ym(end_date),
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


def fetch_promo_uplift_series(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    """Seri lengkap dampak promosi bulanan (tanpa LIMIT) untuk grafik dan KPI."""
    _require_mart(roles, "promo_uplift")
    sql = """
    SELECT
        year_month,
        promo_codes,
        is_promo_month,
        new_customers,
        orders,
        active_customers,
        orders_per_active,
        fee_waived_idr
    FROM mart.promo_uplift
    WHERE year_month BETWEEN %(start_ym)s AND %(end_ym)s
    ORDER BY year_month ASC
    """
    return query_df(
        conn,
        sql,
        {
            "start_ym": _date_to_ym(start_date),
            "end_ym": _date_to_ym(end_date),
        },
    )


def fetch_promo_uplift(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
) -> pd.DataFrame:
    _require_mart(roles, "promo_uplift")
    pattern = _like_pattern(search)
    sql = """
    SELECT
        year_month,
        promo_codes,
        is_promo_month,
        new_customers,
        orders,
        active_customers,
        orders_per_active,
        fee_waived_idr,
        count(*) OVER () AS _total_rows
    FROM mart.promo_uplift
    WHERE year_month BETWEEN %(start_ym)s AND %(end_ym)s
      AND (
          %(search)s::text IS NULL
          OR promo_codes ILIKE %(search)s
          OR year_month ILIKE %(search)s
      )
    ORDER BY year_month DESC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_ym": _date_to_ym(start_date),
                "end_ym": _date_to_ym(end_date),
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


def fetch_cohort_retention_curve(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    _require_mart(roles, "churn_cohort")
    sql = """
    SELECT
        months_since_signup::int AS months_since_signup,
        avg(retention_rate) AS retention_rate,
        sum(active_customers) AS active_customers
    FROM mart.churn_cohort
    WHERE activity_month BETWEEN %(start_ym)s AND %(end_ym)s
      AND months_since_signup >= 0
      AND months_since_signup <= 24
    GROUP BY months_since_signup
    ORDER BY months_since_signup ASC
    """
    return query_df(
        conn,
        sql,
        {"start_ym": _date_to_ym(start_date), "end_ym": _date_to_ym(end_date)},
    )


def fetch_churn_cohort_detail(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
) -> pd.DataFrame:
    _require_mart(roles, "churn_cohort")
    pattern = _like_pattern(search)
    sql = """
    SELECT
        cohort_month,
        activity_month,
        months_since_signup::int AS months_since_signup,
        active_customers,
        cohort_size,
        retention_rate,
        count(*) OVER () AS _total_rows
    FROM mart.churn_cohort
    WHERE activity_month BETWEEN %(start_ym)s AND %(end_ym)s
      AND (
          %(search)s::text IS NULL
          OR cohort_month ILIKE %(search)s
          OR activity_month ILIKE %(search)s
      )
    ORDER BY activity_month DESC, cohort_month DESC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_ym": _date_to_ym(start_date),
                "end_ym": _date_to_ym(end_date),
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


# =========================================================================
# Halaman 1: Ringkasan (executive_monthly, brokerage_daily)
# =========================================================================

def fetch_executive_monthly_series(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    """Seri lengkap ringkasan eksekutif bulanan (tanpa LIMIT) untuk grafik dan KPI."""
    _require_mart(roles, "executive_monthly")
    sql = """
    SELECT
        month_end_date_key,
        aum_idr,
        aum_usd,
        usd_idr,
        investors,
        active_customers,
        registered_customers,
        net_cash_flow_idr,
        fee_revenue_idr
    FROM mart.executive_monthly
    WHERE month_end_date_key BETWEEN %(start_k)s AND %(end_k)s
    ORDER BY month_end_date_key ASC
    """
    return query_df(
        conn,
        sql,
        {
            "start_k": _date_to_key(start_date),
            "end_k": _date_to_month_end_key(end_date),
        },
    )


def fetch_executive_monthly(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
) -> pd.DataFrame:
    _require_mart(roles, "executive_monthly")
    pattern = _like_pattern(search)
    sql = """
    SELECT
        month_end_date_key,
        aum_idr,
        aum_usd,
        usd_idr,
        investors,
        active_customers,
        registered_customers,
        net_cash_flow_idr,
        fee_revenue_idr,
        count(*) OVER () AS _total_rows
    FROM mart.executive_monthly
    WHERE month_end_date_key BETWEEN %(start_k)s AND %(end_k)s
      AND (
          %(search)s::text IS NULL
          OR month_end_date_key::text ILIKE %(search)s
      )
    ORDER BY month_end_date_key DESC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_k": _date_to_key(start_date),
                "end_k": _date_to_month_end_key(end_date),
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


def fetch_brokerage_monthly_agg(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    _require_mart(roles, "brokerage_daily")
    sql = """
    SELECT
        to_char(full_date, 'YYYY-MM') AS year_month,
        sum(orders) AS orders,
        sum(filled_orders) AS filled_orders,
        sum(rejected_orders) AS rejected_orders,
        sum(canceled_orders) AS canceled_orders,
        coalesce(sum(filled_value_idr), 0) AS filled_value_idr,
        sum(coalesce(avg_lag_settle_days, 0) * filled_orders) / nullif(sum(filled_orders), 0) AS avg_lag_settle_days
    FROM mart.brokerage_daily
    WHERE full_date BETWEEN %(start_date)s AND %(end_date)s
    GROUP BY 1
    ORDER BY 1 ASC
    """
    return query_df(conn, sql, {"start_date": start_date, "end_date": end_date})


def fetch_etl_layer_counts(conn: Any, roles: Iterable[str]) -> pd.DataFrame:
    """Perbaikan 13 D3: jumlah baris pasti per tabel DW (view agregat sql/dw/75_etl_overview.sql, tanpa data nasabah)."""
    _require_mart(roles, "etl_layer_counts")
    return query_df(conn, "SELECT layer, table_name, row_count FROM mart.etl_layer_counts")


def fetch_brokerage_daily_agg(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    """Perbaikan 12: seri harian nilai dan jumlah order (grafik tunggal Ringkasan varian operasional)."""
    _require_mart(roles, "brokerage_daily")
    sql = """
    SELECT
        full_date,
        sum(orders) AS orders,
        sum(filled_orders) AS filled_orders,
        sum(rejected_orders) AS rejected_orders,
        sum(filled_value_idr) AS filled_value_idr
    FROM mart.brokerage_daily
    WHERE full_date BETWEEN %(start_date)s AND %(end_date)s
    GROUP BY full_date
    ORDER BY full_date ASC
    """
    return query_df(conn, sql, {"start_date": start_date, "end_date": end_date})


def fetch_brokerage_status_by_channel(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    _require_mart(roles, "brokerage_daily")
    sql = """
    SELECT
        channel_group,
        asset_class,
        sum(orders) AS orders,
        sum(filled_orders) AS filled_orders,
        sum(rejected_orders) AS rejected_orders,
        sum(canceled_orders) AS canceled_orders,
        coalesce(sum(filled_value_idr), 0) AS filled_value_idr
    FROM mart.brokerage_daily
    WHERE full_date BETWEEN %(start_date)s AND %(end_date)s
    GROUP BY channel_group, asset_class
    ORDER BY filled_value_idr DESC
    """
    return query_df(conn, sql, {"start_date": start_date, "end_date": end_date})


def fetch_brokerage_detail(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
    channel_group: str | None = None,
) -> pd.DataFrame:
    _require_mart(roles, "brokerage_daily")
    pattern = _like_pattern(search)
    sql = """
    SELECT
        full_date,
        asset_class,
        channel_group,
        side,
        reject_reason,
        orders,
        filled_orders,
        rejected_orders,
        canceled_orders,
        coalesce(filled_value_idr, 0) AS filled_value_idr,
        avg_lag_settle_days,
        count(*) OVER () AS _total_rows
    FROM mart.brokerage_daily
    WHERE full_date BETWEEN %(start_date)s AND %(end_date)s
      AND (%(channel_group)s::text IS NULL OR channel_group = %(channel_group)s)
      AND (
          %(search)s::text IS NULL
          OR asset_class ILIKE %(search)s
          OR channel_group ILIKE %(search)s
          OR side ILIKE %(search)s
          OR reject_reason ILIKE %(search)s
      )
    ORDER BY full_date DESC, filled_value_idr DESC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_date": start_date,
                "end_date": end_date,
                "channel_group": (channel_group or None),
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


# =========================================================================
# Halaman 5: Pasar (market_daily, trade_cube_daily)
# =========================================================================

def fetch_market_daily_series(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    panic_only: bool = False,
    trading_days_only: bool = True,
) -> pd.DataFrame:
    """Seri lengkap pasar harian (tanpa LIMIT) untuk grafik IHSG dan hari panic sell."""
    _require_mart(roles, "market_daily")
    sql = """
    SELECT
        full_date,
        ihsg_close,
        ihsg_return,
        orders,
        sell_orders,
        sell_ratio,
        net_cash_flow_idr,
        is_panic_day
    FROM mart.market_daily
    WHERE full_date BETWEEN %(start_date)s AND %(end_date)s
      AND (NOT %(panic_only)s OR is_panic_day)
      AND (NOT %(trading_days_only)s OR ihsg_close IS NOT NULL)
    ORDER BY full_date ASC
    """
    return query_df(
        conn,
        sql,
        {
            "start_date": start_date,
            "end_date": end_date,
            "panic_only": bool(panic_only),
            "trading_days_only": bool(trading_days_only),
        },
    )


def fetch_market_daily(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    panic_only: bool = False,
    trading_days_only: bool = True,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
) -> pd.DataFrame:
    _require_mart(roles, "market_daily")
    pattern = _like_pattern(search)
    sql = """
    SELECT
        full_date,
        ihsg_close,
        ihsg_return,
        orders,
        sell_orders,
        sell_ratio,
        net_cash_flow_idr,
        is_panic_day,
        count(*) OVER () AS _total_rows
    FROM mart.market_daily
    WHERE full_date BETWEEN %(start_date)s AND %(end_date)s
      AND (NOT %(panic_only)s OR is_panic_day)
      AND (NOT %(trading_days_only)s OR ihsg_close IS NOT NULL)
      AND (
          %(search)s::text IS NULL
          OR full_date::text ILIKE %(search)s
      )
    ORDER BY full_date DESC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_date": start_date,
                "end_date": end_date,
                "panic_only": bool(panic_only),
                "trading_days_only": bool(trading_days_only),
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


def fetch_market_kpis(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    panic_only: bool = False,
) -> dict[str, Any]:
    _require_mart(roles, "market_daily")
    sql = """
    WITH filtered AS (
        SELECT *
        FROM mart.market_daily
        WHERE full_date BETWEEN %(start_date)s AND %(end_date)s
          AND (NOT %(panic_only)s OR is_panic_day)
    ),
    latest AS (
        SELECT ihsg_close
        FROM filtered
        WHERE ihsg_close IS NOT NULL
        ORDER BY full_date DESC
        LIMIT 1
    )
    SELECT
        (SELECT ihsg_close FROM latest) AS latest_ihsg_close,
        count(*) FILTER (WHERE is_panic_day) AS panic_days,
        avg(sell_ratio) AS avg_sell_ratio,
        coalesce(sum(net_cash_flow_idr), 0) AS total_net_cash_idr
    FROM filtered
    """
    return query_one(
        conn,
        sql,
        {"start_date": start_date, "end_date": end_date, "panic_only": bool(panic_only)},
    )


def fetch_market_panic_comparison(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    _require_mart(roles, "market_daily")
    sql = """
    SELECT
        is_panic_day,
        count(*) AS days,
        avg(sell_ratio) AS avg_sell_ratio,
        avg(orders) AS avg_orders,
        avg(net_cash_flow_idr) AS avg_net_cash_flow_idr
    FROM mart.market_daily
    WHERE full_date BETWEEN %(start_date)s AND %(end_date)s
    GROUP BY is_panic_day
    ORDER BY is_panic_day DESC
    """
    return query_df(conn, sql, {"start_date": start_date, "end_date": end_date})


def fetch_trade_cube_sector_agg(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    _require_mart(roles, "trade_cube_daily")
    sql = """
    SELECT
        sector,
        asset_class,
        side,
        sum(trades) AS trades,
        sum(gross_value_idr) AS gross_value_idr,
        sum(fee_idr) AS fee_idr
    FROM mart.trade_cube_daily
    WHERE full_date BETWEEN %(start_date)s AND %(end_date)s
    GROUP BY sector, asset_class, side
    ORDER BY gross_value_idr DESC
    """
    return query_df(conn, sql, {"start_date": start_date, "end_date": end_date})


def fetch_trade_cube_instrument_detail(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
    sector: str | None = None,
) -> pd.DataFrame:
    _require_mart(roles, "trade_cube_daily")
    pattern = _like_pattern(search)
    sql = """
    SELECT
        symbol,
        asset_class,
        sector,
        channel_group,
        side,
        sum(trades) AS trades,
        sum(units) AS units,
        sum(gross_value_idr) AS gross_value_idr,
        sum(fee_idr) AS fee_idr,
        count(*) OVER () AS _total_rows
    FROM mart.trade_cube_daily
    WHERE full_date BETWEEN %(start_date)s AND %(end_date)s
      AND (%(sector)s::text IS NULL OR sector = %(sector)s)
      AND (
          %(search)s::text IS NULL
          OR symbol ILIKE %(search)s
          OR sector ILIKE %(search)s
          OR asset_class ILIKE %(search)s
          OR channel_group ILIKE %(search)s
      )
    GROUP BY symbol, asset_class, sector, channel_group, side
    ORDER BY gross_value_idr DESC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_date": start_date,
                "end_date": end_date,
                "sector": (sector or None),
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


# =========================================================================
# Halaman 6: Kualitas Data dan ETL (audit.etl_batch, audit.dq_result)
# =========================================================================

def fetch_dq_kpis(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    severity: str | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    _require_mart(roles, "audit.etl_batch")
    _require_mart(roles, "audit.dq_result")
    sev = None if not severity or severity == "ALL" else severity
    st_val = None if not status or status == "ALL" else status

    batch_sql = """
    SELECT
        count(*) AS total_batches,
        count(*) FILTER (WHERE status = 'SUCCESS')::numeric / nullif(count(*), 0) AS success_rate
    FROM audit.etl_batch
    WHERE started_at::date BETWEEN %(start_date)s AND %(end_date)s
      AND (%(status)s::text IS NULL OR status = %(status)s)
    """
    b_kpi = query_one(conn, batch_sql, {"start_date": start_date, "end_date": end_date, "status": st_val})

    dq_sql = """
    SELECT
        count(*) FILTER (WHERE r.passed)::numeric / nullif(count(*), 0) AS dq_pass_rate,
        count(*) FILTER (WHERE r.severity = 'CRITICAL' AND NOT r.passed) AS critical_failures
    FROM audit.dq_result r
    JOIN audit.etl_batch b ON b.batch_id = r.batch_id
    WHERE b.started_at::date BETWEEN %(start_date)s AND %(end_date)s
      AND (%(severity)s::text IS NULL OR r.severity = %(severity)s)
      AND (%(status)s::text IS NULL OR b.status = %(status)s)
    """
    d_kpi = query_one(
        conn,
        dq_sql,
        {"start_date": start_date, "end_date": end_date, "severity": sev, "status": st_val},
    )
    return {**b_kpi, **d_kpi}


def fetch_etl_batches_series(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    status: str | None = None,
) -> pd.DataFrame:
    """Seri lengkap riwayat batch ETL (tanpa LIMIT) untuk grafik durasi dan daftar RUNNING."""
    _require_mart(roles, "audit.etl_batch")
    st_val = None if not status or status == "ALL" else status
    sql = """
    SELECT
        batch_id,
        dag_id,
        run_id,
        window_start,
        window_end,
        started_at,
        finished_at,
        CASE WHEN finished_at IS NOT NULL
             THEN round(extract(epoch FROM (finished_at - started_at))::numeric, 2)
        END AS duration_sec,
        CASE WHEN finished_at IS NULL
             THEN round(extract(epoch FROM (now() - started_at))::numeric, 0)
        END AS running_age_sec,
        status
    FROM audit.etl_batch
    WHERE started_at::date BETWEEN %(start_date)s AND %(end_date)s
      AND (%(status)s::text IS NULL OR status = %(status)s)
    ORDER BY batch_id ASC
    """
    return query_df(
        conn,
        sql,
        {
            "start_date": start_date,
            "end_date": end_date,
            "status": st_val,
        },
    )


def fetch_etl_batches(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    status: str | None = None,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
) -> pd.DataFrame:
    _require_mart(roles, "audit.etl_batch")
    st_val = None if not status or status == "ALL" else status
    pattern = _like_pattern(search)
    sql = """
    SELECT
        batch_id,
        dag_id,
        run_id,
        window_start,
        window_end,
        started_at,
        finished_at,
        CASE WHEN finished_at IS NOT NULL
             THEN round(extract(epoch FROM (finished_at - started_at))::numeric, 2)
        END AS duration_sec,
        CASE WHEN finished_at IS NULL
             THEN round(extract(epoch FROM (now() - started_at))::numeric, 0)
        END AS running_age_sec,
        status,
        count(*) OVER () AS _total_rows
    FROM audit.etl_batch
    WHERE started_at::date BETWEEN %(start_date)s AND %(end_date)s
      AND (%(status)s::text IS NULL OR status = %(status)s)
      AND (
          %(search)s::text IS NULL
          OR dag_id ILIKE %(search)s
          OR run_id ILIKE %(search)s
          OR status ILIKE %(search)s
          OR batch_id::text ILIKE %(search)s
      )
    ORDER BY batch_id DESC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_date": start_date,
                "end_date": end_date,
                "status": st_val,
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


def fetch_dq_check_summary(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    severity: str | None = None,
) -> pd.DataFrame:
    _require_mart(roles, "audit.dq_result")
    _require_mart(roles, "audit.etl_batch")
    sev = None if not severity or severity == "ALL" else severity
    sql = """
    SELECT
        r.check_name,
        r.severity,
        count(*) AS runs,
        sum(r.failed_rows) AS failed_rows,
        count(*) FILTER (WHERE NOT r.passed) AS failed_runs
    FROM audit.dq_result r
    JOIN audit.etl_batch b ON b.batch_id = r.batch_id
    WHERE b.started_at::date BETWEEN %(start_date)s AND %(end_date)s
      AND (%(severity)s::text IS NULL OR r.severity = %(severity)s)
    GROUP BY r.check_name, r.severity
    ORDER BY failed_rows DESC, r.check_name ASC
    """
    return query_df(conn, sql, {"start_date": start_date, "end_date": end_date, "severity": sev})


def fetch_dq_results_detail(
    conn: Any,
    roles: Iterable[str],
    start_date: date,
    end_date: date,
    severity: str | None = None,
    search: str | None = None,
    limit: int = MAX_DETAIL_ROWS,
) -> pd.DataFrame:
    _require_mart(roles, "audit.dq_result")
    _require_mart(roles, "audit.etl_batch")
    sev = None if not severity or severity == "ALL" else severity
    pattern = _like_pattern(search)
    sql = """
    SELECT
        r.dq_id,
        r.batch_id,
        r.check_name,
        r.table_name,
        r.severity,
        r.failed_rows,
        r.passed,
        r.checked_at,
        count(*) OVER () AS _total_rows
    FROM audit.dq_result r
    JOIN audit.etl_batch b ON b.batch_id = r.batch_id
    WHERE b.started_at::date BETWEEN %(start_date)s AND %(end_date)s
      AND (%(severity)s::text IS NULL OR r.severity = %(severity)s)
      AND (
          %(search)s::text IS NULL
          OR r.check_name ILIKE %(search)s
          OR r.table_name ILIKE %(search)s
          OR r.severity ILIKE %(search)s
          OR r.batch_id::text ILIKE %(search)s
      )
    ORDER BY r.checked_at DESC, r.dq_id DESC
    LIMIT %(limit)s
    """
    return _extract_detail_df(
        query_df(
            conn,
            sql,
            {
                "start_date": start_date,
                "end_date": end_date,
                "severity": sev,
                "search": pattern,
                "limit": _clamp_limit(limit),
            },
        )
    )


# =========================================================================
# Halaman Pipeline & ETL (Perbaikan 12 butir 5): khusus r_ops
# =========================================================================
# Catatan: jendela "30 hari" dihitung mundur dari run terakhir (max started_at), bukan dari jam
# sekarang, supaya halaman tetap terisi bila presentasi dilakukan beberapa hari setelah run terakhir.

_PIPELINE_QUARANTINE_SQL = (
    "(SELECT coalesce(sum((e.value)::text::bigint), 0) FROM jsonb_each(b.row_counts) e "
    "WHERE left(e.key, 11) = 'quarantine.' AND jsonb_typeof(e.value) = 'number')"
)
_PIPELINE_DUPLICATE_SQL = (
    "(SELECT coalesce(sum((e.value)::text::bigint), 0) FROM jsonb_each(b.row_counts) e "
    "WHERE e.key IN ('quarantine.DUPLICATE_ROW', 'quarantine.DUPLICATE_POSTING') "
    "AND jsonb_typeof(e.value) = 'number')"
)


def fetch_pipeline_status(conn: Any, roles: Iterable[str]) -> dict[str, Any]:
    """Run terakhir (apa pun statusnya) + tanggal data dan keterlambatan dari run SUCCESS terakhir.

    data_until = (window_end run sukses terakhir, WIB) - 1 hari; lag_days = tanggal selesai (WIB) - data_until.
    """
    _require_mart(roles, "audit.etl_batch")
    _require_mart(roles, "audit.dq_result")
    sql = """
    WITH last_run AS (
        SELECT batch_id, run_id, window_start, window_end, started_at, finished_at, status,
               round(extract(epoch FROM (coalesce(finished_at, now()) - started_at))::numeric, 0) AS elapsed_sec
        FROM audit.etl_batch
        ORDER BY batch_id DESC
        LIMIT 1
    ),
    last_ok AS (
        SELECT window_end, finished_at
        FROM audit.etl_batch
        WHERE status = 'SUCCESS'
        ORDER BY batch_id DESC
        LIMIT 1
    )
    SELECT
        l.batch_id, l.run_id, l.window_start, l.window_end, l.started_at, l.finished_at, l.status,
        l.elapsed_sec,
        (SELECT (o.window_end AT TIME ZONE 'Asia/Jakarta')::date - 1 FROM last_ok o) AS data_until,
        (SELECT (o.finished_at AT TIME ZONE 'Asia/Jakarta')::date
                - ((o.window_end AT TIME ZONE 'Asia/Jakarta')::date - 1) FROM last_ok o) AS lag_days,
        (SELECT count(*) FROM audit.dq_result r
          WHERE r.batch_id = l.batch_id AND NOT r.passed AND r.severity = 'CRITICAL') AS crit_failed_last,
        (SELECT count(*) FROM audit.dq_result r
          WHERE r.batch_id = l.batch_id AND NOT r.passed AND r.severity = 'WARN') AS warn_failed_last
    FROM last_run l
    """
    return query_one(conn, sql)


def fetch_pipeline_kpis_30d(conn: Any, roles: Iterable[str]) -> dict[str, Any]:
    """Ringkasan 30 hari terakhir (dihitung dari run terakhir): rasio sukses, CRITICAL gagal, karantina."""
    _require_mart(roles, "audit.etl_batch")
    _require_mart(roles, "audit.dq_result")
    sql = f"""
    WITH anchor AS (SELECT max(started_at) AS max_start FROM audit.etl_batch),
    win AS (
        SELECT b.*
        FROM audit.etl_batch b, anchor a
        WHERE b.started_at > a.max_start - interval '30 days'
    )
    SELECT
        count(*) AS runs_30d,
        count(*) FILTER (WHERE status = 'SUCCESS')::numeric
            / nullif(count(*) FILTER (WHERE status <> 'RUNNING'), 0) AS success_rate_30d,
        (SELECT count(*) FROM audit.dq_result r
          WHERE r.batch_id IN (SELECT batch_id FROM win) AND r.severity = 'CRITICAL' AND NOT r.passed)
            AS crit_failed_30d,
        (SELECT coalesce(sum({_PIPELINE_QUARANTINE_SQL}), 0) FROM win b) AS quarantine_rows_30d
    FROM win
    """
    return query_one(conn, sql)


def fetch_pipeline_history_series(conn: Any, roles: Iterable[str], limit: int = 30) -> pd.DataFrame:
    """30 batch terakhir: jendela, status, durasi, dan jumlah baris karantina dari row_counts."""
    _require_mart(roles, "audit.etl_batch")
    sql = f"""
    SELECT
        b.batch_id,
        b.run_id,
        b.window_start,
        b.window_end,
        b.status,
        b.started_at,
        CASE WHEN b.finished_at IS NOT NULL
             THEN round(extract(epoch FROM (b.finished_at - b.started_at))::numeric, 0)
        END AS duration_sec,
        {_PIPELINE_QUARANTINE_SQL} AS quarantine_rows,
        {_PIPELINE_DUPLICATE_SQL} AS duplicate_rows
    FROM audit.etl_batch b
    ORDER BY b.batch_id DESC
    LIMIT %(limit)s
    """
    return query_df(conn, sql, {"limit": max(1, min(int(limit), 30))})


def fetch_pipeline_volume(conn: Any, roles: Iterable[str]) -> pd.DataFrame:
    """Baris fakta per batch (view mart.pipeline_volume, 30 batch terakhir). Query ~3 detik: cache di UI."""
    _require_mart(roles, "pipeline_volume")
    return query_df(
        conn,
        "SELECT batch_id, fact_name, row_count FROM mart.pipeline_volume ORDER BY batch_id DESC, fact_name",
    )


def fetch_dq_results_for_batch(conn: Any, roles: Iterable[str], batch_id: int) -> pd.DataFrame:
    """Semua hasil check DQ untuk satu batch (biasanya batch terakhir)."""
    _require_mart(roles, "audit.dq_result")
    sql = """
    SELECT r.check_name, r.table_name, r.severity, r.failed_rows, r.passed
    FROM audit.dq_result r
    WHERE r.batch_id = %(batch_id)s
    ORDER BY r.dq_id
    """
    return query_df(conn, sql, {"batch_id": int(batch_id)})


def fetch_dq_summary_30d(conn: Any, roles: Iterable[str]) -> pd.DataFrame:
    """Ringkasan check DQ 30 hari terakhir (dihitung dari run terakhir) per check dan tabel."""
    _require_mart(roles, "audit.dq_result")
    _require_mart(roles, "audit.etl_batch")
    sql = """
    WITH anchor AS (SELECT max(started_at) AS max_start FROM audit.etl_batch)
    SELECT
        r.check_name,
        r.table_name,
        r.severity,
        count(*) AS runs,
        count(*) FILTER (WHERE NOT r.passed) AS failed_runs,
        sum(r.failed_rows) AS failed_rows
    FROM audit.dq_result r
    JOIN audit.etl_batch b ON b.batch_id = r.batch_id
    CROSS JOIN anchor a
    WHERE b.started_at > a.max_start - interval '30 days'
    GROUP BY r.check_name, r.table_name, r.severity
    ORDER BY r.check_name, r.table_name
    """
    return query_df(conn, sql)
