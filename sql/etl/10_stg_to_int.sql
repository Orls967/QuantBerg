-- ===== stg -> int : cleansing, DQ, upsert =====
-- parameter: %(batch_id)s, %(window_start)s, %(window_end)s, %(price_from)s
-- referensi kecil (dimuat penuh setiap run; hanya diganti jika stg terisi)
INSERT INTO int.channels SELECT channel_code, channel_name FROM stg.channels
ON CONFLICT (channel_code) DO UPDATE SET channel_name = EXCLUDED.channel_name;

INSERT INTO int.promotions
SELECT promo_code, promo_name, promo_type, start_date::date, end_date::date, fee_discount_pct::numeric FROM stg.promotions
ON CONFLICT (promo_code) DO UPDATE SET promo_name = EXCLUDED.promo_name, promo_type = EXCLUDED.promo_type,
  start_date = EXCLUDED.start_date, end_date = EXCLUDED.end_date, fee_discount_pct = EXCLUDED.fee_discount_pct;

INSERT INTO int.ref_bi_rate SELECT month, bi_rate_pct::numeric / 100 FROM stg.ref_bi_rate
ON CONFLICT (month) DO UPDATE SET bi_rate = EXCLUDED.bi_rate;

DELETE FROM int.ref_fee_schedule WHERE EXISTS (SELECT 1 FROM stg.ref_fee_schedule);
INSERT INTO int.ref_fee_schedule
SELECT effective_from::date, effective_to::date, asset_class, side, fee_type, rate::numeric, min_fee_idr::numeric
FROM stg.ref_fee_schedule;

DELETE FROM int.ref_risk_matrix WHERE EXISTS (SELECT 1 FROM stg.ref_risk_matrix);
INSERT INTO int.ref_risk_matrix SELECT lower(btrim(risk_profile)), max_risk_level::int FROM stg.ref_risk_matrix;

-- nasabah (PII sudah di-hash/masking oleh Python sebelum masuk stg)
INSERT INTO int.customers
SELECT customer_id::bigint, cif_no, nik_hash, name_masked, email_domain, is_email_valid::boolean, birth_date::date,
       gender, initcap(btrim(city)), initcap(btrim(province)), occupation, income_band, lower(btrim(risk_profile)),
       kyc_status, registered_at::timestamptz, updated_at::timestamptz, closed_at::timestamptz
FROM stg.customers
ON CONFLICT (customer_id) DO UPDATE SET cif_no = EXCLUDED.cif_no, nik_hash = EXCLUDED.nik_hash,
  name_masked = EXCLUDED.name_masked, email_domain = EXCLUDED.email_domain, is_email_valid = EXCLUDED.is_email_valid,
  birth_date = EXCLUDED.birth_date, gender = EXCLUDED.gender, city = EXCLUDED.city, province = EXCLUDED.province,
  occupation = EXCLUDED.occupation, income_band = EXCLUDED.income_band, risk_profile = EXCLUDED.risk_profile,
  kyc_status = EXCLUDED.kyc_status, registered_at = EXCLUDED.registered_at, updated_at = EXCLUDED.updated_at,
  closed_at = EXCLUDED.closed_at;

INSERT INTO int.customer_profile_history
SELECT hist_id::bigint, customer_id::bigint, lower(btrim(risk_profile)), income_band, kyc_status,
       initcap(btrim(city)), effective_at::timestamptz
FROM stg.customer_profile_history
ON CONFLICT (hist_id) DO NOTHING;

INSERT INTO int.accounts
SELECT account_id::bigint, customer_id::bigint, sid, rdn_bank, status, opened_at::timestamptz, updated_at::timestamptz
FROM stg.accounts
ON CONFLICT (account_id) DO UPDATE SET status = EXCLUDED.status, rdn_bank = EXCLUDED.rdn_bank,
  updated_at = EXCLUDED.updated_at;

INSERT INTO int.instruments
SELECT instrument_id::bigint, symbol, name, asset_class, sector, fund_type, mi_code, risk_level::int,
       is_lq45::boolean, board, lot_size::int, is_tradable::boolean, listed_at::date, updated_at::timestamptz
FROM stg.instruments
ON CONFLICT (instrument_id) DO UPDATE SET symbol = EXCLUDED.symbol, name = EXCLUDED.name,
  asset_class = EXCLUDED.asset_class, sector = EXCLUDED.sector, fund_type = EXCLUDED.fund_type,
  mi_code = EXCLUDED.mi_code, risk_level = EXCLUDED.risk_level, is_lq45 = EXCLUDED.is_lq45, board = EXCLUDED.board,
  lot_size = EXCLUDED.lot_size, is_tradable = EXCLUDED.is_tradable, listed_at = EXCLUDED.listed_at,
  updated_at = EXCLUDED.updated_at;

INSERT INTO int.instrument_history
SELECT hist_id::bigint, instrument_id::bigint, risk_level::int, is_lq45::boolean, board, effective_at::timestamptz
FROM stg.instrument_history
ON CONFLICT (hist_id) DO NOTHING;

-- order: karantina timestamp masa depan
INSERT INTO audit.dq_quarantine (batch_id, source_table, natural_key, reason, payload)
SELECT %(batch_id)s, 'orders', s.order_id, 'FUTURE_TIMESTAMP', to_jsonb(s)
FROM stg.orders s
WHERE s.created_at::timestamptz > %(window_end)s::timestamptz + interval '1 day'
ON CONFLICT DO NOTHING;

INSERT INTO int.orders
SELECT s.order_id::bigint, s.account_id::bigint, a.customer_id, s.instrument_id::bigint, s.channel_code,
       s.promo_code, s.side, s.order_type, s.order_units::numeric, s.order_amount::numeric,
       s.limit_price::numeric, s.status, s.reject_reason, s.is_suitability_override::boolean,
       s.created_at::timestamptz, s.updated_at::timestamptz
FROM stg.orders s
LEFT JOIN int.accounts a ON a.account_id = s.account_id::bigint
WHERE s.created_at::timestamptz <= %(window_end)s::timestamptz + interval '1 day'
ON CONFLICT (order_id) DO UPDATE SET status = EXCLUDED.status, reject_reason = EXCLUDED.reject_reason,
  order_units = EXCLUDED.order_units, order_amount = EXCLUDED.order_amount, channel_code = EXCLUDED.channel_code,
  promo_code = EXCLUDED.promo_code, is_override = EXCLUDED.is_override, updated_at = EXCLUDED.updated_at;

-- trade: karantina harga tidak valid, order induk tidak ada, double posting
INSERT INTO audit.dq_quarantine (batch_id, source_table, natural_key, reason, payload)
SELECT %(batch_id)s, 'trades', s.trade_id, 'INVALID_PRICE', to_jsonb(s)
FROM stg.trades s WHERE s.price IS NULL OR s.price::numeric <= 0
ON CONFLICT DO NOTHING;

INSERT INTO audit.dq_quarantine (batch_id, source_table, natural_key, reason, payload)
SELECT %(batch_id)s, 'trades', s.trade_id, 'ORPHAN_ORDER', to_jsonb(s)
FROM stg.trades s
WHERE NOT EXISTS (SELECT 1 FROM int.orders o WHERE o.order_id = s.order_id::bigint)
ON CONFLICT DO NOTHING;

INSERT INTO audit.dq_quarantine (batch_id, source_table, natural_key, reason, payload)
SELECT %(batch_id)s, 'trades', s.trade_id, 'DUPLICATE_POSTING', to_jsonb(s)
FROM (SELECT s.*, min(s.trade_id::bigint) OVER (PARTITION BY s.order_id, s.trade_at, s.units, s.price) AS first_id
      FROM stg.trades s) s
WHERE s.trade_id::bigint > s.first_id
   OR EXISTS (SELECT 1 FROM int.trades t
              WHERE t.order_id = s.order_id::bigint AND t.trade_at = s.trade_at::timestamptz
                AND t.units = s.units::numeric AND t.price = s.price::numeric AND t.trade_id < s.trade_id::bigint)
ON CONFLICT DO NOTHING;

INSERT INTO int.trades (trade_id, order_id, trade_at, units, price, gross_amount, settlement_date,
                        fee_broker, tax, updated_at)
SELECT s.trade_id::bigint, s.order_id::bigint, s.trade_at::timestamptz, s.units::numeric, s.price::numeric,
       s.gross_amount::numeric, s.settlement_date::date, coalesce(f.fee_broker, 0), coalesce(f.tax, 0),
       s.updated_at::timestamptz
FROM stg.trades s
LEFT JOIN (SELECT trade_id::bigint AS trade_id,
                  sum(amount::numeric) FILTER (WHERE fee_type = 'BROKER')  AS fee_broker,
                  sum(amount::numeric) FILTER (WHERE fee_type = 'TAX_PPH') AS tax
           FROM stg.fee_charges GROUP BY 1) f ON f.trade_id = s.trade_id::bigint
WHERE NOT EXISTS (SELECT 1 FROM audit.dq_quarantine q
                  WHERE q.source_table = 'trades' AND q.natural_key = s.trade_id)
ON CONFLICT (trade_id) DO UPDATE SET units = EXCLUDED.units, price = EXCLUDED.price,
  gross_amount = EXCLUDED.gross_amount, settlement_date = EXCLUDED.settlement_date,
  fee_broker = EXCLUDED.fee_broker, tax = EXCLUDED.tax, updated_at = EXCLUDED.updated_at;

-- mutasi dana: karantina nominal <= 0
INSERT INTO audit.dq_quarantine (batch_id, source_table, natural_key, reason, payload)
SELECT %(batch_id)s, 'cash_movements', s.movement_id, 'NON_POSITIVE_AMOUNT', to_jsonb(s)
FROM stg.cash_movements s WHERE s.amount IS NULL OR s.amount::numeric <= 0
ON CONFLICT DO NOTHING;

INSERT INTO int.cash_movements
SELECT s.movement_id::bigint, s.account_id::bigint, a.customer_id, s.movement_type, s.amount::numeric,
       upper(btrim(s.bank_code)), s.channel_code, s.status, s.created_at::timestamptz, s.updated_at::timestamptz
FROM stg.cash_movements s
LEFT JOIN int.accounts a ON a.account_id = s.account_id::bigint
WHERE s.amount::numeric > 0
ON CONFLICT (movement_id) DO UPDATE SET status = EXCLUDED.status, amount = EXCLUDED.amount,
  updated_at = EXCLUDED.updated_at;

-- harga saham + IHSG (yfinance; simbol sudah dipetakan Python: BBCA.JK -> BBCA, ^JKSE -> IHSG)
INSERT INTO audit.dq_quarantine (batch_id, source_table, natural_key, reason, payload)
SELECT %(batch_id)s, 'prices', s.symbol || '|' || s.date, 'INVALID_PRICE', to_jsonb(s)
FROM stg.prices s WHERE s.close IS NULL OR s.close::numeric <= 0
ON CONFLICT DO NOTHING;

INSERT INTO int.market_price_daily (instrument_id, date, open, high, low, close, adj_close, volume,
                                    is_price_estimated, source)
SELECT i.instrument_id, s.date::date, s.open::numeric, s.high::numeric, s.low::numeric, s.close::numeric,
       s.adj_close::numeric, s.volume::numeric::bigint, false, 'yfinance'
FROM stg.prices s JOIN int.instruments i ON i.symbol = s.symbol
WHERE s.close::numeric > 0
ON CONFLICT (instrument_id, date) DO UPDATE SET open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low,
  close = EXCLUDED.close, adj_close = EXCLUDED.adj_close, volume = EXCLUDED.volume,
  is_price_estimated = false, source = EXCLUDED.source;

-- NAV reksa dana (Python sudah menormalkan format tiap MI): duplikat dan nilai <= 0
INSERT INTO audit.dq_quarantine (batch_id, source_table, natural_key, reason, payload)
SELECT %(batch_id)s, 'nav', s.fund_code || '|' || s.date, 'INVALID_NAV', to_jsonb(s)
FROM stg.nav s WHERE s.nav IS NULL OR s.nav::numeric <= 0
ON CONFLICT DO NOTHING;

INSERT INTO audit.dq_quarantine (batch_id, source_table, natural_key, reason, payload)
SELECT %(batch_id)s, 'nav', s.fund_code || '|' || s.date, 'DUPLICATE_ROW', to_jsonb(s)
FROM (SELECT s.*, count(*) OVER (PARTITION BY fund_code, date) AS n FROM stg.nav s) s
WHERE s.n > 1
ON CONFLICT DO NOTHING;

INSERT INTO int.market_price_daily (instrument_id, date, close, adj_close, is_price_estimated, source)
SELECT DISTINCT ON (i.instrument_id, s.date::date) i.instrument_id, s.date::date, s.nav::numeric, s.nav::numeric,
       false, 'nav_file'
FROM stg.nav s JOIN int.instruments i ON i.symbol = s.fund_code
WHERE s.nav::numeric > 0
ORDER BY i.instrument_id, s.date::date, s.source_file
ON CONFLICT (instrument_id, date) DO UPDATE SET close = EXCLUDED.close, adj_close = EXCLUDED.adj_close,
  is_price_estimated = false, source = EXCLUDED.source;

-- lonjakan NAV mustahil (outlier satu hari): dana pasar uang/pendapatan tetap naik/turun > 5 persen
-- lalu berbalik > 5 persen keesokan harinya -> karantina lalu hapus (nanti diisi carry-forward)
WITH j AS (
  SELECT x.* FROM (
    SELECT p.instrument_id, p.date, p.close,
           p.close / nullif(lag(p.close)  OVER w, 0) - 1 AS chg_prev,
           lead(p.close) OVER w / nullif(p.close, 0) - 1 AS chg_next
    FROM int.market_price_daily p JOIN int.instruments i USING (instrument_id)
    WHERE i.fund_type IN ('PASAR_UANG', 'PENDAPATAN_TETAP') AND p.source = 'nav_file'
    WINDOW w AS (PARTITION BY p.instrument_id ORDER BY p.date)) x
  WHERE abs(x.chg_prev) > 0.05 AND abs(x.chg_next) > 0.05 AND sign(x.chg_prev) <> sign(x.chg_next))
, q AS (
  INSERT INTO audit.dq_quarantine (batch_id, source_table, natural_key, reason, payload)
  SELECT %(batch_id)s, 'nav', j.instrument_id || '|' || j.date, 'NAV_SPIKE', to_jsonb(j)
  FROM j
  ON CONFLICT DO NOTHING
  RETURNING natural_key)
DELETE FROM int.market_price_daily p
USING j WHERE p.instrument_id = j.instrument_id AND p.date = j.date;

-- kalender bursa dari IHSG
UPDATE edw.dim_date d SET is_trading_day = true
FROM int.market_price_daily p JOIN int.instruments i USING (instrument_id)
WHERE i.symbol = 'IHSG' AND p.date = d.full_date AND NOT d.is_trading_day;

-- harga yang tidak tersedia di hari bursa: bawa harga terakhir, tandai estimasi
INSERT INTO int.market_price_daily (instrument_id, date, open, high, low, close, adj_close, volume,
                                    is_price_estimated, source)
SELECT i.instrument_id, d.full_date, NULL, NULL, NULL, last.close, last.adj_close, 0, true, 'carry_forward'
FROM edw.dim_date d
CROSS JOIN int.instruments i
CROSS JOIN LATERAL (SELECT p.close, p.adj_close FROM int.market_price_daily p
                    WHERE p.instrument_id = i.instrument_id AND p.date < d.full_date
                    ORDER BY p.date DESC LIMIT 1) last
WHERE d.is_trading_day
  AND d.full_date >= %(price_from)s::date AND d.full_date < %(window_end)s::date
  AND i.asset_class <> 'INDEKS'
  AND (i.listed_at IS NULL OR i.listed_at <= d.full_date)
  AND NOT EXISTS (SELECT 1 FROM int.market_price_daily p WHERE p.instrument_id = i.instrument_id AND p.date = d.full_date)
ON CONFLICT DO NOTHING;

-- kurs: data mentah + isi hari bursa yang kosong dengan kurs terakhir
INSERT INTO int.fx_daily SELECT currency, date::date, idr_per_unit::numeric, false FROM stg.fx
ON CONFLICT (currency, date) DO UPDATE SET idr_per_unit = EXCLUDED.idr_per_unit, is_rate_carried = false;

INSERT INTO int.fx_daily (currency, date, idr_per_unit, is_rate_carried)
SELECT 'USD', d.full_date, last.idr_per_unit, true
FROM edw.dim_date d
CROSS JOIN LATERAL (SELECT f.idr_per_unit FROM int.fx_daily f
                    WHERE f.currency = 'USD' AND f.date < d.full_date ORDER BY f.date DESC LIMIT 1) last
WHERE d.is_trading_day AND d.full_date >= %(price_from)s::date AND d.full_date < %(window_end)s::date
  AND NOT EXISTS (SELECT 1 FROM int.fx_daily f WHERE f.currency = 'USD' AND f.date = d.full_date)
ON CONFLICT DO NOTHING;
