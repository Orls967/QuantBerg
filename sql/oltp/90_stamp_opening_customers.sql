-- Perbaikan sumber (OLTP): nasabah pembuka yang punya perubahan profil SEBELUM tanggal migrasi 2020-12-01
-- tidak pernah terambil ETL (jendela dimulai 2020-12-01). Beri stempel tanggal migrasi, urutan versi tetap.
-- Jalankan: docker exec -i qb_oltp psql -U qb_admin -d qb_oltp -v ON_ERROR_STOP=1 < sql/oltp/90_stamp_opening_customers.sql
BEGIN;
SELECT count(*) AS nasabah_updated_at_sebelum_2020_12_01 FROM ops.customers WHERE updated_at < timestamptz '2020-12-01 00:00:00+07';
SELECT count(*) AS baris_riwayat_sebelum_2020_12_01 FROM ops.customer_profile_history WHERE effective_at < timestamptz '2020-12-01 00:00:00+07';

UPDATE ops.customer_profile_history h
SET effective_at = timestamptz '2020-12-01 00:00:00+07' + x.rn * interval '1 second'
FROM (SELECT hist_id, row_number() OVER (PARTITION BY customer_id ORDER BY effective_at, hist_id) AS rn
      FROM ops.customer_profile_history
      WHERE customer_id IN (SELECT customer_id FROM ops.customers WHERE updated_at < timestamptz '2020-12-01 00:00:00+07')
        AND effective_at < timestamptz '2020-12-01 00:00:00+07') x
WHERE h.hist_id = x.hist_id;

UPDATE ops.customers SET updated_at = timestamptz '2020-12-01 00:00:00+07'
WHERE updated_at < timestamptz '2020-12-01 00:00:00+07';

SELECT count(*) AS sisa_nasabah_sebelum_2020_12_01_harus_0 FROM ops.customers WHERE updated_at < timestamptz '2020-12-01 00:00:00+07';
SELECT count(*) AS sisa_riwayat_sebelum_2020_12_01_harus_0 FROM ops.customer_profile_history WHERE effective_at < timestamptz '2020-12-01 00:00:00+07';
COMMIT;
