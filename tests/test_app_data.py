"""Unit & integration test (mock DW + Streamlit AppTest) untuk qb/app/data.py dan seluruh 6 halaman."""
from __future__ import annotations

import ast
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from qb.app.charts import build_batch_duration_figure, robust_duration_axis, split_batches_by_completion
import qb.app.data as app_data
from qb.app.data import (
    DataAccessError,
    detail_total_rows,
    fetch_compliance_alerts_detail,
    fetch_compliance_kpis,
    fetch_compliance_monthly_summary,
    fetch_compliance_rule_options,
    fetch_dq_kpis,
    fetch_executive_monthly,
    fetch_executive_monthly_series,
    fetch_fee_detail,
    fetch_market_daily,
    fetch_market_daily_series,
    fetch_market_kpis,
    fetch_portfolio_customer_detail,
)
from qb.app.i18n import fmt_duration
from qb.app.pages_registry import ROLE_MARTS, can_access_mart
from qb.app.theme import get_palette

ROOT = Path(__file__).resolve().parents[1]

DEMO_USERS: dict[str, str] = {
    "u_exec": "r_exec",
    "u_ops": "r_ops",
    "u_finance": "r_finance",
    "u_marketing": "r_marketing",
    "u_risk": "r_risk",
    "u_compliance": "r_compliance",
}


class MockGrantEnforcingConn:
    """Koneksi DB tiruan yang menegakkan GRANT per peran (70_grants_rls + 71_app_users) dan RLS AML."""

    def __init__(self, username: str, role: str):
        self.username = username
        self.role = role
        self.closed = False
        self.autocommit = False
        self.queries: list[str] = []
        self._last_cols: list[str] = []
        self._last_rows: list[tuple] = []

    def commit(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    @property
    def description(self):
        return [SimpleNamespace(name=c) for c in self._last_cols]

    def fetchone(self):
        return self._last_rows[0] if self._last_rows else None

    def fetchall(self):
        return list(self._last_rows)

    def execute(self, sql: str, params: dict | None = None):
        params = params or {}
        norm = " ".join(sql.split())
        self.queries.append(norm)

        if "SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY" in norm:
            self._last_cols, self._last_rows = [], []
            return self

        if "FROM pg_roles u" in norm:
            self._last_cols = ["db_user", "is_privileged", "member_roles"]
            self._last_rows = [(self.username, False, [self.role])]
            return self

        # Tegakkan GRANT tabel mart.* dan audit.* sesuai peran aktif
        allowed = ROLE_MARTS[self.role]
        for m in re.findall(r"\bmart\.([a-z_]+)\b", norm):
            if m not in allowed:
                raise RuntimeError(f"permission denied for relation mart.{m} (role={self.role})")
        for a in re.findall(r"\baudit\.([a-z_]+)\b", norm):
            if f"audit.{a}" not in allowed:
                raise RuntimeError(f"permission denied for relation audit.{a} (role={self.role})")

        self._dispatch(norm, params)
        return self

    def _dispatch(self, norm: str, params: dict) -> None:
        if "FROM mart.etl_layer_counts" in norm:
            self._last_cols = ["layer", "table_name", "row_count"]
            self._last_rows = [("int", "orders", 1861994), ("edw", "fact_order", 1861994), ("mart", "fee_revenue", 1500)]
            return
        # 1. Query batas tanggal (min/max) & span batch DQ
        if "AS run_min" in norm:
            self._last_cols = ["total_batches", "run_min", "run_max", "window_min", "window_max"]
            self._last_rows = [(52, date(2025, 1, 1), date(2025, 4, 30), date(2024, 12, 1), date(2025, 4, 30))]
            return
        if "min(month_end_date_key)" in norm:
            self._last_cols = ["min_k", "max_k"]
            self._last_rows = [(20250131, 20250430)]
            return
        if "min(full_date)" in norm or "min(alert_date)" in norm or "min(started_at::date)" in norm:
            self._last_cols = ["min_d", "max_d"]
            self._last_rows = [(date(2025, 1, 1), date(2025, 4, 30))]
            return
        if "min(year_month)" in norm or "min(activity_month)" in norm:
            self._last_cols = ["min_ym", "max_ym"]
            self._last_rows = [("2025-01", "2025-04")]
            return

        # 2. Compliance alerts (dengan simulasi RLS PostgreSQL!)
        if "FROM mart.compliance_alerts" in norm:
            raw_alerts = [
                (10, date(2025, 3, 15), "STRUCTURING", "AML", 1001, Decimal("540000000.00"), "3 top-up dalam 7 hari"),
                (11, date(2025, 3, 20), "PASS_THROUGH", "AML", 1002, Decimal("180000000.00"), "Top-up ditarik 12 jam"),
                (12, date(2025, 4, 10), "REPEATED_MISMATCH", "NORMAL", 1003, Decimal("25000000.00"), "4 order tidak sesuai"),
            ]
            # PostgreSQL RLS: r_risk hanya melihat sensitivity <> 'AML'
            if self.role != "r_compliance":
                raw_alerts = [r for r in raw_alerts if r[3] != "AML"]

            if "SELECT DISTINCT rule_code" in norm:
                self._last_cols = ["rule_code"]
                self._last_rows = [(r,) for r in sorted({row[2] for row in raw_alerts})]
                return

            rules = set(params.get("rules") or ["STRUCTURING", "PASS_THROUGH", "REPEATED_MISMATCH"])
            raw_alerts = [r for r in raw_alerts if r[2] in rules]

            if "GROUP BY 1, 2" in norm:
                grouped: dict[tuple[str, str], list[int]] = {}
                for row in raw_alerts:
                    key = (row[1].strftime("%Y-%m"), row[2])
                    grouped.setdefault(key, []).append(row[4])
                self._last_cols = ["year_month", "rule_code", "alerts", "customers"]
                self._last_rows = [
                    (ym, rule, len(cids), len(set(cids)))
                    for (ym, rule), cids in sorted(grouped.items())
                ]
            elif "count(*) AS total_alerts" in norm:
                self._last_cols = ["total_alerts", "affected_customers", "total_amount_idr"]
                tot_amt = sum((r[5] for r in raw_alerts), Decimal("0.00"))
                uniq_c = len({r[4] for r in raw_alerts})
                self._last_rows = [(len(raw_alerts), uniq_c, tot_amt)]
            else:
                self._last_cols = ["alert_id", "alert_date", "rule_code", "sensitivity", "customer_id", "amount_idr", "detail"]
                self._last_rows = raw_alerts
            return

        if "FROM mart.compliance_alert_summary" in norm:
            rows = [
                ("2025-03", "STRUCTURING", 1, 1),
                ("2025-03", "PASS_THROUGH", 1, 1),
                ("2025-04", "REPEATED_MISMATCH", 5, 5),
            ]
            rules = set(params.get("rules") or [])
            rows = [r for r in rows if r[1] in rules]
            self._last_cols = ["year_month", "rule_code", "alerts", "customers"]
            self._last_rows = rows
            return

        if "FROM mart.suitability_mismatch" in norm:
            if "coalesce(sum(mismatch_orders), 0) AS mismatch_orders" in norm and "GROUP BY" not in norm:
                self._last_cols = ["mismatch_orders", "override_orders"]
                self._last_rows = [(14, 3)]
            elif "GROUP BY year_month" in norm:
                self._last_cols = ["year_month", "buy_orders", "mismatch_orders", "mismatch_with_override", "mismatch_value_idr"]
                self._last_rows = [
                    ("2025-03", 120, 6, 1, Decimal("32000000.00")),
                    ("2025-04", 145, 8, 2, Decimal("41000000.00")),
                ]
            else:
                self._last_cols = [
                    "year_month", "risk_profile", "asset_class", "instrument_risk_level",
                    "buy_orders", "mismatch_orders", "mismatch_with_override", "mismatch_value_idr",
                ]
                self._last_rows = [
                    ("2025-04", "konservatif", "SAHAM", 4, 50, 8, 2, Decimal("41000000.00")),
                ]
            return

        # 3. Portfolio marts
        if "FROM mart.portfolio_performance_customer" in norm:
            self._last_cols = [
                "month_end_date_key", "customer_id", "mv_begin", "mv_end", "net_flow_idr",
                "return_m", "return_12m", "sharpe_12m", "vol_12m_annualized", "drawdown_from_12m_peak",
            ]
            self._last_rows = [
                (20250430, 1001, Decimal("10000000"), Decimal("10500000"), Decimal("0"),
                 Decimal("0.050000"), None, None, None, Decimal("-0.030000")),
            ]
            return

        if "FROM mart.portfolio_performance" in norm:
            self._last_cols = [
                "month_end_date_key", "risk_profile", "customers", "return_m_p25", "return_m_median",
                "return_m_p75", "share_positive", "sharpe_12m_median", "drawdown_median", "ihsg_return_m",
            ]
            self._last_rows = [
                (20250331, "moderat", 4500, -0.01, 0.018, 0.042, 0.64, 0.72, -0.021, 0.011),
                (20250430, "agresif", 4800, -0.02, 0.025, 0.061, 0.68, 0.85, -0.034, 0.015),
            ]
            return

        if "FROM mart.risk_concentration" in norm:
            if "JOIN latest l" in norm:
                self._last_cols = [
                    "month_end_date_key", "symbol", "asset_class", "sector",
                    "market_value_idr", "share_of_aum", "holders", "vol_annualized",
                ]
                self._last_rows = [
                    (20250430, "BBCA", "SAHAM", "Keuangan", Decimal("120000000000.00"), 0.142, 8200, 0.19),
                    (20250430, "BNT-PU", "REKSA_DANA", "PASAR_UANG", Decimal("85000000000.00"), 0.101, 6100, 0.01),
                ]
            else:
                self._last_cols = [
                    "month_end_date_key", "symbol", "asset_class", "sector",
                    "market_value_idr", "share_of_aum", "holders", "rank_in_month", "vol_annualized",
                ]
                self._last_rows = [
                    (20250430, "BBCA", "SAHAM", "Keuangan", Decimal("120000000000.00"), 0.142, 8200, 1, 0.19),
                ]
            return

        if "FROM mart.customer_concentration" in norm:
            self._last_cols = ["month_end_date_key", "risk_profile", "customers", "customers_over_50pct", "share_over_50pct"]
            self._last_rows = [
                (20250331, "konservatif", 9000, 5100, Decimal("0.5667")),
                (20250430, "agresif", 15000, 6300, Decimal("0.4200")),
            ]
            return

        # 4. Fee, Promo, Cohort
        if "FROM mart.fee_revenue" in norm:
            if "GROUP BY year_month" in norm:
                self._last_cols = [
                    "year_month", "trades", "gross_value_idr", "fee_actual_idr", "fee_expected_idr",
                    "fee_waived_idr", "fee_variance_idr", "trades_with_variance", "tax_idr",
                ]
                self._last_rows = [
                    ("2025-03", 12000, Decimal("95000000000"), Decimal("141000000"), Decimal("145000000"),
                     Decimal("4000000"), Decimal("0"), 0, Decimal("35000000")),
                    ("2025-04", 13200, Decimal("98000000000"), Decimal("138000000"), Decimal("142000000"),
                     Decimal("3800000"), Decimal("200000"), 4, Decimal("36000000")),
                ]
            elif "GROUP BY channel_group, asset_class" in norm:
                self._last_cols = ["channel_group", "asset_class", "trades", "gross_value_idr", "fee_actual_idr", "fee_waived_idr"]
                self._last_rows = [
                    ("MOBILE", "SAHAM", 9500, Decimal("75000000000"), Decimal("112000000"), Decimal("3000000")),
                    ("WEB", "SAHAM", 2500, Decimal("20000000000"), Decimal("29000000"), Decimal("800000")),
                ]
            else:
                self._last_cols = [
                    "year_month", "asset_class", "side", "channel_group", "promo_code", "trades",
                    "gross_value_idr", "fee_actual_idr", "fee_expected_idr", "fee_waived_idr",
                    "fee_variance_idr", "trades_with_variance", "tax_idr",
                ]
                self._last_rows = [
                    ("2025-04", "SAHAM", "BUY", "MOBILE", "NONE", 5100, Decimal("41000000000"),
                     Decimal("61500000"), Decimal("61500000"), Decimal("0"), Decimal("0"), 0, Decimal("0")),
                ]
            return

        if "FROM mart.promo_uplift" in norm:
            self._last_cols = [
                "year_month", "promo_codes", "is_promo_month", "new_customers",
                "orders", "active_customers", "orders_per_active", "fee_waived_idr",
            ]
            self._last_rows = [
                ("2025-03", "-", False, 540, 42000, 21000, Decimal("2.000"), Decimal("0")),
                ("2025-04", "GAJIAN50", True, 920, 51000, 23000, Decimal("2.217"), Decimal("12500000")),
            ]
            return

        if "FROM mart.churn_cohort" in norm:
            if "GROUP BY months_since_signup" in norm:
                self._last_cols = ["months_since_signup", "retention_rate", "active_customers"]
                self._last_rows = [(0, 1.0, 1200), (1, 0.58, 696), (3, 0.44, 528)]
            else:
                self._last_cols = [
                    "cohort_month", "activity_month", "months_since_signup",
                    "active_customers", "cohort_size", "retention_rate",
                ]
                self._last_rows = [("2025-01", "2025-04", 3, 528, 1200, Decimal("0.4400"))]
            return

        # 5. Executive & Brokerage
        if "FROM mart.executive_monthly" in norm:
            self._last_cols = [
                "month_end_date_key", "aum_idr", "aum_usd", "usd_idr", "investors",
                "active_customers", "registered_customers", "net_cash_flow_idr", "fee_revenue_idr",
            ]
            self._last_rows = [
                (20250331, Decimal("797958167997.09"), Decimal("47962863.98"), Decimal("16637.00"),
                 38042, 21498, 47995, Decimal("-13591415000.00"), Decimal("141175723.06")),
                (20250430, Decimal("843651574102.15"), Decimal("50761225.88"), Decimal("16620.00"),
                 37662, 21110, 48499, Decimal("15200000000.00"), Decimal("138122250.82")),
            ]
            return

        if "FROM mart.brokerage_daily" in norm:
            if "to_char(full_date, 'YYYY-MM')" in norm:
                self._last_cols = [
                    "year_month", "orders", "filled_orders", "rejected_orders",
                    "canceled_orders", "filled_value_idr", "avg_lag_settle_days",
                ]
                self._last_rows = [("2025-04", 42000, 39500, 1200, 1300, Decimal("92000000000"), Decimal("1.85"))]
            elif "GROUP BY full_date" in norm:
                self._last_cols = ["full_date", "orders", "filled_orders", "rejected_orders", "filled_value_idr"]
                self._last_rows = [
                    (date(2025, 4, 29), 1500, 1425, 35, Decimal("3100000000")),
                    (date(2025, 4, 30), 1400, 1330, 30, Decimal("3200000000")),
                ]
            elif "GROUP BY channel_group, asset_class" in norm:
                self._last_cols = [
                    "channel_group", "asset_class", "orders", "filled_orders",
                    "rejected_orders", "canceled_orders", "filled_value_idr",
                ]
                self._last_rows = [("MOBILE", "SAHAM", 30000, 28500, 700, 800, Decimal("70000000000"))]
            else:
                self._last_cols = [
                    "full_date", "asset_class", "channel_group", "side", "reject_reason",
                    "orders", "filled_orders", "rejected_orders", "canceled_orders",
                    "filled_value_idr", "avg_lag_settle_days",
                ]
                self._last_rows = [
                    (date(2025, 4, 30), "SAHAM", "MOBILE", "BUY", "-", 1400, 1320, 30, 50, Decimal("3200000000"), Decimal("2.0")),
                ]
            return

        # 6. Market & Trade Cube
        if "FROM mart.market_daily" in norm:
            if "latest_ihsg_close" in norm:
                self._last_cols = ["latest_ihsg_close", "panic_days", "avg_sell_ratio", "total_net_cash_idr"]
                self._last_rows = [(Decimal("7125.40"), 2, Decimal("0.3412"), Decimal("8400000000.00"))]
            elif "GROUP BY is_panic_day" in norm:
                self._last_cols = ["is_panic_day", "days", "avg_sell_ratio", "avg_orders", "avg_net_cash_flow_idr"]
                self._last_rows = [
                    (True, 2, Decimal("0.6200"), Decimal("2900"), Decimal("-4200000000")),
                    (False, 38, Decimal("0.3100"), Decimal("1800"), Decimal("350000000")),
                ]
            else:
                self._last_cols = [
                    "full_date", "ihsg_close", "ihsg_return", "orders",
                    "sell_orders", "sell_ratio", "net_cash_flow_idr", "is_panic_day",
                ]
                self._last_rows = [
                    (date(2025, 4, 8), Decimal("6810.20"), Decimal("-0.0385"), 2950, 1840, Decimal("0.6237"), Decimal("-4500000000"), True),
                    (date(2025, 4, 30), Decimal("7125.40"), Decimal("0.0085"), 1850, 580, Decimal("0.3135"), Decimal("620000000"), False),
                ]
            return

        if "FROM mart.trade_cube_daily" in norm:
            if "GROUP BY sector, asset_class, side" in norm:
                self._last_cols = ["sector", "asset_class", "side", "trades", "gross_value_idr", "fee_idr"]
                self._last_rows = [
                    ("Keuangan", "SAHAM", "BUY", 8400, Decimal("48000000000"), Decimal("72000000")),
                    ("Keuangan", "SAHAM", "SELL", 7100, Decimal("41000000000"), Decimal("102500000")),
                ]
            else:
                self._last_cols = [
                    "symbol", "asset_class", "sector", "channel_group", "side",
                    "trades", "units", "gross_value_idr", "fee_idr",
                ]
                self._last_rows = [
                    ("BBCA", "SAHAM", "Keuangan", "MOBILE", "BUY", 4200, Decimal("4500000"), Decimal("42000000000"), Decimal("63000000")),
                ]
            return

        # 7. Audit ETL & DQ
        # 7a. Perbaikan 12 butir 5: halaman Pipeline & ETL
        if "AS crit_failed_last" in norm:
            self._last_cols = [
                "batch_id", "run_id", "window_start", "window_end", "started_at", "finished_at", "status",
                "elapsed_sec", "data_until", "lag_days", "crit_failed_last", "warn_failed_last",
            ]
            self._last_rows = [
                (102, "manual__2025-05-01", datetime(2025, 4, 30, 0, 0), datetime(2025, 5, 1, 0, 0),
                 datetime(2025, 5, 1, 1, 0, 0), None, "RUNNING", Decimal("9000"), date(2025, 4, 29), 1, 0, 1),
            ]
            return
        if "AS success_rate_30d" in norm:
            self._last_cols = ["runs_30d", "success_rate_30d", "crit_failed_30d", "quarantine_rows_30d"]
            self._last_rows = [(30, Decimal("0.9667"), 0, Decimal("12"))]
            return
        if "AS quarantine_rows" in norm:
            self._last_cols = [
                "batch_id", "run_id", "window_start", "window_end", "status", "started_at",
                "duration_sec", "quarantine_rows", "duplicate_rows",
            ]
            self._last_rows = [
                (102, "manual__2025-05-01", datetime(2025, 4, 30, 0, 0), datetime(2025, 5, 1, 0, 0), "RUNNING",
                 datetime(2025, 5, 1, 1, 0, 0), None, 0, 0),
                (101, "scheduled__2025-04-30", datetime(2025, 4, 29, 0, 0), datetime(2025, 4, 30, 0, 0), "SUCCESS",
                 datetime(2025, 4, 30, 1, 0, 0), Decimal("42"), 5, 1),
            ]
            return
        if "FROM mart.pipeline_volume" in norm:
            self._last_cols = ["batch_id", "fact_name", "row_count"]
            self._last_rows = [(101, "fact_order", 2154), (101, "fact_trade", 1700)]
            return
        if "WHERE r.batch_id = %(batch_id)s" in norm:
            self._last_cols = ["check_name", "table_name", "severity", "failed_rows", "passed"]
            self._last_rows = [
                ("recon_orders", "int.orders", "CRITICAL", 0, True),
                ("negative_units", "edw.fact_portfolio_monthly", "WARN", 58, False),
                ("order_punya_nasabah", "int.orders", "WARN", 0, True),
            ]
            return
        if "GROUP BY r.check_name, r.table_name, r.severity" in norm:
            self._last_cols = ["check_name", "table_name", "severity", "runs", "failed_runs", "failed_rows"]
            self._last_rows = [
                ("recon_orders", "int.orders", "CRITICAL", 30, 0, 0),
                ("price_stale_3d", "int.market_price_daily", "WARN", 30, 1, 3),
            ]
            return

        if "FROM audit.etl_batch" in norm and "JOIN audit.dq_result" not in norm and "FROM audit.dq_result" not in norm:
            if "count(*) AS total_batches" in norm:
                self._last_cols = ["total_batches", "success_rate"]
                self._last_rows = [(30, Decimal("0.9667"))]
            else:
                self._last_cols = [
                    "batch_id", "dag_id", "run_id", "window_start", "window_end",
                    "started_at", "finished_at", "duration_sec", "running_age_sec", "status",
                ]
                self._last_rows = [
                    (101, "qb_daily", "scheduled__2025-04-30", datetime(2025, 4, 29, 0, 0), datetime(2025, 4, 30, 0, 0),
                     datetime(2025, 4, 30, 1, 0, 0), datetime(2025, 4, 30, 1, 0, 42), Decimal("42.00"), None, "SUCCESS"),
                    (102, "qb_daily", "manual__2025-05-01", datetime(2025, 4, 30, 0, 0), datetime(2025, 5, 1, 0, 0),
                     datetime(2025, 5, 1, 1, 0, 0), None, None, Decimal("1500000"), "RUNNING"),
                ]
            return

        if "FROM audit.dq_result" in norm:
            if "dq_pass_rate" in norm:
                self._last_cols = ["dq_pass_rate", "critical_failures"]
                self._last_rows = [(Decimal("0.9920"), 0)]
            elif "GROUP BY r.check_name, r.severity" in norm:
                self._last_cols = ["check_name", "severity", "runs", "failed_rows", "failed_runs"]
                self._last_rows = [
                    ("recon_orders", "CRITICAL", 30, 0, 0),
                    ("quarantine_by_reason.INVALID_PRICE", "WARN", 30, 4, 0),
                ]
            else:
                self._last_cols = [
                    "dq_id", "batch_id", "check_name", "table_name",
                    "severity", "failed_rows", "passed", "checked_at",
                ]
                self._last_rows = [
                    (501, 101, "recon_orders", "int.orders", "CRITICAL", 0, True, datetime(2025, 4, 30, 1, 0, 40)),
                ]
            return

        raise AssertionError(f"Query belum ditangani di MockGrantEnforcingConn: {norm}")


def test_data_module_has_no_streamlit_import_and_is_readonly_safe_sql():
    src = (ROOT / "qb/app/data.py").read_text()
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("streamlit"), "qb/app/data.py dilarang mengimpor streamlit"
        elif isinstance(node, ast.ImportFrom):
            assert not (node.module or "").startswith("streamlit"), "qb/app/data.py dilarang mengimpor streamlit"

    # Pastikan tidak ada DML/DDL di string SQL data.py dan aman dari '%' liar untuk psycopg 3
    forbidden_dml = re.compile(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE)\b", re.I)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "SELECT" in node.value.upper():
            assert not forbidden_dml.search(node.value), f"Ditemukan kata kunci non-SELECT di data.py: {node.value}"
            stripped_pct = node.value.replace("%(", "")
            assert "%" not in stripped_pct, f"Karakter '%' mentah ditemukan di SQL psycopg: {node.value}"


def test_sql_71_app_users_follows_security_rules():
    sql = (ROOT / "sql/dw/71_app_users.sql").read_text()
    for user in ("u_risk", "u_exec", "u_ops"):
        assert user in sql
    assert ":'demo_pw'" in sql
    assert "audit.etl_batch" in sql and "audit.dq_result" in sql
    assert "TO r_ops" in sql
    # Pastikan tidak memberi GRANT pada dq_quarantine dan tidak ada password hardcoded
    assert "GRANT SELECT ON audit.dq_quarantine" not in sql
    assert "GRANT SELECT ON ALL TABLES IN SCHEMA audit" not in sql
    assert "REVOKE SELECT ON mart.compliance_alert_summary FROM r_risk" in sql


def test_rls_and_anti_tipping_off_between_risk_and_compliance():
    d1, d2 = date(2025, 1, 1), date(2025, 4, 30)

    risk_conn = MockGrantEnforcingConn("u_risk", "r_risk")
    comp_conn = MockGrantEnforcingConn("u_compliance", "r_compliance")

    # r_risk tidak punya akses ke compliance_alert_summary (MV tanpa RLS)
    assert not can_access_mart(["r_risk"], "compliance_alert_summary")
    assert fetch_compliance_rule_options(risk_conn, ["r_risk"]) == ["REPEATED_MISMATCH"]

    # u_risk tidak pernah melihat alert AML di detail, summary, maupun KPI
    risk_alerts = fetch_compliance_alerts_detail(risk_conn, ["r_risk"], d1, d2)
    assert list(risk_alerts["rule_code"]) == ["REPEATED_MISMATCH"]
    assert "AML" not in set(risk_alerts["sensitivity"])

    risk_sum = fetch_compliance_monthly_summary(risk_conn, ["r_risk"], d1, d2)
    assert list(risk_sum["rule_code"]) == ["REPEATED_MISMATCH"]
    assert not any("compliance_alert_summary" in q for q in risk_conn.queries)

    risk_kpi = fetch_compliance_kpis(risk_conn, ["r_risk"], d1, d2)
    assert risk_kpi["total_alerts"] == 1

    # u_compliance melihat ketiganya termasuk AML (STRUCTURING dan PASS_THROUGH)
    assert fetch_compliance_rule_options(comp_conn, ["r_compliance"]) == [
        "PASS_THROUGH",
        "REPEATED_MISMATCH",
        "STRUCTURING",
    ]
    comp_sum = fetch_compliance_monthly_summary(comp_conn, ["r_compliance"], d1, d2)
    assert set(comp_sum["rule_code"]) == {"STRUCTURING", "PASS_THROUGH", "REPEATED_MISMATCH"}

    comp_alerts = fetch_compliance_alerts_detail(comp_conn, ["r_compliance"], d1, d2)
    assert set(comp_alerts["rule_code"]) == {"STRUCTURING", "PASS_THROUGH", "REPEATED_MISMATCH"}
    assert "AML" in set(comp_alerts["sensitivity"])

    comp_kpi = fetch_compliance_kpis(comp_conn, ["r_compliance"], d1, d2)
    assert comp_kpi["total_alerts"] == 3


def test_role_permission_checks_and_friendly_db_errors():
    d1, d2 = date(2025, 1, 1), date(2025, 4, 30)
    mkt_conn = MockGrantEnforcingConn("u_marketing", "r_marketing")

    with pytest.raises(PermissionError):
        fetch_portfolio_customer_detail(mkt_conn, ["r_marketing"], d1, d2)
    with pytest.raises(PermissionError):
        fetch_dq_kpis(mkt_conn, ["r_marketing"], d1, d2)
    with pytest.raises(PermissionError):
        fetch_fee_detail(mkt_conn, ["r_marketing"], d1, d2)
    with pytest.raises(PermissionError):
        fetch_executive_monthly(mkt_conn, ["r_marketing"], d1, d2)

    class _BrokenConn:
        def cursor(self):
            raise RuntimeError("FATAL: password=rahasia connection refused")

    with pytest.raises(DataAccessError) as exc_info:
        fetch_market_kpis(_BrokenConn(), ["r_ops"], d1, d2)
    assert "rahasia" not in str(exc_info.value)


def _make_connector():
    def _connect(_cfg, username: str, password: str):
        if username not in DEMO_USERS or password != "valid_pw":
            raise RuntimeError("invalid credentials")
        return MockGrantEnforcingConn(username, DEMO_USERS[username])

    return _connect


def test_streamlit_apptest_all_six_roles_pages_rls_and_state_persistence():
    expected_pages = {
        "u_exec": ["sources", "etl_process", "overview", "portfolio", "fee", "market"],
        "u_ops": ["sources", "etl_process", "overview", "market", "pipeline"],
        "u_finance": ["sources", "etl_process", "overview", "fee"],
        "u_marketing": ["sources", "etl_process", "portfolio", "fee", "market"],
        "u_risk": ["sources", "etl_process", "portfolio", "compliance"],
        "u_compliance": ["sources", "etl_process", "portfolio", "compliance"],
    }

    for user, exp_pages in expected_pages.items():
        at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
        at.session_state["_test_connect_fn"] = _make_connector()
        at.run()
        assert not at.exception

        # Isi form login
        at.text_input(key="login_username").set_value(user)
        at.text_input(key="login_password").set_value("valid_pw")
        at.button[0].click()
        at.run()
        assert not at.exception, f"Gagal login untuk {user}: {at.exception}"

        from qb.app.i18n import t

        nav_btns = [b for b in at.sidebar.button if (b.key or "").startswith("nav_")]
        assert [b.key for b in nav_btns] == [f"nav_{p}" for p in exp_pages]
        assert [b.label for b in nav_btns] == [t(f"page.{p}", lang="id") for p in exp_pages]
        assert list(at.sidebar.selectbox(key="lang").options) == ["Indonesia", "English"]

        # Kunjungi setiap halaman yang diizinkan dan pastikan 4 KPI + bebas exception
        for page_key in exp_pages:
            at.sidebar.button(key=f"nav_{page_key}").click()
            at.run()
            assert not at.exception, f"Exception pada {user} -> {page_key}: {at.exception}"
            assert at.session_state["active_page"] == page_key
            kpi_cards = [m.value for m in at.markdown if 'class="qb-kpi-card' in m.value]
            # Halaman penjelasan (Sumber Data & Model, Proses ETL) tanpa kartu KPI
            exp_kpis = 0 if page_key in ("sources", "etl_process") else 4
            assert len(kpi_cards) == exp_kpis, f"Jumlah KPI bukan {exp_kpis} di {user}->{page_key}"

            # Khusus halaman compliance: verifikasi u_risk tidak pernah menampilkan AML
            if page_key == "compliance":
                # Perbaikan 9 butir 4: tag berlabel bahasa, nilai tetap kode aturan
                rule_opts = list(at.multiselect(key="comp_rules").value)
                rule_labels = list(at.multiselect(key="comp_rules").options)
                assert all(lbl in {"Structuring", "Pass-through", "Repeated mismatch"} for lbl in rule_labels)
                table_htmls = [m.value for m in at.markdown if "qb-table-wrap" in m.value]
                assert table_htmls, f"Tabel HTML bertema tidak dirender pada {user} -> compliance"
                flat_values = " ".join(table_htmls)
                if user == "u_risk":
                    assert rule_opts == ["REPEATED_MISMATCH"]
                    assert "AML" not in flat_values
                    assert "STRUCTURING" not in flat_values
                    assert "PASS_THROUGH" not in flat_values
                elif user == "u_compliance":
                    assert set(rule_opts) == {"STRUCTURING", "PASS_THROUGH", "REPEATED_MISMATCH"}
                    assert "AML" in flat_values
                    assert "STRUCTURING" in flat_values

            # Uji seluruh alternatif sumber tabel detail di halaman ini
            alt_sources = {
                "comp_table_source": ["summary", "mismatch", "alerts"],
                "pfc_table_source": (
                    ["cust_conc", "cust_perf", "risk_conc"] if user == "u_compliance" else ["cust_conc", "risk_conc"]
                ),
                "mkt_source": ["cube", "market"],
                "pl_source": ["batches", "results"],
            }
            for skey, svals in alt_sources.items():
                matched = [sb for sb in at.selectbox if sb.key == skey]
                if matched:
                    for sv in svals:
                        at.selectbox(key=skey).set_value(sv)
                        at.run()
                        assert not at.exception, f"Exception pada {user}->{page_key} source={sv}: {at.exception}"

        # Uji ganti bahasa (id -> en) dan verifikasi judul halaman langsung berbahasa Inggris di rerun yang SAMA
        last_page = exp_pages[-1]
        at.sidebar.selectbox(key="lang").set_value("en")
        at.run()
        assert not at.exception
        assert at.session_state["lang"] == "en"
        assert at.session_state["active_page"] == last_page
        assert at.title[0].value == t(f"page.{last_page}", lang="en")
        nav_btns_en = [b for b in at.sidebar.button if (b.key or "").startswith("nav_")]
        assert [b.label for b in nav_btns_en] == [t(f"page.{p}", lang="en") for p in exp_pages]
        assert list(at.sidebar.selectbox(key="lang").options) == ["Indonesia", "English"]

        for theme_name in ("dark", "light"):
            at.sidebar.selectbox(key="theme").set_value(theme_name)
            at.run()
            assert not at.exception
            assert at.session_state["theme"] == theme_name
            assert at.session_state["active_page"] == last_page
            assert at.session_state["lang"] == "en"

        # Uji tombol keluar (Perbaikan 10 butir 6: konfirmasi lewat dialog)
        at.sidebar.button(key="btn_logout").click()
        at.run()
        at.button(key="btn_logout_confirm").click()
        at.run()
        assert not at.exception
        assert "auth_session" not in at.session_state
        # Bahasa dan tema tetap tersimpan setelah logout
        assert at.session_state["lang"] == "en"


def test_streamlit_two_rerun_theme_lang_and_login_single_submit():
    """Tugas 1: uji dua rerun berurutan untuk tema, bahasa (tanpa telat 1 langkah), dan form login."""
    # (c) Ganti bahasa di halaman login setelah mengisi form -> isi tidak hilang & 1x klik Masuk langsung berhasil
    at_login = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at_login.session_state["_test_connect_fn"] = _make_connector()
    at_login.run()
    assert at_login.subheader[0].value == "Masuk ke Portal Analitik QuantBerg"

    at_login.text_input(key="login_username").set_value("u_compliance")
    at_login.text_input(key="login_password").set_value("valid_pw")
    at_login.sidebar.selectbox(key="lang").set_value("en")
    at_login.run()  # rerun 1: bahasa langsung berganti ke EN tanpa menghapus input login
    assert at_login.subheader[0].value == "Sign In to QuantBerg Analytics Portal"
    # Perbaikan 9b: login memakai st.form. Ganti bahasa tidak memicu login. Isian form yang belum
    # dikirim tetap ada di browser (state frontend), tetapi AppTest tidak memodelkannya -> isi ulang.
    assert "auth_session" not in at_login.session_state
    at_login.text_input(key="login_username").set_value("u_compliance")
    at_login.text_input(key="login_password").set_value("valid_pw")
    at_login.button(key="btn_login").click()
    at_login.run()  # rerun 2: satu kali klik Masuk langsung berhasil login
    assert not at_login.exception
    assert at_login.session_state["auth_session"].username == "u_compliance"

    # (a) & (b) Di halaman Kepatuhan: ganti tema 2x berturut-turut, lalu ganti bahasa ke ID/EN
    at_login.sidebar.button(key="nav_compliance").click()
    at_login.run()
    assert at_login.session_state["active_page"] == "compliance"
    assert at_login.title[0].value == "Compliance"

    at_login.sidebar.selectbox(key="theme").set_value("dark")
    at_login.run()  # rerun 1 ganti tema
    assert at_login.session_state["theme"] == "dark"
    assert at_login.session_state["active_page"] == "compliance"
    assert at_login.session_state["lang"] == "en"

    at_login.sidebar.selectbox(key="theme").set_value("light")
    at_login.run()  # rerun 2 ganti tema
    assert at_login.session_state["theme"] == "light"
    assert at_login.session_state["active_page"] == "compliance"
    assert at_login.session_state["lang"] == "en"
    assert at_login.title[0].value == "Compliance"

    at_login.sidebar.selectbox(key="lang").set_value("id")
    at_login.run()  # langsung berubah ke Indonesia di rerun yang sama
    assert at_login.title[0].value == "Kepatuhan"
    assert at_login.session_state["active_page"] == "compliance"
    assert at_login.session_state["theme"] == "light"


def test_streamlit_login_failure_shows_generic_message_only():
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.session_state["_test_connect_fn"] = _make_connector()
    at.run()

    for bad_user, bad_pw in [("qb_etl", "valid_pw"), ("u_risk", "salah_sandi")]:
        at.text_input(key="login_username").set_value(bad_user)
        at.text_input(key="login_password").set_value(bad_pw)
        at.button[0].click()
        at.run()
        assert not at.exception
        assert len(at.error) == 1
        err_msg = at.error[0].value
        assert "invalid credentials" not in err_msg.lower()
        assert "salah_sandi" not in err_msg


def test_batch_duration_excludes_running_and_resists_outliers():
    import pandas as pd

    rows = [
        {
            "batch_id": i,
            "dag_id": "qb_daily",
            "started_at": datetime(2025, 4, 1, 1, 0, 0),
            "finished_at": datetime(2025, 4, 1, 1, 1, 0),
            "duration_sec": float(30 + (i * 4)),
            "running_age_sec": None,
            "status": "SUCCESS",
        }
        for i in range(1, 21)
    ]
    df_clean = pd.DataFrame(rows)
    df_with_running = pd.concat(
        [
            df_clean,
            pd.DataFrame(
                [
                    {
                        "batch_id": 99,
                        "dag_id": "qb_daily",
                        "started_at": datetime(2025, 4, 1, 2, 0, 0),
                        "finished_at": None,
                        "duration_sec": None,
                        "running_age_sec": 1_500_000.0,
                        "status": "RUNNING",
                    }
                ]
            ),
        ],
        ignore_index=True,
    )

    split_clean = split_batches_by_completion(df_clean)
    split_run = split_batches_by_completion(df_with_running)
    assert len(split_run.running) == 1
    assert int(split_run.running.iloc[0]["batch_id"]) == 99
    assert 99 not in set(split_run.finished["batch_id"])

    palette = get_palette("light")
    fig_clean, ax_clean = build_batch_duration_figure(
        split_clean.finished,
        palette,
        title="Durasi",
        xaxis_title="Batch",
        yaxis_title_fn=lambda u: u,
        duration_label_fn=lambda s: fmt_duration(s, lang="id"),
    )
    fig_run, ax_run = build_batch_duration_figure(
        split_run.finished,
        palette,
        title="Durasi",
        xaxis_title="Batch",
        yaxis_title_fn=lambda u: u,
        duration_label_fn=lambda s: fmt_duration(s, lang="id"),
    )
    assert max(fig_clean.data[0].y) == max(fig_run.data[0].y)
    assert ax_clean == ax_run

    # Uji outlier selesai (12.421 detik): sumbu Y dibatasi sekitar P95
    outlier_durations = [float(30 + i * 4) for i in range(1, 21)] + [12421.0]
    ax_out = robust_duration_axis(outlier_durations)
    assert ax_out.y_max is not None
    assert ax_out.clipped_count == 1
    assert ax_out.y_max < 12421.0 / ax_out.divisor


def test_unauthorized_role_cannot_open_compliance_via_nav_or_state():
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.session_state["_test_connect_fn"] = _make_connector()
    at.run()

    at.text_input(key="login_username").set_value("u_finance")
    at.text_input(key="login_password").set_value("valid_pw")
    at.button[0].click()
    at.run()
    assert not at.exception

    from qb.app.i18n import t

    nav_keys = [b.key for b in at.sidebar.button if (b.key or "").startswith("nav_")]
    assert "nav_compliance" not in nav_keys

    # Paksa query_params ke compliance; halaman tetap aman pada peran u_finance
    at.query_params["page"] = "compliance"
    at.run()
    assert not at.exception
    assert at.session_state["active_page"] != "compliance"
    assert not [ms for ms in at.multiselect if ms.key == "comp_rules"]


def test_tugas1_series_queries_have_no_limit_and_detail_queries_are_desc_with_total():
    """Tugas 1: fungsi *_series untuk grafik/KPI bebas LIMIT; semua detail bertanggal DESC + _total_rows."""
    src = (ROOT / "qb/app/data.py").read_text()
    tree = ast.parse(src)
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}

    series_funcs = (
        "fetch_market_daily_series",
        "fetch_promo_uplift_series",
        "fetch_executive_monthly_series",
        "fetch_portfolio_aggregate_series",
        "fetch_customer_concentration_series",
        "fetch_etl_batches_series",
    )
    for fname in series_funcs:
        assert fname in funcs, f"Fungsi {fname} harus ada di qb/app/data.py"
        sqls = [
            c.value
            for c in ast.walk(funcs[fname])
            if isinstance(c, ast.Constant) and isinstance(c.value, str) and "SELECT" in c.value.upper()
        ]
        assert sqls
        for s in sqls:
            assert "LIMIT" not in s.upper(), f"{fname} tidak boleh memakai LIMIT"

    desc_detail_funcs = (
        "fetch_market_daily",
        "fetch_promo_uplift",
        "fetch_executive_monthly",
        "fetch_portfolio_aggregate",
        "fetch_customer_concentration",
        "fetch_etl_batches",
        "fetch_compliance_alerts_detail",
        "fetch_suitability_mismatch_detail",
        "fetch_risk_concentration",
        "fetch_portfolio_customer_detail",
        "fetch_fee_detail",
        "fetch_churn_cohort_detail",
        "fetch_brokerage_detail",
        "fetch_dq_results_detail",
    )
    for fname in desc_detail_funcs:
        sqls = [
            c.value
            for c in ast.walk(funcs[fname])
            if isinstance(c, ast.Constant) and isinstance(c.value, str) and "SELECT" in c.value.upper()
        ]
        assert sqls
        sql_txt = " ".join(sqls)
        assert "ORDER BY" in sql_txt.upper() and "DESC" in sql_txt.upper(), f"{fname} wajib ORDER BY ... DESC"
        assert "count(*) OVER () AS _total_rows" in sql_txt, f"{fname} wajib menyertakan _total_rows"
        assert "LIMIT %(limit)s" in sql_txt, f"{fname} wajib ber-LIMIT %(limit)s"


class _LargeDatasetConn(MockGrantEnforcingConn):
    """Mock dengan >1.000 hari pasar (termasuk akhir pekan) & >1.000 bulan executive_monthly."""

    def __init__(self, username: str, role: str):
        super().__init__(username, role)
        from datetime import timedelta

        start_d = date(2020, 1, 1)
        self.market_rows = []
        for i in range(1500):
            d = start_d + timedelta(days=i)
            is_weekend = d.weekday() >= 5
            ihsg = None if is_weekend else Decimal(f"{5000 + i * 0.5:.2f}")
            ret = None if is_weekend else Decimal("0.0020")
            orders = 0 if is_weekend else 1500
            sells = 0 if is_weekend else 600
            ratio = None if is_weekend else Decimal("0.4000")
            self.market_rows.append((d, ihsg, ret, orders, sells, ratio, Decimal("100000000"), False))

        self.exec_rows = []
        y, m = 1930, 1
        for i in range(1200):
            me = y * 10000 + m * 100 + 28
            aum = Decimal(f"{(i + 1) * 1000000000:.2f}")
            self.exec_rows.append(
                (me, aum, aum / Decimal("16000"), Decimal("16000"), 1000 + i, 500 + i, 2000 + i, Decimal("10000000"), Decimal("5000000"))
            )
            m += 1
            if m > 12:
                m = 1
                y += 1

    def _dispatch(self, norm: str, params: dict) -> None:
        if "min(full_date)" in norm and "FROM mart.market_daily" in norm:
            self._last_cols = ["min_d", "max_d"]
            self._last_rows = [(self.market_rows[0][0], self.market_rows[-1][0])]
            return
        if "min(month_end_date_key)" in norm and "FROM mart.executive_monthly" in norm:
            self._last_cols = ["min_k", "max_k"]
            self._last_rows = [(self.exec_rows[0][0], self.exec_rows[-1][0])]
            return
        if "FROM mart.market_daily" in norm:
            trading_only = bool(params.get("trading_days_only", False))
            rows = [r for r in self.market_rows if (not trading_only or r[1] is not None)]
            if "latest_ihsg_close" in norm:
                valid = [r for r in self.market_rows if r[1] is not None]
                self._last_cols = ["latest_ihsg_close", "panic_days", "avg_sell_ratio", "total_net_cash_idr"]
                self._last_rows = [(valid[-1][1], 0, Decimal("0.4000"), Decimal("150000000000"))]
                return
            if "LIMIT" in norm:
                lim = int(params.get("limit", 1000))
                total = len(rows)
                desc_rows = list(reversed(rows))[:lim]
                self._last_cols = [
                    "full_date", "ihsg_close", "ihsg_return", "orders",
                    "sell_orders", "sell_ratio", "net_cash_flow_idr", "is_panic_day", "_total_rows",
                ]
                self._last_rows = [(*r, total) for r in desc_rows]
                return
            self._last_cols = [
                "full_date", "ihsg_close", "ihsg_return", "orders",
                "sell_orders", "sell_ratio", "net_cash_flow_idr", "is_panic_day",
            ]
            self._last_rows = list(rows)
            return
        if "FROM mart.executive_monthly" in norm:
            if "LIMIT" in norm:
                lim = int(params.get("limit", 1000))
                total = len(self.exec_rows)
                desc_rows = list(reversed(self.exec_rows))[:lim]
                self._last_cols = [
                    "month_end_date_key", "aum_idr", "aum_usd", "usd_idr", "investors",
                    "active_customers", "registered_customers", "net_cash_flow_idr", "fee_revenue_idr", "_total_rows",
                ]
                self._last_rows = [(*r, total) for r in desc_rows]
                return
            self._last_cols = [
                "month_end_date_key", "aum_idr", "aum_usd", "usd_idr", "investors",
                "active_customers", "registered_customers", "net_cash_flow_idr", "fee_revenue_idr",
            ]
            self._last_rows = list(self.exec_rows)
            return
        super()._dispatch(norm, params)


def test_tugas1_over_1000_days_chart_reaches_latest_and_detail_shows_latest_1000():
    conn = _LargeDatasetConn("u_exec", "r_exec")
    d1, d2 = conn.market_rows[0][0], conn.market_rows[-1][0]
    trading_expected = [r for r in conn.market_rows if r[1] is not None]
    assert len(trading_expected) > 1000

    # Grafik pasar: memuat seluruh hari bursa (>1.000) sampai tanggal bursa terakhir
    series_df = fetch_market_daily_series(conn, ["r_exec"], d1, d2, trading_days_only=True)
    assert len(series_df) == len(trading_expected)
    assert series_df["full_date"].iloc[-1] == trading_expected[-1][0]
    assert series_df["ihsg_close"].isna().sum() == 0

    # KPI IHSG terakhir sama dengan titik terakhir grafik
    kpis = fetch_market_kpis(conn, ["r_exec"], d1, d2)
    assert Decimal(str(kpis["latest_ihsg_close"])) == Decimal(str(series_df["ihsg_close"].iloc[-1]))

    # Tabel detail pasar: 1.000 baris TERBARU + total baris cocok akurat
    detail_trading = fetch_market_daily(conn, ["r_exec"], d1, d2, trading_days_only=True)
    assert len(detail_trading) == 1000
    assert detail_total_rows(detail_trading) == len(trading_expected)
    assert detail_trading["full_date"].iloc[0] == trading_expected[-1][0]
    assert detail_trading["full_date"].iloc[0] > detail_trading["full_date"].iloc[-1]

    detail_all = fetch_market_daily(conn, ["r_exec"], d1, d2, trading_days_only=False)
    assert len(detail_all) == 1000
    assert detail_total_rows(detail_all) == 1500
    assert detail_all["full_date"].iloc[0] == conn.market_rows[-1][0]

    # Executive monthly (>1.000 bulan): KPI AUM akhir sama dengan bulan terakhir, tabel 1.000 terbaru
    exec_series = fetch_executive_monthly_series(conn, ["r_exec"], date(1930, 1, 1), date(2030, 12, 31))
    assert len(exec_series) == 1200
    assert Decimal(str(exec_series["aum_idr"].iloc[-1])) == conn.exec_rows[-1][1]

    exec_detail = fetch_executive_monthly(conn, ["r_exec"], date(1930, 1, 1), date(2030, 12, 31))
    assert len(exec_detail) == 1000
    assert detail_total_rows(exec_detail) == 1200
    assert int(exec_detail["month_end_date_key"].iloc[0]) == conn.exec_rows[-1][0]

    # Uji AppTest halaman Pasar & Overview terhadap dataset >1.000 baris
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.session_state["_test_connect_fn"] = lambda _cfg, u, p: _LargeDatasetConn(u, "r_exec")
    at.run()
    at.text_input(key="login_username").set_value("u_exec")
    at.text_input(key="login_password").set_value("valid_pw")
    at.button(key="btn_login").click()
    at.run()
    assert not at.exception
    # KPI AUM Akhir Periode = Rp 1,20 T (dari bulan ke-1200, bukan bulan ke-1000)
    kpi_html = " ".join(m.value for m in at.markdown if 'class="qb-kpi-card' in m.value)
    assert "1,20 T" in kpi_html

    at.sidebar.button(key="nav_market").click()
    at.run()
    assert not at.exception
    # Checkbox "Hanya hari bursa" aktif bawaan & keterangan baris menampilkan "1.000 dari ..."
    assert at.checkbox(key="mkt_trading_days_only").value is True
    assert any("1.000" in c.value for c in at.caption)


def test_tugas2_login_enter_button_lang_and_no_double_attempt():
    """Tugas 2: (a) Enter/on_change sandi; (b) 1x klik tombol; (c) ganti bahasa; (d) tanpa login ganda; (e) reset sandi gagal."""
    calls: list[tuple[str, str]] = []

    def _counting_connect(_cfg, username: str, password: str):
        calls.append((username, password))
        if username not in DEMO_USERS or password != "valid_pw":
            raise RuntimeError("invalid credentials")
        return MockGrantEnforcingConn(username, DEMO_USERS[username])

    # (a) Perbaikan 9b: mengisi kolom lalu rerun lain (blur/klik acak) TIDAK login otomatis;
    #     login hanya lewat submit form (Enter atau tombol Masuk) -> tepat 1 percobaan
    at_enter = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at_enter.session_state["_test_connect_fn"] = _counting_connect
    at_enter.run()
    at_enter.text_input(key="login_username").set_value("u_exec")
    at_enter.text_input(key="login_password").set_value("valid_pw")
    at_enter.run()
    assert not at_enter.exception
    assert "auth_session" not in at_enter.session_state
    assert len(calls) == 0
    at_enter.text_input(key="login_username").set_value("u_exec")
    at_enter.text_input(key="login_password").set_value("valid_pw")
    at_enter.button(key="btn_login").click()
    at_enter.run()
    assert at_enter.session_state["auth_session"].username == "u_exec"
    assert len(calls) == 1

    # (b) & (d) Isi username + sandi DAN klik tombol Masuk dalam 1 aksi -> tetap tepat 1 percobaan login
    calls.clear()
    at_btn = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at_btn.session_state["_test_connect_fn"] = _counting_connect
    at_btn.run()
    at_btn.text_input(key="login_username").set_value("u_ops")
    at_btn.text_input(key="login_password").set_value("valid_pw")
    at_btn.button(key="btn_login").click()
    at_btn.run()
    assert not at_btn.exception
    assert at_btn.session_state["auth_session"].username == "u_ops"
    assert len(calls) == 1

    # (c) Ganti bahasa saat form terisi -> username tetap ada, belum login, lalu 1x klik berhasil
    calls.clear()
    at_lang = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at_lang.session_state["_test_connect_fn"] = _counting_connect
    at_lang.run()
    at_lang.text_input(key="login_username").set_value("u_finance")
    at_lang.text_input(key="login_password").set_value("valid_pw")
    at_lang.sidebar.selectbox(key="lang").set_value("en")
    at_lang.run()
    assert not at_lang.exception
    assert "auth_session" not in at_lang.session_state
    assert len(calls) == 0
    # Isian form yang belum dikirim dipertahankan browser; AppTest tidak memodelkannya -> isi ulang
    at_lang.text_input(key="login_username").set_value("u_finance")
    at_lang.text_input(key="login_password").set_value("valid_pw")
    at_lang.button(key="btn_login").click()
    at_lang.run()
    assert not at_lang.exception
    assert at_lang.session_state["auth_session"].username == "u_finance"
    assert len(calls) == 1

    # (e) Login gagal -> sandi dikosongkan, username tetap, pesan error tampil, hanya 1 percobaan
    calls.clear()
    at_fail = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at_fail.session_state["_test_connect_fn"] = _counting_connect
    at_fail.run()
    at_fail.text_input(key="login_username").set_value("u_risk")
    at_fail.text_input(key="login_password").set_value("sandi_salah")
    at_fail.button(key="btn_login").click()
    at_fail.run()
    assert not at_fail.exception
    assert "auth_session" not in at_fail.session_state
    assert len(calls) == 1
    assert len(at_fail.error) == 1
    assert at_fail.text_input(key="login_username").value == "u_risk"
    assert at_fail.text_input(key="login_password").value == ""


def _extract_plotly_specs(at: AppTest) -> list[dict]:
    import json

    specs: list[dict] = []

    def _walk(node) -> None:
        if type(node).__name__ == "UnknownElement":
            proto = getattr(node, "proto", None)
            # Hanya grafik Plotly; st.graphviz_chart (halaman Pipeline/Sumber Data) juga punya .spec (DOT)
            is_plotly = proto is not None and getattr(getattr(proto, "DESCRIPTOR", None), "name", "") == "PlotlyChart"
            if is_plotly and proto.spec:
                specs.append(json.loads(proto.spec))
        ch = getattr(node, "children", None)
        if ch is not None:
            vals = ch.values() if isinstance(ch, dict) else ch
            for c in vals:
                _walk(c)

    _walk(at._tree)
    return specs


def test_tugas3_no_raw_category_codes_in_en_mode_filters_and_tables():
    """Tugas 3: di mode English, filter, label grafik Plotly, dan tabel tidak menampilkan kode kategori mentah."""
    raw_codes = {
        "agresif", "moderat", "konservatif",
        "SAHAM", "REKSA_DANA", "BUY", "SELL",
        "CAMPURAN", "PASAR_UANG", "PENDAPATAN_TETAP",
        "SUCCESS", "FAILED", "RUNNING",
        "recon_orders", "quarantine_by_reason.INVALID_PRICE",
    }

    def _assert_charts_clean(at_obj: AppTest, max_charts: int = 1) -> None:
        specs = _extract_plotly_specs(at_obj)
        # Perbaikan 12 butir 3: maksimal 1 grafik per halaman (bisa 0 pada halaman tanpa grafik)
        assert len(specs) <= max_charts
        for spec in specs:
            for tr in spec.get("data", []):
                assert str(tr.get("name", "")) not in raw_codes
                for axis in ("x", "y"):
                    vals = tr.get(axis, [])
                    if isinstance(vals, list):
                        for v in vals:
                            if isinstance(v, str):
                                assert v not in raw_codes, f"Kode mentah '{v}' di sumbu {axis}"

    # Portfolio + Market + Fee (u_exec)
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.session_state["_test_connect_fn"] = _make_connector()
    at.run()
    at.text_input(key="login_username").set_value("u_exec")
    at.text_input(key="login_password").set_value("valid_pw")
    at.button(key="btn_login").click()
    at.run()
    at.sidebar.selectbox(key="lang").set_value("en")
    at.run()

    # Portfolio aggregate: filter risk_profile, grafik, dan tabel diterjemahkan
    at.sidebar.button(key="nav_portfolio").click()
    at.run()
    _assert_charts_clean(at)
    rp_opts = list(at.selectbox(key="pf_risk_profile").options)
    assert rp_opts == ["All", "Conservative", "Moderate", "Aggressive"]
    tbl_pf = " ".join(m.value for m in at.markdown if '<div class="qb-table-wrap"' in m.value)
    assert "Moderate" in tbl_pf and "Aggressive" in tbl_pf
    for raw in ("konservatif", "moderat", "agresif"):
        assert raw not in tbl_pf

    # Fee: grafik dan tabel memakai Equities / Buy
    at.sidebar.button(key="nav_fee").click()
    at.run()
    _assert_charts_clean(at)
    tbl_fee = " ".join(m.value for m in at.markdown if '<div class="qb-table-wrap"' in m.value)
    assert "Equities" in tbl_fee and "Buy" in tbl_fee
    assert ">SAHAM<" not in tbl_fee and ">BUY<" not in tbl_fee

    # Market cube: grafik sektor horizontal dan tabel diterjemahkan
    at.sidebar.button(key="nav_market").click()
    at.run()
    _assert_charts_clean(at)
    at.selectbox(key="mkt_source").set_value("cube")
    at.run()
    tbl_cube = " ".join(m.value for m in at.markdown if '<div class="qb-table-wrap"' in m.value)
    assert "Financials" in tbl_cube and "Buy" in tbl_cube
    assert ">SAHAM<" not in tbl_cube

    # Pipeline & ETL (u_ops): tanpa grafik Plotly, tabel DQ per dimensi dan tabel batches diterjemahkan
    at_ops = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at_ops.session_state["_test_connect_fn"] = _make_connector()
    at_ops.run()
    at_ops.text_input(key="login_username").set_value("u_ops")
    at_ops.text_input(key="login_password").set_value("valid_pw")
    at_ops.button(key="btn_login").click()
    at_ops.run()
    at_ops.sidebar.selectbox(key="lang").set_value("en")
    at_ops.run()
    at_ops.sidebar.button(key="nav_pipeline").click()
    at_ops.run()
    assert not at_ops.exception
    _assert_charts_clean(at_ops, max_charts=0)
    tbl_dq = " ".join(m.value for m in at_ops.markdown if '<div class="qb-table-wrap"' in m.value)
    assert "Orders Reconciliation (recon_orders)" in tbl_dq
    assert "Completeness" in tbl_dq and "Uniqueness" in tbl_dq
    at_ops.selectbox(key="pl_source").set_value("batches")
    at_ops.run()
    tbl_b = " ".join(m.value for m in at_ops.markdown if '<div class="qb-table-wrap"' in m.value)
    assert "Success" in tbl_b and "Running" in tbl_b
    assert ">SUCCESS<" not in tbl_b and ">RUNNING<" not in tbl_b
