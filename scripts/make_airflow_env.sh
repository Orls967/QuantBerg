#!/usr/bin/env bash
# Membuat airflow/.env dari .env.local: DSN yang tadinya localhost menjadi host.docker.internal (dilihat dari dalam kontainer).
set -euo pipefail
test -f .env.local || { echo ".env.local tidak ditemukan (jalankan dari root proyek)"; exit 1; }
mkdir -p airflow/logs data/raw/prices/daily data/raw/fx/daily exports/tableau
grep -E '^(QB_OLTP_APP_DSN|QB_OLTP_RO_DSN|QB_DW_DSN|QB_PII_SALT)=' .env.local \
  | sed 's/@localhost:/@host.docker.internal:/' > airflow/.env
echo "QB_PROJECT_DIR=/opt/project" >> airflow/.env
echo "AIRFLOW_UID=50000" >> airflow/.env
echo "airflow/.env dibuat:"; sed -E 's#(://[^:]+:)[^@]+@#\1****@#; s#^(QB_PII_SALT=).*#\1****#' airflow/.env
