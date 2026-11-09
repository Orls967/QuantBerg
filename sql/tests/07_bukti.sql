-- ===== sql/tests/07_bukti.sql : bukti Fase 7 untuk dokumen. Jalankan sebagai qb_admin (read-only). =====
\set ON_ERROR_STOP off
\pset pager off
\pset null '(null)'

\echo
\echo '=== 1. Inventaris mart (jumlah baris per objek) ==='
SELECT c.relname AS objek, CASE c.relkind WHEN 'm' THEN 'materialized view' ELSE 'tabel' END AS jenis,
       (xpath('/row/n/text()', query_to_xml(format('SELECT count(*) AS n FROM mart.%I', c.relname), false, true, '')))[1]::text::bigint AS baris
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'mart' AND c.relkind IN ('m', 'r') ORDER BY 1;

\echo
\echo '=== 2. Modified Dietz: hitung ulang dari fact_portfolio_monthly, bandingkan dengan mart ==='
WITH cm AS (
  SELECT month_end_date_key AS me, customer_id, sum(market_value_idr) AS mv_end, sum(net_flow_idr) AS cf
  FROM edw.fact_portfolio_monthly GROUP BY 1, 2),
r AS (
  SELECT cm.*, lag(me) OVER w AS prev_me, lag(mv_end) OVER w AS prev_mv,
         to_char(date_trunc('month', to_date(me::text, 'YYYYMMDD')) - interval '1 day', 'YYYYMMDD')::int AS exp_prev
  FROM cm WINDOW w AS (PARTITION BY customer_id ORDER BY me)),
h AS (
  SELECT me, customer_id, mv_end, cf, CASE WHEN prev_me = exp_prev THEN coalesce(prev_mv, 0) ELSE 0 END AS mv_begin FROM r),
v AS (
  SELECT h.*, (mv_end - mv_begin - cf) / (mv_begin + 0.5 * cf) AS ret_hand
  FROM h WHERE mv_begin + 0.5 * cf >= 100000)
SELECT count(*) AS baris_dibandingkan,
       max(abs(v.ret_hand - m.return_m))::numeric(12, 8) AS selisih_maks,
       CASE WHEN max(abs(v.ret_hand - m.return_m)) < 0.000001 THEN 'LULUS' ELSE 'GAGAL' END AS hasil
FROM v JOIN mart.portfolio_performance_customer m
  ON m.month_end_date_key = v.me AND m.customer_id = v.customer_id;

\echo
\echo '--- contoh satu nasabah-bulan (untuk ditulis di dokumen sebagai hitungan tangan) ---'
SELECT customer_id, month_end_date_key AS bulan, mv_begin, mv_end, net_flow_idr AS cf,
       return_m AS return_mart,
       round((mv_end - mv_begin - net_flow_idr) / (mv_begin + 0.5 * net_flow_idr), 6) AS return_hitung_tangan
FROM mart.portfolio_performance_customer
WHERE mv_begin > 0 AND net_flow_idr <> 0
ORDER BY month_end_date_key DESC, customer_id LIMIT 3;

\echo
\echo '=== 3. Aturan pengaman: Sharpe/vol 12 bulan hanya terisi bila datanya lengkap ==='
SELECT count(*) FILTER (WHERE sharpe_12m IS NOT NULL) AS sharpe_terisi,
       count(*) FILTER (WHERE sharpe_12m IS NOT NULL AND return_12m IS NULL) AS sharpe_tanpa_return12m_harus_0,
       count(*) FILTER (WHERE mv_begin + 0.5 * net_flow_idr < 100000) AS portofolio_kecil_harus_0,
       min(month_end_date_key) FILTER (WHERE sharpe_12m IS NOT NULL) AS bulan_pertama_sharpe
FROM mart.portfolio_performance_customer;

\echo
\echo '=== 4. Alert kepatuhan per aturan dan sensitivitas ==='
SELECT rule_code, sensitivity, count(*) AS alert, count(DISTINCT customer_id) AS nasabah
FROM mart.compliance_alerts GROUP BY 1, 2 ORDER BY 1;

\echo
\echo '=== 5. RLS: jumlah alert yang terlihat per role ==='
BEGIN;
SET LOCAL ROLE r_compliance;
SELECT 'r_compliance' AS role, count(*) AS alert_terlihat, count(*) FILTER (WHERE sensitivity = 'AML') AS aml FROM mart.compliance_alerts;
RESET ROLE;
SET LOCAL ROLE r_risk;
SELECT 'r_risk' AS role, count(*) AS alert_terlihat, count(*) FILTER (WHERE sensitivity = 'AML') AS aml FROM mart.compliance_alerts;
RESET ROLE;
ROLLBACK;

\echo
\echo '=== 6. Hak akses: marketing ditolak membaca edw dan alert (harus muncul DITOLAK) ==='
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['edw.dim_customer', 'mart.compliance_alerts', 'mart.portfolio_performance_customer'] LOOP
    BEGIN
      SET LOCAL ROLE r_marketing;
      EXECUTE 'SELECT count(*) FROM ' || t;
      RESET ROLE;
      RAISE NOTICE '% -> BISA DIBACA (salah!)', t;
    EXCEPTION WHEN insufficient_privilege THEN
      RESET ROLE;
      RAISE NOTICE '% -> DITOLAK (benar)', t;
    END;
  END LOOP;
END $$;

\echo
\echo '=== 7. Audit batch terakhir ==='
SELECT batch_id, status, window_start::date AS ws, window_end::date AS we, finished_at::timestamp(0) AS selesai
FROM audit.etl_batch ORDER BY batch_id DESC LIMIT 5;
