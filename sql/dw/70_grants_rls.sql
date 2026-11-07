-- ===== sql/dw/70_grants_rls.sql : dijalankan sebagai qb_etl (pemilik objek) =====
GRANT USAGE ON SCHEMA mart TO r_compliance, r_risk, r_finance, r_marketing, r_exec, r_ops;
GRANT USAGE ON SCHEMA edw  TO r_compliance;
GRANT SELECT ON ALL TABLES IN SCHEMA edw TO r_compliance;

GRANT SELECT ON mart.brokerage_daily, mart.trade_cube_daily, mart.market_daily        TO r_ops, r_exec;
GRANT SELECT ON mart.risk_concentration, mart.customer_concentration,
               mart.suitability_mismatch, mart.compliance_alert_summary              TO r_risk, r_compliance;
GRANT SELECT ON mart.compliance_alerts                                               TO r_risk, r_compliance;
GRANT SELECT ON mart.portfolio_performance_customer                                  TO r_compliance;
GRANT SELECT ON mart.fee_revenue, mart.executive_monthly                             TO r_finance;
GRANT SELECT ON mart.churn_cohort, mart.promo_uplift, mart.portfolio_performance,
               mart.market_daily                                                     TO r_marketing;
GRANT SELECT ON mart.executive_monthly, mart.portfolio_performance, mart.fee_revenue TO r_exec;

-- Row Level Security: alert AML hanya untuk Compliance (larangan tipping-off),
-- Risk hanya melihat alert NORMAL. Pemilik tabel (qb_etl) tidak terkena RLS sehingga ETL tetap bisa menulis.
ALTER TABLE mart.compliance_alerts ENABLE ROW LEVEL SECURITY;
CREATE POLICY p_compliance_all ON mart.compliance_alerts FOR SELECT TO r_compliance USING (true);
CREATE POLICY p_risk_non_aml   ON mart.compliance_alerts FOR SELECT TO r_risk       USING (sensitivity <> 'AML');
