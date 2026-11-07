-- ===== sql/dw/60_marts.sql : dijalankan sekali sebagai qb_etl, SETELAH initial load =====
-- Semua MV punya UNIQUE INDEX tanpa NULL supaya bisa REFRESH ... CONCURRENTLY.

-- 1. Brokerage Ops: aktivitas order harian
CREATE MATERIALIZED VIEW mart.brokerage_daily AS
SELECT o.created_date_key AS date_key, d.full_date,
       coalesce(i.asset_class, 'UNKNOWN') AS asset_class, coalesce(c.channel_group, 'UNKNOWN') AS channel_group,
       p.side, coalesce(o.reject_reason, '-') AS reject_reason,
       count(*)                                                  AS orders,
       count(*) FILTER (WHERE p.status IN ('FILLED', 'PARTIAL')) AS filled_orders,
       count(*) FILTER (WHERE p.status = 'REJECTED')             AS rejected_orders,
       count(*) FILTER (WHERE p.status = 'CANCELED')             AS canceled_orders,
       sum(o.filled_amount_idr)                                  AS filled_value_idr,
       avg(o.lag_settle_days)                                    AS avg_lag_settle_days
FROM edw.fact_order o
JOIN edw.dim_date d          ON d.date_key = o.created_date_key
JOIN edw.dim_instrument i    ON i.instrument_sk = o.instrument_sk
JOIN edw.dim_channel c       ON c.channel_sk = o.channel_sk
JOIN edw.dim_order_profile p ON p.order_profile_sk = o.order_profile_sk
GROUP BY 1, 2, 3, 4, 5, 6;
CREATE UNIQUE INDEX ON mart.brokerage_daily (date_key, asset_class, channel_group, side, reject_reason);

-- 2. Risk: konsentrasi AUM per instrumen + volatilitas bulanan disetahunkan
CREATE MATERIALIZED VIEW mart.risk_concentration AS
WITH pm AS (
  SELECT f.month_end_date_key, f.customer_id, f.instrument_id, f.market_value_idr AS mv
  FROM edw.fact_portfolio_monthly f WHERE f.market_value_idr > 0),
tot AS (SELECT month_end_date_key, sum(mv) AS aum FROM pm GROUP BY 1),
vol AS (
  SELECT p.instrument_id, d.month_end_key AS month_end_date_key,
         stddev_samp(p.return_1d) * sqrt(252) AS vol_annualized
  FROM edw.fact_market_price_daily p JOIN edw.dim_date d ON d.date_key = p.date_key
  WHERE NOT p.is_price_estimated
  GROUP BY 1, 2),
agg AS (
  SELECT pm.month_end_date_key, pm.instrument_id, sum(pm.mv) AS market_value_idr,
         count(DISTINCT pm.customer_id) AS holders
  FROM pm GROUP BY 1, 2)
SELECT a.month_end_date_key, i.symbol, i.asset_class, coalesce(i.sector, i.fund_type, 'LAINNYA') AS sector,
       a.market_value_idr, a.market_value_idr / t.aum AS share_of_aum, a.holders,
       rank() OVER (PARTITION BY a.month_end_date_key ORDER BY a.market_value_idr DESC) AS rank_in_month,
       v.vol_annualized
FROM agg a
JOIN tot t USING (month_end_date_key)
JOIN edw.dim_instrument i ON i.instrument_id = a.instrument_id AND i.is_current
LEFT JOIN vol v ON v.instrument_id = a.instrument_id AND v.month_end_date_key = a.month_end_date_key;
CREATE UNIQUE INDEX ON mart.risk_concentration (month_end_date_key, symbol);

-- 3. Risk: nasabah dengan > 50% portofolio di satu instrumen
CREATE MATERIALIZED VIEW mart.customer_concentration AS
SELECT x.month_end_date_key, x.risk_profile, count(*) AS customers,
       count(*) FILTER (WHERE x.max_share > 0.5) AS customers_over_50pct
FROM (SELECT f.month_end_date_key, f.customer_id, coalesce(c.risk_profile, 'UNKNOWN') AS risk_profile,
             max(f.market_value_idr) / nullif(sum(f.market_value_idr), 0) AS max_share
      FROM edw.fact_portfolio_monthly f JOIN edw.dim_customer c ON c.customer_sk = f.customer_sk
      WHERE f.market_value_idr > 0 GROUP BY 1, 2, 3) x
GROUP BY 1, 2;
CREATE UNIQUE INDEX ON mart.customer_concentration (month_end_date_key, risk_profile);

-- 4. Compliance: kesesuaian produk (hanya order BELI)
CREATE MATERIALIZED VIEW mart.suitability_mismatch AS
SELECT d.year_month, coalesce(c.risk_profile, 'UNKNOWN') AS risk_profile,
       coalesce(i.asset_class, 'UNKNOWN') AS asset_class, coalesce(i.risk_level, -1) AS instrument_risk_level,
       count(*)                                                        AS buy_orders,
       count(*) FILTER (WHERE p.is_suitability_mismatch)               AS mismatch_orders,
       count(*) FILTER (WHERE p.is_suitability_mismatch AND p.is_override) AS mismatch_with_override,
       sum(o.filled_amount_idr) FILTER (WHERE p.is_suitability_mismatch)  AS mismatch_value_idr
FROM edw.fact_order o
JOIN edw.dim_date d          ON d.date_key = o.created_date_key
JOIN edw.dim_customer c      ON c.customer_sk = o.customer_sk
JOIN edw.dim_instrument i    ON i.instrument_sk = o.instrument_sk
JOIN edw.dim_order_profile p ON p.order_profile_sk = o.order_profile_sk
WHERE p.side = 'BUY'
GROUP BY 1, 2, 3, 4;
CREATE UNIQUE INDEX ON mart.suitability_mismatch (year_month, risk_profile, asset_class, instrument_risk_level);

-- 5. Compliance: alert per nasabah. TABEL (bukan MV) karena memakai Row Level Security.
CREATE TABLE mart.compliance_alerts (
  alert_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  rule_code    text NOT NULL,        -- STRUCTURING | PASS_THROUGH | REPEATED_MISMATCH
  sensitivity  text NOT NULL,        -- AML (hanya Compliance) | NORMAL
  customer_id  bigint NOT NULL,
  alert_date   date NOT NULL,
  amount_idr   numeric(18,2),
  detail       text,
  refreshed_at timestamptz NOT NULL DEFAULT now());

CREATE MATERIALIZED VIEW mart.compliance_alert_summary AS      -- agregat, aman untuk Tableau
SELECT to_char(alert_date, 'YYYY-MM') AS year_month, rule_code, count(*) AS alerts,
       count(DISTINCT customer_id) AS customers
FROM mart.compliance_alerts GROUP BY 1, 2;
CREATE UNIQUE INDEX ON mart.compliance_alert_summary (year_month, rule_code);

-- 6. Finance: fee aktual vs jadwal
CREATE MATERIALIZED VIEW mart.fee_revenue AS
SELECT d.year_month, coalesce(i.asset_class, 'UNKNOWN') AS asset_class, p.side,
       coalesce(c.channel_group, 'UNKNOWN') AS channel_group, pr.promo_code,
       count(*)                                         AS trades,
       sum(t.gross_amount_idr)                          AS gross_value_idr,
       sum(t.fee_broker_idr)                            AS fee_actual_idr,
       sum(t.fee_expected_idr)                          AS fee_expected_idr,
       sum(t.fee_waived_idr)                            AS fee_waived_idr,
       sum(t.fee_variance_idr)                          AS fee_variance_idr,
       count(*) FILTER (WHERE t.fee_variance_idr <> 0)  AS trades_with_variance,
       sum(t.tax_idr)                                   AS tax_idr
FROM edw.fact_trade t
JOIN edw.dim_date d          ON d.date_key = t.trade_date_key
JOIN edw.dim_instrument i    ON i.instrument_sk = t.instrument_sk
JOIN edw.dim_order_profile p ON p.order_profile_sk = t.order_profile_sk
JOIN edw.dim_channel c       ON c.channel_sk = t.channel_sk
JOIN edw.dim_promotion pr    ON pr.promo_sk = t.promo_sk
GROUP BY 1, 2, 3, 4, 5;
CREATE UNIQUE INDEX ON mart.fee_revenue (year_month, asset_class, side, channel_group, promo_code);

-- 7. Marketing: retensi per kohort pendaftaran (aktif = punya order di bulan itu)
CREATE MATERIALIZED VIEW mart.churn_cohort AS
WITH act AS (
  SELECT DISTINCT c.customer_id, c.cohort_month, d.year_month
  FROM edw.fact_order o
  JOIN edw.dim_customer c ON c.customer_sk = o.customer_sk
  JOIN edw.dim_date d     ON d.date_key = o.created_date_key
  WHERE c.customer_id > 0),
size AS (
  SELECT cohort_month, count(*) AS cohort_size FROM edw.dim_customer WHERE is_current AND customer_id > 0 GROUP BY 1)
SELECT a.cohort_month, a.year_month AS activity_month,
       (extract(year FROM to_date(a.year_month, 'YYYY-MM')) * 12 + extract(month FROM to_date(a.year_month, 'YYYY-MM')))
     - (extract(year FROM to_date(a.cohort_month, 'YYYY-MM')) * 12 + extract(month FROM to_date(a.cohort_month, 'YYYY-MM')))
         AS months_since_signup,
       count(*) AS active_customers, s.cohort_size,
       round(count(*)::numeric / s.cohort_size, 4) AS retention_rate
FROM act a JOIN size s USING (cohort_month)
GROUP BY a.cohort_month, a.year_month, s.cohort_size;
CREATE UNIQUE INDEX ON mart.churn_cohort (cohort_month, activity_month);

-- 8. Marketing/Eksekutif: pasar harian vs perilaku nasabah (cerita panic sell)
CREATE MATERIALIZED VIEW mart.market_daily AS
WITH ihsg AS (
  SELECT p.date_key, p.close AS ihsg_close, p.return_1d AS ihsg_return
  FROM edw.fact_market_price_daily p JOIN edw.dim_instrument i ON i.instrument_sk = p.instrument_sk
  WHERE i.symbol = 'IHSG'),
ord AS (
  SELECT o.created_date_key AS date_key, count(*) AS orders,
         count(*) FILTER (WHERE p.side = 'SELL') AS sell_orders
  FROM edw.fact_order o JOIN edw.dim_order_profile p ON p.order_profile_sk = o.order_profile_sk
  GROUP BY 1),
cash AS (SELECT date_key, sum(signed_amount_idr) AS net_cash_flow_idr FROM edw.fact_cash_movement GROUP BY 1)
SELECT d.date_key, d.full_date, ihsg.ihsg_close, ihsg.ihsg_return,
       coalesce(ord.orders, 0) AS orders, coalesce(ord.sell_orders, 0) AS sell_orders,
       round(coalesce(ord.sell_orders, 0)::numeric / nullif(ord.orders, 0), 4) AS sell_ratio,
       coalesce(cash.net_cash_flow_idr, 0) AS net_cash_flow_idr,
       coalesce(ihsg.ihsg_return <= -0.03, false) AS is_panic_day
FROM edw.dim_date d
LEFT JOIN ihsg USING (date_key) LEFT JOIN ord USING (date_key) LEFT JOIN cash USING (date_key)
WHERE d.date_key > 0 AND (ihsg.date_key IS NOT NULL OR ord.date_key IS NOT NULL OR cash.date_key IS NOT NULL);
CREATE UNIQUE INDEX ON mart.market_daily (date_key);

-- 9. Kinerja portofolio per nasabah per bulan (Modified Dietz, Sharpe 12 bln, MDD 12 bln) - INTERNAL
CREATE MATERIALIZED VIEW mart.portfolio_performance_customer AS
WITH cm AS (
  SELECT month_end_date_key AS me, customer_id, sum(market_value_idr) AS mv_end, sum(net_flow_idr) AS cf
  FROM edw.fact_portfolio_monthly GROUP BY 1, 2),
r AS (
  SELECT cm.*, lag(me) OVER w AS prev_me, lag(mv_end) OVER w AS prev_mv,
         to_char(date_trunc('month', to_date(me::text, 'YYYYMMDD')) - interval '1 day', 'YYYYMMDD')::int AS expected_prev_me
  FROM cm WINDOW w AS (PARTITION BY customer_id ORDER BY me)),
md AS (
  SELECT me, customer_id, mv_end, cf,
         CASE WHEN prev_me = expected_prev_me THEN coalesce(prev_mv, 0) ELSE 0 END AS mv_begin
  FROM r),
ret AS (
  SELECT md.*, (mv_end - mv_begin - cf) / nullif(mv_begin + 0.5 * cf, 0) AS ret_m
  FROM md WHERE mv_begin + 0.5 * cf >= 100000),          -- portofolio < Rp100 ribu diabaikan
rf AS (SELECT month, bi_rate / 12 AS rf_m FROM int.ref_bi_rate),
x AS (
  SELECT ret.*, rf.rf_m,
         exp(sum(ln(greatest(1 + ret_m, 0.0001))) OVER w12) AS growth_12m,
         count(*) OVER w12 AS n_12m,
         avg(ret_m - coalesce(rf.rf_m, 0)) OVER w12 AS avg_excess_12m,
         stddev_samp(ret_m) OVER w12 AS sd_12m,
         exp(sum(ln(greatest(1 + ret_m, 0.0001))) OVER wall) AS idx
  FROM ret LEFT JOIN rf ON rf.month = to_char(to_date(ret.me::text, 'YYYYMMDD'), 'YYYY-MM')
  WINDOW w12 AS (PARTITION BY customer_id ORDER BY me ROWS BETWEEN 11 PRECEDING AND CURRENT ROW),
         wall AS (PARTITION BY customer_id ORDER BY me ROWS UNBOUNDED PRECEDING))
SELECT x.me AS month_end_date_key, x.customer_id, x.mv_begin, x.mv_end, x.cf AS net_flow_idr,
       round(x.ret_m, 6) AS return_m,
       CASE WHEN x.n_12m = 12 THEN round(x.growth_12m - 1, 6) END AS return_12m,
       CASE WHEN x.n_12m = 12 AND x.sd_12m > 0 THEN round((x.avg_excess_12m / x.sd_12m * sqrt(12))::numeric, 4) END AS sharpe_12m,
       CASE WHEN x.n_12m = 12 THEN round((x.sd_12m * sqrt(12))::numeric, 6) END AS vol_12m_annualized,
       round(x.idx / max(x.idx) OVER (PARTITION BY x.customer_id ORDER BY x.me ROWS BETWEEN 11 PRECEDING AND CURRENT ROW) - 1, 6)
         AS drawdown_from_12m_peak
FROM x;
CREATE UNIQUE INDEX ON mart.portfolio_performance_customer (month_end_date_key, customer_id);

-- 10. Ringkasan kinerja (tanpa ID nasabah) + IHSG
CREATE MATERIALIZED VIEW mart.portfolio_performance AS
WITH ih AS (
  SELECT d.month_end_key AS month_end_date_key,
         (array_agg(p.adj_close ORDER BY p.date_key DESC))[1] AS ihsg_month_close
  FROM edw.fact_market_price_daily p
  JOIN edw.dim_instrument i ON i.instrument_sk = p.instrument_sk AND i.symbol = 'IHSG'
  JOIN edw.dim_date d ON d.date_key = p.date_key
  GROUP BY 1),
ihr AS (SELECT month_end_date_key, ihsg_month_close / lag(ihsg_month_close) OVER (ORDER BY month_end_date_key) - 1 AS ihsg_return_m FROM ih)
SELECT p.month_end_date_key, coalesce(c.risk_profile, 'UNKNOWN') AS risk_profile,
       count(*) AS customers,
       percentile_cont(0.25) WITHIN GROUP (ORDER BY p.return_m) AS return_m_p25,
       percentile_cont(0.50) WITHIN GROUP (ORDER BY p.return_m) AS return_m_median,
       percentile_cont(0.75) WITHIN GROUP (ORDER BY p.return_m) AS return_m_p75,
       avg((p.return_m > 0)::int)                               AS share_positive,
       percentile_cont(0.50) WITHIN GROUP (ORDER BY p.sharpe_12m) AS sharpe_12m_median,
       percentile_cont(0.50) WITHIN GROUP (ORDER BY p.drawdown_from_12m_peak) AS drawdown_median,
       max(ihr.ihsg_return_m) AS ihsg_return_m
FROM mart.portfolio_performance_customer p
JOIN edw.dim_customer c ON c.customer_id = p.customer_id
     AND c.valid_from < (to_date(p.month_end_date_key::text, 'YYYYMMDD') + 1)::timestamptz
     AND c.valid_to  >= (to_date(p.month_end_date_key::text, 'YYYYMMDD') + 1)::timestamptz
LEFT JOIN ihr ON ihr.month_end_date_key = p.month_end_date_key
GROUP BY 1, 2;
CREATE UNIQUE INDEX ON mart.portfolio_performance (month_end_date_key, risk_profile);

-- 11. Marketing: efek promo per bulan
CREATE MATERIALIZED VIEW mart.promo_uplift AS
WITH m AS (SELECT DISTINCT year_month FROM edw.dim_date WHERE date_key > 0),
reg AS (SELECT cohort_month AS year_month, count(*) AS new_customers FROM edw.dim_customer
        WHERE is_current AND customer_id > 0 GROUP BY 1),
ord AS (SELECT d.year_month, count(*) AS orders, count(DISTINCT c.customer_id) AS active_customers
        FROM edw.fact_order o JOIN edw.dim_date d ON d.date_key = o.created_date_key
        JOIN edw.dim_customer c ON c.customer_sk = o.customer_sk GROUP BY 1),
fee AS (SELECT d.year_month, sum(t.fee_waived_idr) AS fee_waived_idr
        FROM edw.fact_trade t JOIN edw.dim_date d ON d.date_key = t.trade_date_key GROUP BY 1),
promo AS (SELECT DISTINCT d.year_month, p.promo_code FROM edw.dim_promotion p
          JOIN edw.dim_date d ON d.full_date BETWEEN p.start_date AND p.end_date WHERE p.promo_sk > 0)
SELECT m.year_month, coalesce(string_agg(promo.promo_code, ','), '-') AS promo_codes,
       count(promo.promo_code) > 0 AS is_promo_month,
       coalesce(max(reg.new_customers), 0) AS new_customers, coalesce(max(ord.orders), 0) AS orders,
       coalesce(max(ord.active_customers), 0) AS active_customers,
       round(coalesce(max(ord.orders), 0)::numeric / nullif(max(ord.active_customers), 0), 3) AS orders_per_active,
       coalesce(max(fee.fee_waived_idr), 0) AS fee_waived_idr
FROM m LEFT JOIN reg USING (year_month) LEFT JOIN ord USING (year_month)
LEFT JOIN fee USING (year_month) LEFT JOIN promo USING (year_month)
WHERE ord.orders IS NOT NULL
GROUP BY m.year_month;
CREATE UNIQUE INDEX ON mart.promo_uplift (year_month);

-- 12. Eksekutif: ringkasan bulanan
CREATE MATERIALIZED VIEW mart.executive_monthly AS
WITH aum AS (SELECT month_end_date_key, sum(market_value_idr) AS aum_idr, count(DISTINCT customer_id) AS investors
             FROM edw.fact_portfolio_monthly WHERE market_value_idr > 0 GROUP BY 1),
fx AS (SELECT d.month_end_key AS month_end_date_key, (array_agg(f.idr_per_unit ORDER BY f.date_key DESC))[1] AS usd_idr
       FROM edw.fact_fx_daily f JOIN edw.dim_currency c ON c.currency_sk = f.currency_sk AND c.currency_code = 'USD'
       JOIN edw.dim_date d ON d.date_key = f.date_key GROUP BY 1),
act AS (SELECT d.month_end_key AS month_end_date_key, count(DISTINCT c.customer_id) AS active_customers
        FROM edw.fact_order o JOIN edw.dim_date d ON d.date_key = o.created_date_key
        JOIN edw.dim_customer c ON c.customer_sk = o.customer_sk GROUP BY 1),
cash AS (SELECT d.month_end_key AS month_end_date_key, sum(m.signed_amount_idr) AS net_cash_flow_idr
         FROM edw.fact_cash_movement m JOIN edw.dim_date d ON d.date_key = m.date_key GROUP BY 1),
fee AS (SELECT d.month_end_key AS month_end_date_key, sum(t.fee_broker_idr) AS fee_revenue_idr
        FROM edw.fact_trade t JOIN edw.dim_date d ON d.date_key = t.trade_date_key GROUP BY 1),
reg AS (SELECT to_char((to_date(cohort_month, 'YYYY-MM') + interval '1 month - 1 day'), 'YYYYMMDD')::int AS month_end_date_key,
               count(*) AS new_customers
        FROM edw.dim_customer WHERE is_current AND customer_id > 0 GROUP BY 1)
SELECT a.month_end_date_key, a.aum_idr, round(a.aum_idr / fx.usd_idr, 2) AS aum_usd, fx.usd_idr,
       a.investors, coalesce(act.active_customers, 0) AS active_customers,
       sum(coalesce(reg.new_customers, 0)) OVER (ORDER BY a.month_end_date_key) AS registered_customers,
       coalesce(cash.net_cash_flow_idr, 0) AS net_cash_flow_idr, coalesce(fee.fee_revenue_idr, 0) AS fee_revenue_idr
FROM aum a LEFT JOIN fx USING (month_end_date_key) LEFT JOIN act USING (month_end_date_key)
LEFT JOIN cash USING (month_end_date_key) LEFT JOIN fee USING (month_end_date_key)
LEFT JOIN reg USING (month_end_date_key);
CREATE UNIQUE INDEX ON mart.executive_monthly (month_end_date_key);

-- 13. Demo OLAP: kubus transaksi harian
CREATE MATERIALIZED VIEW mart.trade_cube_daily AS
SELECT d.date_key, d.full_date, d.year, d.quarter, d.month, d.month_name,
       i.asset_class, coalesce(i.sector, i.fund_type, 'LAINNYA') AS sector, i.symbol,
       coalesce(c.channel_group, 'UNKNOWN') AS channel_group, coalesce(cu.risk_profile, 'UNKNOWN') AS risk_profile,
       p.side,
       count(*) AS trades, sum(t.units) AS units, sum(t.gross_amount_idr) AS gross_value_idr,
       sum(t.fee_broker_idr) AS fee_idr
FROM edw.fact_trade t
JOIN edw.dim_date d          ON d.date_key = t.trade_date_key
JOIN edw.dim_instrument i    ON i.instrument_sk = t.instrument_sk
JOIN edw.dim_channel c       ON c.channel_sk = t.channel_sk
JOIN edw.dim_customer cu     ON cu.customer_sk = t.customer_sk
JOIN edw.dim_order_profile p ON p.order_profile_sk = t.order_profile_sk
GROUP BY 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12;
CREATE UNIQUE INDEX ON mart.trade_cube_daily (date_key, symbol, channel_group, risk_profile, side);
