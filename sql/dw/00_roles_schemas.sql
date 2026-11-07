-- jalankan sebagai qb_admin
CREATE ROLE qb_etl LOGIN PASSWORD :'etl_pw';
CREATE ROLE r_compliance NOLOGIN;
CREATE ROLE r_risk NOLOGIN;
CREATE ROLE r_finance NOLOGIN;
CREATE ROLE r_marketing NOLOGIN;
CREATE ROLE r_exec NOLOGIN;
CREATE ROLE r_ops NOLOGIN;
CREATE ROLE u_compliance LOGIN PASSWORD :'demo_pw' IN ROLE r_compliance;
CREATE ROLE u_finance    LOGIN PASSWORD :'demo_pw' IN ROLE r_finance;
CREATE ROLE u_marketing  LOGIN PASSWORD :'demo_pw' IN ROLE r_marketing;
ALTER ROLE u_compliance SET log_statement = 'all';   -- jejak akses masuk ke log server
ALTER ROLE u_finance    SET log_statement = 'all';
ALTER ROLE u_marketing  SET log_statement = 'all';

REVOKE ALL ON DATABASE qb_dw FROM PUBLIC;
GRANT CONNECT ON DATABASE qb_dw TO qb_etl, r_compliance, r_risk, r_finance, r_marketing, r_exec, r_ops;
GRANT TEMPORARY ON DATABASE qb_dw TO qb_etl;                      -- SCD2 memakai tabel sementara
ALTER DATABASE qb_dw SET timezone TO 'Asia/Jakarta';            -- date_key dihitung dalam WIB

CREATE SCHEMA stg   AUTHORIZATION qb_etl;
CREATE SCHEMA int   AUTHORIZATION qb_etl;
CREATE SCHEMA edw   AUTHORIZATION qb_etl;
CREATE SCHEMA mart  AUTHORIZATION qb_etl;
CREATE SCHEMA audit AUTHORIZATION qb_etl;
