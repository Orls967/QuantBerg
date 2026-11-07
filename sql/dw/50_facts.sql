-- ===== fakta =====
CREATE TABLE edw.fact_order (                        -- accumulating snapshot
  order_id           bigint NOT NULL,                -- degenerate dimension
  created_date_key   int NOT NULL,
  filled_date_key    int NOT NULL DEFAULT -1,
  settled_date_key   int NOT NULL DEFAULT -1,
  customer_sk        bigint NOT NULL,
  instrument_sk      bigint NOT NULL,
  channel_sk         smallint NOT NULL,
  promo_sk           int NOT NULL,
  order_profile_sk   smallint NOT NULL,
  order_units        numeric(20,4),
  order_amount_idr   numeric(18,2),
  filled_units       numeric(20,4) NOT NULL DEFAULT 0,
  filled_amount_idr  numeric(18,2) NOT NULL DEFAULT 0,
  lag_fill_days      int,
  lag_settle_days    int,
  reject_reason      text,                           -- degenerate: alasan order ditolak
  created_at         timestamptz NOT NULL,
  updated_at         timestamptz NOT NULL,
  batch_id           bigint,
  PRIMARY KEY (order_id, created_date_key)           -- kunci partisi wajib ikut PK
) PARTITION BY RANGE (created_date_key);

CREATE TABLE edw.fact_trade (                        -- transaction
  trade_id            bigint NOT NULL,
  order_id            bigint NOT NULL,               -- degenerate dimension
  trade_date_key      int NOT NULL,
  settlement_date_key int NOT NULL,
  customer_sk         bigint NOT NULL,
  instrument_sk       bigint NOT NULL,
  channel_sk          smallint NOT NULL,
  promo_sk            int NOT NULL,
  order_profile_sk    smallint NOT NULL,
  units               numeric(20,4) NOT NULL,
  price               numeric(18,4) NOT NULL,
  gross_amount_idr    numeric(18,2) NOT NULL,
  fee_broker_idr      numeric(18,2) NOT NULL DEFAULT 0,
  tax_idr             numeric(18,2) NOT NULL DEFAULT 0,
  fee_expected_idr    numeric(18,2) NOT NULL DEFAULT 0,
  fee_waived_idr      numeric(18,2) NOT NULL DEFAULT 0,
  fee_variance_idr    numeric(18,2) NOT NULL DEFAULT 0,
  batch_id            bigint,
  PRIMARY KEY (trade_id, trade_date_key)
) PARTITION BY RANGE (trade_date_key);

CREATE TABLE edw.fact_portfolio_monthly (            -- periodic snapshot bulanan
  month_end_date_key  int NOT NULL,
  customer_id         bigint NOT NULL,
  instrument_id       bigint NOT NULL,
  customer_sk         bigint NOT NULL,
  instrument_sk       bigint NOT NULL,
  units_end           numeric(20,4) NOT NULL,
  cum_buy_units       numeric(20,4) NOT NULL,
  cum_buy_amount_idr  numeric(18,2) NOT NULL,
  avg_cost            numeric(18,4),
  close_price         numeric(18,4),
  market_value_idr    numeric(18,2),
  unrealized_pnl_idr  numeric(18,2),
  net_flow_idr        numeric(18,2) NOT NULL DEFAULT 0,
  batch_id            bigint,
  PRIMARY KEY (month_end_date_key, customer_id, instrument_id)
) PARTITION BY RANGE (month_end_date_key);

DO $$
BEGIN
  FOR y IN 2021..2027 LOOP
    EXECUTE format('CREATE TABLE edw.fact_order_%s PARTITION OF edw.fact_order FOR VALUES FROM (%s) TO (%s)', y, y*10000, (y+1)*10000);
    EXECUTE format('CREATE TABLE edw.fact_trade_%s PARTITION OF edw.fact_trade FOR VALUES FROM (%s) TO (%s)', y, y*10000, (y+1)*10000);
    EXECUTE format('CREATE TABLE edw.fact_portfolio_monthly_%s PARTITION OF edw.fact_portfolio_monthly FOR VALUES FROM (%s) TO (%s)', y, y*10000, (y+1)*10000);
  END LOOP;
END $$;
CREATE TABLE edw.fact_order_default PARTITION OF edw.fact_order DEFAULT;
CREATE TABLE edw.fact_trade_default PARTITION OF edw.fact_trade DEFAULT;
CREATE TABLE edw.fact_portfolio_monthly_default PARTITION OF edw.fact_portfolio_monthly DEFAULT;

CREATE TABLE edw.fact_cash_movement (                -- transaction
  movement_id        bigint PRIMARY KEY,
  date_key           int NOT NULL,
  customer_sk        bigint NOT NULL,
  channel_sk         smallint NOT NULL,
  cash_profile_sk    smallint NOT NULL,
  amount_idr         numeric(18,2) NOT NULL,
  signed_amount_idr  numeric(18,2) NOT NULL,         -- + top-up, - tarik, 0 jika gagal
  created_at         timestamptz NOT NULL,
  batch_id           bigint);

CREATE TABLE edw.fact_market_price_daily (           -- periodic snapshot harian
  date_key           int NOT NULL,
  instrument_id      bigint NOT NULL,
  instrument_sk      bigint NOT NULL,
  open               numeric(18,4),
  high               numeric(18,4),
  low                numeric(18,4),
  close              numeric(18,4) NOT NULL,
  adj_close          numeric(18,4),
  volume             bigint,
  return_1d          numeric(12,8),
  is_price_estimated boolean NOT NULL DEFAULT false,
  source             text NOT NULL,                  -- yfinance | nav_file | carry_forward
  batch_id           bigint,
  PRIMARY KEY (date_key, instrument_id));

CREATE TABLE edw.fact_fx_daily (
  date_key        int NOT NULL,
  currency_sk     smallint NOT NULL,
  idr_per_unit    numeric(18,4) NOT NULL,
  is_rate_carried boolean NOT NULL DEFAULT false,
  batch_id        bigint,
  PRIMARY KEY (date_key, currency_sk));

-- indeks
CREATE INDEX ON edw.fact_order USING brin (created_date_key);
CREATE INDEX ON edw.fact_order (customer_sk);
CREATE INDEX ON edw.fact_trade USING brin (trade_date_key);
CREATE INDEX ON edw.fact_trade (customer_sk);
CREATE INDEX ON edw.fact_trade (instrument_sk);
CREATE INDEX ON edw.fact_cash_movement (date_key);
CREATE INDEX ON edw.fact_cash_movement (customer_sk, date_key);
CREATE INDEX ON edw.fact_portfolio_monthly (customer_id, month_end_date_key);
