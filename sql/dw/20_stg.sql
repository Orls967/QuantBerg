-- ===== staging: salinan mentah per batch, semua kolom text =====
CREATE TABLE stg.customers (customer_id text, cif_no text, nik_hash text, name_masked text, email_domain text,
  is_email_valid text, phone_last3 text, birth_date text, gender text, city text, province text, occupation text,
  income_band text, risk_profile text, kyc_status text, registered_at text, updated_at text, closed_at text);
CREATE TABLE stg.customer_profile_history (hist_id text, customer_id text, risk_profile text, income_band text,
  kyc_status text, city text, effective_at text);
CREATE TABLE stg.accounts (account_id text, customer_id text, sid text, rdn_bank text, status text,
  opened_at text, updated_at text);
CREATE TABLE stg.instruments (instrument_id text, symbol text, name text, asset_class text, sector text,
  fund_type text, mi_code text, risk_level text, is_lq45 text, board text, lot_size text, is_tradable text,
  listed_at text, updated_at text);
CREATE TABLE stg.instrument_history (hist_id text, instrument_id text, risk_level text, is_lq45 text,
  board text, effective_at text);
CREATE TABLE stg.channels (channel_code text, channel_name text);
CREATE TABLE stg.promotions (promo_code text, promo_name text, promo_type text, start_date text,
  end_date text, fee_discount_pct text);
CREATE TABLE stg.orders (order_id text, account_id text, instrument_id text, channel_code text, promo_code text,
  side text, order_type text, order_units text, order_amount text, limit_price text, status text,
  reject_reason text, is_suitability_override text, created_at text, updated_at text);
CREATE TABLE stg.trades (trade_id text, order_id text, trade_at text, units text, price text, gross_amount text,
  settlement_date text, created_at text, updated_at text);
CREATE TABLE stg.fee_charges (fee_id text, trade_id text, fee_type text, amount text, created_at text, updated_at text);
CREATE TABLE stg.cash_movements (movement_id text, account_id text, movement_type text, amount text,
  bank_code text, channel_code text, status text, created_at text, updated_at text);
CREATE TABLE stg.prices (symbol text, date text, open text, high text, low text, close text, adj_close text,
  volume text, source_file text);
CREATE TABLE stg.nav (fund_code text, date text, nav text, aum text, source_file text);
CREATE TABLE stg.fx (date text, currency text, idr_per_unit text);
CREATE TABLE stg.ref_bi_rate (month text, bi_rate_pct text);
CREATE TABLE stg.ref_fee_schedule (effective_from text, effective_to text, asset_class text, side text,
  fee_type text, rate text, min_fee_idr text);
CREATE TABLE stg.ref_risk_matrix (risk_profile text, max_risk_level text);
