-- ===== sql/dw/73_demo_users.sql : jalankan sebagai qb_admin =====
-- Sandi demo publik untuk presentasi lokal; di produksi identitas berasal dari SSO perusahaan.
--
-- Akun demo berbahasa manusia, satu per peran aplikasi. Aditif dan idempoten:
-- tidak mengubah role/user lama (r_*, u_*, qb_etl, qb_admin), tabel, mart, RLS, atau grant lama.
-- Hak akses diwarisi dari keanggotaan r_*; kebijakan RLS memakai TO r_risk / TO r_compliance
-- sehingga user baru otomatis ikut tersaring. Tanpa SUPERUSER, BYPASSRLS, CREATEROLE, CREATEDB.

DO $$
DECLARE
  pair text[];
BEGIN
  FOREACH pair SLICE 1 IN ARRAY ARRAY[
    ['eksekutif',   'r_exec'],
    ['operasional', 'r_ops'],
    ['keuangan',    'r_finance'],
    ['pemasaran',   'r_marketing'],
    ['risiko',      'r_risk'],
    ['kepatuhan',   'r_compliance']
  ] LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = pair[1]) THEN
      EXECUTE format('CREATE ROLE %I LOGIN IN ROLE %I', pair[1], pair[2]);
    END IF;
  END LOOP;
END
$$;

GRANT r_exec       TO eksekutif;
GRANT r_ops        TO operasional;
GRANT r_finance    TO keuangan;
GRANT r_marketing  TO pemasaran;
GRANT r_risk       TO risiko;
GRANT r_compliance TO kepatuhan;

ALTER ROLE eksekutif   WITH LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEROLE NOCREATEDB PASSWORD 'eksekutifacc';
ALTER ROLE operasional WITH LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEROLE NOCREATEDB PASSWORD 'operasionalacc';
ALTER ROLE keuangan    WITH LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEROLE NOCREATEDB PASSWORD 'keuanganacc';
ALTER ROLE pemasaran   WITH LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEROLE NOCREATEDB PASSWORD 'pemasaranacc';
ALTER ROLE risiko      WITH LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEROLE NOCREATEDB PASSWORD 'risikoacc';
ALTER ROLE kepatuhan   WITH LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEROLE NOCREATEDB PASSWORD 'kepatuhanacc';

-- Jejak akses: setiap pernyataan akun demo tercatat di log server
ALTER ROLE eksekutif   SET log_statement = 'all';
ALTER ROLE operasional SET log_statement = 'all';
ALTER ROLE keuangan    SET log_statement = 'all';
ALTER ROLE pemasaran   SET log_statement = 'all';
ALTER ROLE risiko      SET log_statement = 'all';
ALTER ROLE kepatuhan   SET log_statement = 'all';
