-- jalankan sebagai qb_etl
CREATE TABLE audit.etl_batch (
  batch_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  dag_id       text NOT NULL,
  run_id       text NOT NULL,
  window_start timestamptz NOT NULL,
  window_end   timestamptz NOT NULL,
  started_at   timestamptz NOT NULL DEFAULT now(),
  finished_at  timestamptz,
  status       text NOT NULL DEFAULT 'RUNNING',      -- RUNNING | SUCCESS | FAILED
  row_counts   jsonb NOT NULL DEFAULT '{}'::jsonb);

CREATE TABLE audit.dq_result (
  dq_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  batch_id     bigint REFERENCES audit.etl_batch,
  check_name   text NOT NULL,
  table_name   text NOT NULL,
  severity     text NOT NULL,                         -- CRITICAL | WARN
  failed_rows  bigint NOT NULL,
  passed       boolean NOT NULL,
  checked_at   timestamptz NOT NULL DEFAULT now());

CREATE TABLE audit.dq_quarantine (
  q_id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  batch_id     bigint REFERENCES audit.etl_batch,
  source_table text NOT NULL,
  natural_key  text NOT NULL,
  reason       text NOT NULL,
  payload      jsonb NOT NULL,
  quarantined_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (source_table, natural_key, reason));       -- jalan ulang tidak menggandakan karantina
