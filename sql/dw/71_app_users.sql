-- ===== sql/dw/71_app_users.sql : jalankan sebagai qb_admin (-v demo_pw=...) =====
-- Menambahkan user login demo untuk peran r_risk, r_exec, dan r_ops
-- (melengkapi u_compliance, u_finance, u_marketing dari 00_roles_schemas.sql)
-- serta memberikan GRANT SELECT minimum pada skema audit khusus untuk r_ops.

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'u_risk') THEN
    CREATE ROLE u_risk LOGIN IN ROLE r_risk;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'u_exec') THEN
    CREATE ROLE u_exec LOGIN IN ROLE r_exec;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'u_ops') THEN
    CREATE ROLE u_ops LOGIN IN ROLE r_ops;
  END IF;
END
$$;

GRANT r_risk TO u_risk;
GRANT r_exec TO u_exec;
GRANT r_ops  TO u_ops;

ALTER ROLE u_risk WITH LOGIN PASSWORD :'demo_pw';
ALTER ROLE u_exec WITH LOGIN PASSWORD :'demo_pw';
ALTER ROLE u_ops  WITH LOGIN PASSWORD :'demo_pw';

ALTER ROLE u_risk SET log_statement = 'all';
ALTER ROLE u_exec SET log_statement = 'all';
ALTER ROLE u_ops  SET log_statement = 'all';

-- Halaman Kualitas Data dan ETL hanya untuk r_ops (tanpa membuka audit.dq_quarantine.payload)
SET ROLE qb_etl;
GRANT USAGE ON SCHEMA audit TO r_ops;
GRANT SELECT ON audit.etl_batch, audit.dq_result TO r_ops;

-- Anti tipping-off: mart.compliance_alert_summary adalah MV agregat TANPA RLS yang memuat
-- jumlah alert AML (STRUCTURING, PASS_THROUGH). r_risk cukup membaca mart.compliance_alerts
-- yang disaring RLS (p_risk_non_aml). REVOKE idempoten; dijalankan sebagai qb_etl (pemberi GRANT
-- di 70_grants_rls.sql). Jalankan file ini SETELAH 70_grants_rls.sql.
REVOKE SELECT ON mart.compliance_alert_summary FROM r_risk;
RESET ROLE;
