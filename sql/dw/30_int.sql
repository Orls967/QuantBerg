-- ===== integration: bersih, bertipe, persisten (upsert per kunci natural) =====
CREATE TABLE int.customers (customer_id bigint PRIMARY KEY, cif_no text, nik_hash text, name_masked text,
  email_domain text, is_email_valid boolean, birth_date date, gender text, city text, province text,
  occupation text, income_band text, risk_profile text, kyc_status text, registered_at timestamptz,
  updated_at timestamptz, closed_at timestamptz);
CREATE TABLE int.customer_profile_history (hist_id bigint PRIMARY KEY, customer_id bigint NOT NULL,
  risk_profile text, income_band text, kyc_status text, city text, effective_at timestamptz NOT NULL);
CREATE INDEX ON int.customer_profile_history (customer_id, effective_at);
CREATE TABLE int.accounts (account_id bigint PRIMARY KEY, customer_id bigint NOT NULL, sid text,
  rdn_bank text, status text, opened_at timestamptz, updated_at timestamptz);
CREATE TABLE int.instruments (instrument_id bigint PRIMARY KEY, symbol text UNIQUE NOT NULL, name text,
  asset_class text, sector text, fund_type text, mi_code text, risk_level int, is_lq45 boolean, board text,
  lot_size int, is_tradable boolean, listed_at date, updated_at timestamptz);
CREATE TABLE int.instrument_history (hist_id bigint PRIMARY KEY, instrument_id bigint NOT NULL,
  risk_level int, is_lq45 boolean, board text, effective_at timestamptz NOT NULL);
CREATE INDEX ON int.instrument_history (instrument_id, effective_at);
CREATE TABLE int.channels (channel_code text PRIMARY KEY, channel_name text);
CREATE TABLE int.promotions (promo_code text PRIMARY KEY, promo_name text, promo_type text,
  start_date date, end_date date, fee_discount_pct numeric(5,2));
CREATE TABLE int.orders (order_id bigint PRIMARY KEY, account_id bigint, customer_id bigint,
  instrument_id bigint, channel_code text, promo_code text, side text, order_type text,
  order_units numeric(20,4), order_amount numeric(18,2), limit_price numeric(18,4), status text,
  reject_reason text, is_override boolean, created_at timestamptz, updated_at timestamptz);
CREATE INDEX ON int.orders (updated_at);
CREATE TABLE int.trades (trade_id bigint PRIMARY KEY, order_id bigint NOT NULL, trade_at timestamptz,
  units numeric(20,4), price numeric(18,4), gross_amount numeric(18,2), settlement_date date,
  fee_broker numeric(18,2) NOT NULL DEFAULT 0, tax numeric(18,2) NOT NULL DEFAULT 0, updated_at timestamptz);
CREATE INDEX ON int.trades (order_id);
CREATE INDEX ON int.trades (updated_at);
CREATE TABLE int.cash_movements (movement_id bigint PRIMARY KEY, account_id bigint, customer_id bigint,
  movement_type text, amount numeric(18,2), bank_code text, channel_code text, status text,
  created_at timestamptz, updated_at timestamptz);
CREATE TABLE int.market_price_daily (instrument_id bigint NOT NULL, date date NOT NULL,
  open numeric(18,4), high numeric(18,4), low numeric(18,4), close numeric(18,4) NOT NULL,
  adj_close numeric(18,4), volume bigint, is_price_estimated boolean NOT NULL DEFAULT false,
  source text NOT NULL, PRIMARY KEY (instrument_id, date));
CREATE TABLE int.fx_daily (currency text NOT NULL, date date NOT NULL, idr_per_unit numeric(18,4) NOT NULL,
  is_rate_carried boolean NOT NULL DEFAULT false, PRIMARY KEY (currency, date));
CREATE TABLE int.ref_bi_rate (month text PRIMARY KEY, bi_rate numeric(9,6) NOT NULL);       -- 0.0350 = 3,50%
CREATE TABLE int.ref_fee_schedule (effective_from date, effective_to date, asset_class text, side text,
  fee_type text, rate numeric(9,6), min_fee_idr numeric(18,2),
  PRIMARY KEY (asset_class, side, fee_type, effective_from));
CREATE TABLE int.ref_risk_matrix (risk_profile text PRIMARY KEY, max_risk_level int NOT NULL);
