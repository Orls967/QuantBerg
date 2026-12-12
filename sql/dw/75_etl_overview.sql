-- ===== sql/dw/75_etl_overview.sql : jalankan sebagai qb_admin =====
-- Perbaikan 13 butir D3: jumlah baris per tabel DW untuk halaman "Proses ETL" (semua peran).
-- Dibuat karena perkiraan pg_class.reltuples tidak bisa dipercaya: tabel stg yang baru di-TRUNCATE dan
-- beberapa dimensi bernilai -1 (belum pernah di-ANALYZE).
-- Aditif dan idempoten (CREATE OR REPLACE VIEW). Hanya berisi nama tabel dan count(*), tanpa data nasabah.
-- View dibuat sebagai qb_etl sehingga peran aplikasi tidak perlu akses langsung ke stg, int, edw, atau audit.
--
-- Anti tipping-off: mart.compliance_alerts dan mart.compliance_alert_summary SENGAJA tidak dihitung.
-- View ini berjalan dengan hak pemilik (melewati RLS), sehingga totalnya akan membuka jumlah alert AML
-- kepada peran selain Kepatuhan.

SET ROLE qb_etl;

CREATE OR REPLACE VIEW mart.etl_layer_counts AS
SELECT 'stg'::text AS layer, 'customers'::text AS table_name, count(*)::bigint AS row_count FROM stg.customers
UNION ALL SELECT 'stg', 'customer_profile_history', count(*) FROM stg.customer_profile_history
UNION ALL SELECT 'stg', 'accounts', count(*) FROM stg.accounts
UNION ALL SELECT 'stg', 'instruments', count(*) FROM stg.instruments
UNION ALL SELECT 'stg', 'instrument_history', count(*) FROM stg.instrument_history
UNION ALL SELECT 'stg', 'channels', count(*) FROM stg.channels
UNION ALL SELECT 'stg', 'promotions', count(*) FROM stg.promotions
UNION ALL SELECT 'stg', 'orders', count(*) FROM stg.orders
UNION ALL SELECT 'stg', 'trades', count(*) FROM stg.trades
UNION ALL SELECT 'stg', 'fee_charges', count(*) FROM stg.fee_charges
UNION ALL SELECT 'stg', 'cash_movements', count(*) FROM stg.cash_movements
UNION ALL SELECT 'stg', 'prices', count(*) FROM stg.prices
UNION ALL SELECT 'stg', 'nav', count(*) FROM stg.nav
UNION ALL SELECT 'stg', 'fx', count(*) FROM stg.fx
UNION ALL SELECT 'stg', 'ref_bi_rate', count(*) FROM stg.ref_bi_rate
UNION ALL SELECT 'stg', 'ref_fee_schedule', count(*) FROM stg.ref_fee_schedule
UNION ALL SELECT 'stg', 'ref_risk_matrix', count(*) FROM stg.ref_risk_matrix
UNION ALL SELECT 'int', 'customers', count(*) FROM int.customers
UNION ALL SELECT 'int', 'customer_profile_history', count(*) FROM int.customer_profile_history
UNION ALL SELECT 'int', 'accounts', count(*) FROM int.accounts
UNION ALL SELECT 'int', 'instruments', count(*) FROM int.instruments
UNION ALL SELECT 'int', 'instrument_history', count(*) FROM int.instrument_history
UNION ALL SELECT 'int', 'channels', count(*) FROM int.channels
UNION ALL SELECT 'int', 'promotions', count(*) FROM int.promotions
UNION ALL SELECT 'int', 'orders', count(*) FROM int.orders
UNION ALL SELECT 'int', 'trades', count(*) FROM int.trades
UNION ALL SELECT 'int', 'cash_movements', count(*) FROM int.cash_movements
UNION ALL SELECT 'int', 'market_price_daily', count(*) FROM int.market_price_daily
UNION ALL SELECT 'int', 'fx_daily', count(*) FROM int.fx_daily
UNION ALL SELECT 'int', 'ref_bi_rate', count(*) FROM int.ref_bi_rate
UNION ALL SELECT 'int', 'ref_fee_schedule', count(*) FROM int.ref_fee_schedule
UNION ALL SELECT 'int', 'ref_risk_matrix', count(*) FROM int.ref_risk_matrix
UNION ALL SELECT 'edw', 'dim_date', count(*) FROM edw.dim_date
UNION ALL SELECT 'edw', 'dim_customer', count(*) FROM edw.dim_customer
UNION ALL SELECT 'edw', 'dim_instrument', count(*) FROM edw.dim_instrument
UNION ALL SELECT 'edw', 'dim_channel', count(*) FROM edw.dim_channel
UNION ALL SELECT 'edw', 'dim_promotion', count(*) FROM edw.dim_promotion
UNION ALL SELECT 'edw', 'dim_order_profile', count(*) FROM edw.dim_order_profile
UNION ALL SELECT 'edw', 'dim_cash_profile', count(*) FROM edw.dim_cash_profile
UNION ALL SELECT 'edw', 'dim_currency', count(*) FROM edw.dim_currency
UNION ALL SELECT 'edw', 'fact_order', count(*) FROM edw.fact_order
UNION ALL SELECT 'edw', 'fact_trade', count(*) FROM edw.fact_trade
UNION ALL SELECT 'edw', 'fact_portfolio_monthly', count(*) FROM edw.fact_portfolio_monthly
UNION ALL SELECT 'edw', 'fact_cash_movement', count(*) FROM edw.fact_cash_movement
UNION ALL SELECT 'edw', 'fact_market_price_daily', count(*) FROM edw.fact_market_price_daily
UNION ALL SELECT 'edw', 'fact_fx_daily', count(*) FROM edw.fact_fx_daily
UNION ALL SELECT 'mart', 'executive_monthly', count(*) FROM mart.executive_monthly
UNION ALL SELECT 'mart', 'brokerage_daily', count(*) FROM mart.brokerage_daily
UNION ALL SELECT 'mart', 'trade_cube_daily', count(*) FROM mart.trade_cube_daily
UNION ALL SELECT 'mart', 'market_daily', count(*) FROM mart.market_daily
UNION ALL SELECT 'mart', 'portfolio_performance', count(*) FROM mart.portfolio_performance
UNION ALL SELECT 'mart', 'portfolio_performance_customer', count(*) FROM mart.portfolio_performance_customer
UNION ALL SELECT 'mart', 'risk_concentration', count(*) FROM mart.risk_concentration
UNION ALL SELECT 'mart', 'customer_concentration', count(*) FROM mart.customer_concentration
UNION ALL SELECT 'mart', 'suitability_mismatch', count(*) FROM mart.suitability_mismatch
UNION ALL SELECT 'mart', 'fee_revenue', count(*) FROM mart.fee_revenue
UNION ALL SELECT 'mart', 'promo_uplift', count(*) FROM mart.promo_uplift
UNION ALL SELECT 'mart', 'churn_cohort', count(*) FROM mart.churn_cohort
UNION ALL SELECT 'audit', 'etl_batch', count(*) FROM audit.etl_batch
UNION ALL SELECT 'audit', 'dq_result', count(*) FROM audit.dq_result
UNION ALL SELECT 'audit', 'dq_quarantine', count(*) FROM audit.dq_quarantine;

COMMENT ON VIEW mart.etl_layer_counts IS
  'Jumlah baris (count(*)) per tabel DW untuk halaman Proses ETL. Tanpa tabel alert kepatuhan (anti tipping-off).';

GRANT SELECT ON mart.etl_layer_counts
  TO r_exec, r_ops, r_finance, r_marketing, r_risk, r_compliance;

RESET ROLE;
