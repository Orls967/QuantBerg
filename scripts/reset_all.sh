#!/usr/bin/env bash
# Mengosongkan OLTP dan membangun ulang skema DW (kosong). Dijalankan dari root proyek.
# Tidak menyentuh data/raw, role, atau database lain.
set -euo pipefail

echo "[1/3] kosongkan OLTP"
docker exec qb_oltp psql -U qb_admin -d qb_oltp -v ON_ERROR_STOP=1 -q \
  -c "TRUNCATE ops.customers, ops.instruments, ops.promotions, ops.sim_log RESTART IDENTITY CASCADE;"

echo "[2/3] hapus skema DW"
docker exec qb_dw psql -U qb_admin -d qb_dw -v ON_ERROR_STOP=1 -q \
  -c "DROP SCHEMA IF EXISTS stg, int, edw, mart, audit CASCADE;" \
  -c "CREATE SCHEMA stg AUTHORIZATION qb_etl;" -c "CREATE SCHEMA int AUTHORIZATION qb_etl;" \
  -c "CREATE SCHEMA edw AUTHORIZATION qb_etl;" -c "CREATE SCHEMA mart AUTHORIZATION qb_etl;" \
  -c "CREATE SCHEMA audit AUTHORIZATION qb_etl;"

echo "[3/3] buat ulang tabel DW"
for f in 10_audit 20_stg 30_int 40_dims 50_facts 60_marts 70_grants_rls; do
  ( echo "SET ROLE qb_etl;"; cat "sql/dw/$f.sql" ) | \
    docker exec -i qb_dw psql -U qb_admin -d qb_dw -v ON_ERROR_STOP=1 -q >/dev/null
  echo "  $f ok"
done
echo "selesai"
