-- ===== sql/dw/72_app_freshness.sql : jalankan sebagai qb_etl (pemilik objek) =====
-- View lencana kesegaran data global untuk seluruh peran aplikasi BI.
-- Berjalan dengan hak pemilik view (qb_etl) sehingga peran non-ops dapat membaca
-- status batch ETL SUCCESS terakhir tanpa diberi izin ke skema audit.

CREATE OR REPLACE VIEW mart.app_freshness AS
SELECT
  max(finished_at)                               AS last_success_at,
  (max(window_end) - interval '1 day')::date     AS data_until
FROM audit.etl_batch
WHERE status = 'SUCCESS';

GRANT SELECT ON mart.app_freshness
  TO r_exec, r_ops, r_finance, r_marketing, r_risk, r_compliance;
