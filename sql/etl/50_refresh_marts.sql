-- ===== sql/etl/50_refresh_marts.sql =====
-- parameter: %(batch_id)s (tidak dipakai di query; tetap dikirim agar %% diproses benar)
-- 1) bangun ulang tabel alert (TRUNCATE + INSERT dalam satu transaksi)
TRUNCATE mart.compliance_alerts;

-- STRUCTURING: >= 3 top-up sukses dalam 7 hari, masing-masing < Rp500 juta, total >= Rp500 juta
INSERT INTO mart.compliance_alerts (rule_code, sensitivity, customer_id, alert_date, amount_idr, detail)
SELECT 'STRUCTURING', 'AML', customer_id, created_at::date, sum_7d,
       cnt_7d || ' top-up dalam 7 hari, masing-masing < Rp500 juta'
FROM (
  SELECT c.customer_id, m.created_at, m.amount_idr,
         sum(m.amount_idr) OVER w AS sum_7d, count(*) OVER w AS cnt_7d,
         max(m.amount_idr) OVER w AS max_7d
  FROM edw.fact_cash_movement m
  JOIN edw.dim_customer c      ON c.customer_sk = m.customer_sk
  JOIN edw.dim_cash_profile cp ON cp.cash_profile_sk = m.cash_profile_sk
  WHERE cp.movement_type = 'TOPUP' AND cp.status = 'SUCCESS'
  WINDOW w AS (PARTITION BY c.customer_id ORDER BY m.created_at
               RANGE BETWEEN interval '7 days' PRECEDING AND CURRENT ROW)) s
WHERE cnt_7d >= 3 AND sum_7d >= 500000000 AND max_7d < 500000000;

-- PASS_THROUGH: top-up >= Rp100 juta lalu tarik >= 90 persen nominalnya paling lambat 3 hari kalender setelahnya, tanpa transaksi di antaranya
INSERT INTO mart.compliance_alerts (rule_code, sensitivity, customer_id, alert_date, amount_idr, detail)
SELECT 'PASS_THROUGH', 'AML', c.customer_id, w.created_at::date, w.amount_idr,
       'Top-up ' || t.amount_idr || ' ditarik ' || w.amount_idr || ' dalam ' ||
       round(extract(epoch FROM w.created_at - t.created_at) / 3600) || ' jam'
FROM edw.fact_cash_movement t
JOIN edw.dim_cash_profile tp ON tp.cash_profile_sk = t.cash_profile_sk AND tp.movement_type = 'TOPUP' AND tp.status = 'SUCCESS'
JOIN edw.dim_customer c ON c.customer_sk = t.customer_sk
JOIN edw.fact_cash_movement w ON w.created_at > t.created_at AND w.created_at::date <= t.created_at::date + 3
JOIN edw.dim_cash_profile wp ON wp.cash_profile_sk = w.cash_profile_sk AND wp.movement_type = 'WITHDRAW' AND wp.status = 'SUCCESS'
JOIN edw.dim_customer cw ON cw.customer_sk = w.customer_sk AND cw.customer_id = c.customer_id
WHERE t.amount_idr >= 100000000 AND w.amount_idr >= 0.9 * t.amount_idr
  AND NOT EXISTS (SELECT 1 FROM edw.fact_trade tr JOIN edw.dim_customer ct ON ct.customer_sk = tr.customer_sk
                  WHERE ct.customer_id = c.customer_id
                    AND tr.trade_date_key BETWEEN to_char(t.created_at, 'YYYYMMDD')::int
                                              AND to_char(w.created_at, 'YYYYMMDD')::int);

-- REPEATED_MISMATCH: >= 3 order beli tidak sesuai profil dalam satu bulan (bukan AML)
INSERT INTO mart.compliance_alerts (rule_code, sensitivity, customer_id, alert_date, amount_idr, detail)
SELECT 'REPEATED_MISMATCH', 'NORMAL', c.customer_id, max(d.full_date), sum(o.filled_amount_idr),
       count(*) || ' order tidak sesuai profil ' || max(c.risk_profile) || ' di ' || d.year_month
FROM edw.fact_order o
JOIN edw.dim_order_profile p ON p.order_profile_sk = o.order_profile_sk
JOIN edw.dim_customer c ON c.customer_sk = o.customer_sk
JOIN edw.dim_date d ON d.date_key = o.created_date_key
WHERE p.is_suitability_mismatch AND p.side = 'BUY'
GROUP BY c.customer_id, d.year_month
HAVING count(*) >= 3;

-- 2) refresh MV berurutan (MV turunan setelah sumbernya)
REFRESH MATERIALIZED VIEW CONCURRENTLY mart.brokerage_daily;
REFRESH MATERIALIZED VIEW CONCURRENTLY mart.risk_concentration;
REFRESH MATERIALIZED VIEW CONCURRENTLY mart.customer_concentration;
REFRESH MATERIALIZED VIEW CONCURRENTLY mart.suitability_mismatch;
REFRESH MATERIALIZED VIEW CONCURRENTLY mart.compliance_alert_summary;
REFRESH MATERIALIZED VIEW CONCURRENTLY mart.fee_revenue;
REFRESH MATERIALIZED VIEW CONCURRENTLY mart.churn_cohort;
REFRESH MATERIALIZED VIEW CONCURRENTLY mart.market_daily;
REFRESH MATERIALIZED VIEW CONCURRENTLY mart.portfolio_performance_customer;
REFRESH MATERIALIZED VIEW CONCURRENTLY mart.portfolio_performance;
REFRESH MATERIALIZED VIEW CONCURRENTLY mart.promo_uplift;
REFRESH MATERIALIZED VIEW CONCURRENTLY mart.executive_monthly;
REFRESH MATERIALIZED VIEW CONCURRENTLY mart.trade_cube_daily;
