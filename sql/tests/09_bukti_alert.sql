-- Verifikasi Tabel "Aturan alert kepatuhan" di laporan (HANYA SELECT)
\pset pager off
SELECT rule_code, sensitivity, count(*) AS alert, count(DISTINCT customer_id) AS nasabah
FROM mart.compliance_alerts GROUP BY 1,2 ORDER BY 1;
