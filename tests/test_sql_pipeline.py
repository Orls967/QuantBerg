"""Integration test pipeline SQL (DDL -> stg -> int -> edw -> mart) dengan 3 jendela data uji.
Butuh: database DW yang role-nya sudah dibuat oleh sql/dw/00_roles_schemas.sql (qb_etl, r_*, u_*).
Jalankan dari root repo:
    set -a; source .env; set +a
    PGHOST=localhost PGPORT=5434 pytest -q tests/test_sql_pipeline.py
Password tiap user diambil otomatis dari .env (lihat tests/sql_runner.py)."""
import os
import pytest
from tests.sql_runner import ROOT, DB, ADMIN, psql, run_etl_file, scalar

@pytest.fixture(scope="module", autouse=True)
def fresh_db():
    psql(f"DROP DATABASE IF EXISTS {DB}", user=ADMIN, db="postgres", single_tx=False)
    psql(f"CREATE DATABASE {DB}", user=ADMIN, db="postgres", single_tx=False)
    # 00: lewati CREATE/ALTER ROLE (role berlaku se-cluster dan sudah ada), ganti nama database
    lines = []
    for line in (ROOT / "sql/dw/00_roles_schemas.sql").read_text().splitlines():
        if line.startswith(("CREATE ROLE", "ALTER ROLE")):
            continue
        lines.append(line.replace("qb_dw", DB))
    psql("\n".join(lines), user=ADMIN)
    for f in ["10_audit", "20_stg", "30_int", "40_dims", "50_facts", "60_marts", "70_grants_rls"]:
        psql(file=ROOT / f"sql/dw/{f}.sql")
    yield


def _window(n, ws, we, price_from, months):
    psql(file=ROOT / f"tests/fixtures/window{n}.sql")
    b = int(scalar("SELECT max(batch_id) FROM audit.etl_batch"))
    for f in ["sql/etl/10_stg_to_int.sql", "sql/etl/20_dims.sql", "sql/etl/30_facts.sql"]:
        run_etl_file(f, batch_id=b, window_start=ws, window_end=we, price_from=price_from)
    for m in months:
        run_etl_file("sql/etl/40_portfolio_month.sql", batch_id=b, month_start=m)
    run_etl_file("sql/etl/50_refresh_marts.sql", batch_id=b)


def test_01_initial_window():
    _window(1, "2020-12-01", "2021-03-01", "2020-12-01", ["2021-01-01", "2021-02-01"])
    q = scalar("SELECT string_agg(reason, ',' ORDER BY reason) FROM audit.dq_quarantine")
    assert q == "DUPLICATE_POSTING,DUPLICATE_ROW,FUTURE_TIMESTAMP,INVALID_PRICE,NAV_SPIKE,NON_POSITIVE_AMOUNT"
    # SCD2: nasabah 1 punya 2 versi; perubahan kota saja tidak membuat versi baru
    assert scalar("SELECT count(*) FROM edw.dim_customer WHERE customer_id = 1") == "2"
    # mismatch: order 2 (moderat membeli BBCA setelah keluar LQ45) terdeteksi
    assert scalar("""SELECT p.is_suitability_mismatch FROM edw.fact_order o
                     JOIN edw.dim_order_profile p USING (order_profile_sk) WHERE o.order_id = 2""") == "t"
    # fee: salah tarif dan biaya promo
    assert scalar("SELECT fee_variance_idr FROM edw.fact_trade WHERE trade_id = 2") == "352.50"
    assert scalar("SELECT fee_waived_idr FROM edw.fact_trade WHERE trade_id = 3") == "2130.00"
    # carry-forward harga yang hilang
    assert scalar("""SELECT is_price_estimated FROM edw.fact_market_price_daily f
                     JOIN edw.dim_instrument i USING (instrument_sk)
                     WHERE i.symbol = 'BBCA' AND f.date_key = 20210216""") == "t"


def test_02_daily_window_updates_accumulating_snapshot():
    _window(2, "2021-03-01", "2021-03-02", "2021-02-24", ["2021-03-01"])
    assert scalar("SELECT count(*) FROM edw.dim_customer WHERE customer_id = 1") == "3"
    assert scalar("SELECT filled_date_key FROM edw.fact_order WHERE order_id = 4") == "20210301"
    assert scalar("SELECT city FROM edw.dim_customer WHERE customer_id = 1 AND NOT is_current LIMIT 1") == "Bandung"


def test_03_idempotent_rerun():
    counts = "SELECT (SELECT count(*) FROM edw.fact_order)||'/'||(SELECT count(*) FROM edw.fact_trade)||'/'||(SELECT count(*) FROM edw.dim_customer)||'/'||(SELECT count(*) FROM audit.dq_quarantine)"
    before = scalar(counts)
    _window(2, "2021-03-01", "2021-03-02", "2021-02-24", ["2021-03-01"])
    assert scalar(counts) == before


def test_04_alerts_rls_and_quant():
    _window(3, "2021-03-02", "2021-03-11", "2021-02-25", ["2021-03-01"])
    assert scalar("SELECT string_agg(rule_code, ',' ORDER BY rule_code) FROM mart.compliance_alerts") == "PASS_THROUGH,STRUCTURING"
    # Modified Dietz bulan Februari nasabah 1: (2.860.000 - 672.500 - 2.125.000) / (672.500 + 0,5 x 2.125.000)
    assert scalar("SELECT return_m FROM mart.portfolio_performance_customer WHERE customer_id = 1 AND month_end_date_key = 20210228") == "0.036023"
    # RLS: anggota r_risk tidak melihat alert AML
    psql("DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'u_risk_test') THEN "
         "CREATE ROLE u_risk_test LOGIN PASSWORD 'risk123' IN ROLE r_risk; END IF; END $$;", user=ADMIN, db="postgres", single_tx=False)
    r = psql("SELECT count(*) FROM mart.compliance_alerts", user="u_risk_test", single_tx=False, env_password="risk123")
    assert r.stdout.strip() == "0"
    # role marketing tidak boleh membaca edw
    r = psql("SELECT count(*) FROM edw.dim_customer", user="u_marketing", single_tx=False, check=False)
    assert "permission denied" in r.stderr
