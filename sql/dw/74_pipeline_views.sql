-- ===== sql/dw/74_pipeline_views.sql : jalankan sebagai qb_admin =====
-- Perbaikan 12 butir 5: volume baris fakta per batch ETL untuk halaman "Pipeline & ETL" (khusus r_ops).
-- Aditif dan idempoten (CREATE OR REPLACE VIEW). View dibuat sebagai qb_etl (pemilik skema mart/edw/audit)
-- sehingga r_ops cukup diberi SELECT pada view ini tanpa akses langsung ke skema edw.
-- Dibatasi 30 batch terakhir. Tidak membuat indeks atau MV baru.

SET ROLE qb_etl;

CREATE OR REPLACE VIEW mart.pipeline_volume AS
WITH last_batches AS (
  SELECT batch_id FROM audit.etl_batch ORDER BY batch_id DESC LIMIT 30
)
SELECT batch_id, 'fact_order'::text AS fact_name, count(*)::bigint AS row_count
FROM edw.fact_order WHERE batch_id IN (SELECT batch_id FROM last_batches) GROUP BY batch_id
UNION ALL
SELECT batch_id, 'fact_trade'::text, count(*)::bigint
FROM edw.fact_trade WHERE batch_id IN (SELECT batch_id FROM last_batches) GROUP BY batch_id
UNION ALL
SELECT batch_id, 'fact_cash_movement'::text, count(*)::bigint
FROM edw.fact_cash_movement WHERE batch_id IN (SELECT batch_id FROM last_batches) GROUP BY batch_id
UNION ALL
SELECT batch_id, 'fact_portfolio_monthly'::text, count(*)::bigint
FROM edw.fact_portfolio_monthly WHERE batch_id IN (SELECT batch_id FROM last_batches) GROUP BY batch_id;

COMMENT ON VIEW mart.pipeline_volume IS
  'Jumlah baris fakta (order, trade, cash movement, portfolio monthly) per batch_id, 30 batch terakhir. Untuk halaman Pipeline & ETL.';

GRANT SELECT ON mart.pipeline_volume TO r_ops;

RESET ROLE;
