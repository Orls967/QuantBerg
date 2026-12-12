-- ===== sql/tests/08_bukti_laporan.sql : bahan angka laporan final (HANYA SELECT) =====
-- Jalankan: docker exec -i qb_dw psql -U qb_admin -d qb_dw -v ON_ERROR_STOP=1 < sql/tests/08_bukti_laporan.sql > docs/bukti_laporan.txt 2>&1
\pset pager off
\pset footer off

\echo '== 1. Ringkasan batch ETL =='
SELECT count(*) AS total_batch,
       count(*) FILTER (WHERE status='SUCCESS') AS sukses,
       count(*) FILTER (WHERE status='FAILED')  AS gagal,
       count(*) FILTER (WHERE status='RUNNING') AS running,
       min(window_start)::date AS jendela_awal,
       (max(window_end) FILTER (WHERE status='SUCCESS') - interval '1 day')::date AS data_sd
FROM audit.etl_batch;
SELECT batch_id, run_id, window_start::date AS dari, window_end::date AS sampai, status,
       started_at, finished_at
FROM audit.etl_batch WHERE status <> 'SUCCESS' ORDER BY batch_id;

\echo '== 2. Kesegaran =='
SELECT * FROM mart.app_freshness;

\echo '== 3. Jumlah baris per lapisan =='
SELECT layer, table_name, row_count FROM mart.etl_layer_counts ORDER BY layer, table_name;

\echo '== 4. Jumlah baris fakta =='
SELECT 'fact_order' AS fakta, count(*) FROM edw.fact_order
UNION ALL SELECT 'fact_trade', count(*) FROM edw.fact_trade
UNION ALL SELECT 'fact_cash_movement', count(*) FROM edw.fact_cash_movement
UNION ALL SELECT 'fact_portfolio_monthly', count(*) FROM edw.fact_portfolio_monthly
UNION ALL SELECT 'fact_market_price_daily', count(*) FROM edw.fact_market_price_daily
UNION ALL SELECT 'fact_fx_daily', count(*) FROM edw.fact_fx_daily;

\echo '== 5. Ukuran penyimpanan per schema =='
SELECT n.nspname AS schema, pg_size_pretty(sum(pg_total_relation_size(c.oid))) AS ukuran
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname IN ('stg','int','edw','mart','audit') AND c.relkind IN ('r','m','p')
GROUP BY 1 ORDER BY 1;

\echo '== 6. Karantina per alasan =='
SELECT source_table, reason, count(*) FROM audit.dq_quarantine GROUP BY 1,2 ORDER BY 3 DESC;

\echo '== 7. SCD2: jumlah entitas dengan >1 versi =='
SELECT 'dim_customer' AS dim, count(*) FROM (SELECT customer_id FROM edw.dim_customer WHERE customer_sk > 0 GROUP BY 1 HAVING count(*) > 1) x
UNION ALL
SELECT 'dim_instrument', count(*) FROM (SELECT instrument_id FROM edw.dim_instrument WHERE instrument_sk > 0 GROUP BY 1 HAVING count(*) > 1) y;

\echo '== 8. SCD2: contoh satu nasabah (versi + jumlah order per versi) =='
WITH pick AS (
  SELECT d.customer_id
  FROM edw.dim_customer d JOIN edw.fact_order f ON f.customer_sk = d.customer_sk
  WHERE NOT d.is_current AND d.customer_sk > 0
  GROUP BY d.customer_id ORDER BY d.customer_id LIMIT 1)
SELECT d.customer_sk, d.customer_id, d.risk_profile, d.income_band, d.kyc_status,
       d.valid_from::date, d.valid_to::date, d.is_current,
       (SELECT count(*) FROM edw.fact_order f WHERE f.customer_sk = d.customer_sk) AS jumlah_order
FROM edw.dim_customer d JOIN pick USING (customer_id) ORDER BY d.valid_from;

\echo '== 9. Status order per bulan (12 bulan terakhir) =='
SELECT left(f.created_date_key::text, 6) AS bulan, p.status, count(*)
FROM edw.fact_order f JOIN edw.dim_order_profile p USING (order_profile_sk)
WHERE f.created_date_key >= 20251201
GROUP BY 1,2 ORDER BY 1,2;

\echo '== 10. Alert per aturan per bulan =='
SELECT to_char(alert_date,'YYYY-MM') AS bulan, rule_code, sensitivity, count(*)
FROM mart.compliance_alerts GROUP BY 1,2,3 ORDER BY 1,2;
SELECT min(alert_date), max(alert_date), count(*) FROM mart.compliance_alerts;

\echo '== 11. Alert terlihat per role (RLS) =='
SET ROLE r_risk;       SELECT 'r_risk' AS role, count(*) FROM mart.compliance_alerts; RESET ROLE;
SET ROLE r_compliance; SELECT 'r_compliance' AS role, count(*) FROM mart.compliance_alerts; RESET ROLE;

\echo '== 12. Varians fee per bulan (hanya bulan tidak nol) =='
SELECT year_month, sum(fee_variance_idr) AS varians, sum(trades_with_variance) AS transaksi_bervarians,
       sum(fee_waived_idr) AS fee_dibebaskan
FROM mart.fee_revenue GROUP BY 1
HAVING sum(fee_variance_idr) <> 0 OR sum(fee_waived_idr) <> 0 ORDER BY 1;
SELECT sum(fee_actual_idr) AS fee_aktual, sum(fee_expected_idr) AS fee_jadwal,
       sum(fee_variance_idr) AS varians, sum(trades_with_variance) AS transaksi_bervarians
FROM mart.fee_revenue;

\echo '== 13. Contoh OLAP: fee Nov 2026 per kanal dan kelas aset (slice + roll-up) =='
SELECT channel_group, asset_class, sum(trades) AS transaksi, sum(fee_actual_idr) AS fee_aktual
FROM mart.fee_revenue WHERE year_month = '2026-11'
GROUP BY ROLLUP (channel_group, asset_class) ORDER BY 1 NULLS LAST, 2 NULLS LAST;

\echo '== 14. Cek DQ batch terakhir =='
SELECT check_name, table_name, severity, failed_rows, passed
FROM audit.dq_result WHERE batch_id = (SELECT max(batch_id) FROM audit.etl_batch WHERE status='SUCCESS')
ORDER BY severity, check_name;
