# QuantBerg DW — paket SQL dan test (sudah diuji di PostgreSQL 16)

Salin folder `sql/` dan `tests/` ke root repo `quantberg-dw/`.

## Urutan menjalankan
1. OLTP (port 5433): `sql/oltp/01_tables.sql`, lalu `02_roles.sql` (`-v extract_pw=...`). Setelah generator selesai: `03_sync_sequences.sql`.
2. DW (port 5434): `sql/dw/00_roles_schemas.sql` sebagai qb_admin (`-v etl_pw=... -v demo_pw=...`),
   lalu `10_audit`, `20_stg`, `30_int`, `40_dims`, `50_facts`, `60_marts`, `70_grants_rls` sebagai qb_etl.
3. ETL (dipanggil Python, parameter `%(nama)s`, psycopg ClientCursor):
   `sql/etl/10_stg_to_int.sql` → `20_dims.sql` → `30_facts.sql` → `40_portfolio_month.sql` (per bulan) → `50_refresh_marts.sql`.

## Test
    set -a; source .env; set +a
    PGHOST=localhost PGPORT=5434 pytest -q tests/test_sql_pipeline.py

Hasil di lingkungan uji: 4 passed (initial window, daily window, idempoten, alert + RLS + quant).
