-- ===== fakta =====
-- parameter: %(batch_id)s, %(window_start)s, %(window_end)s, %(price_from)s

-- ---------- fact_order (accumulating snapshot) ----------
INSERT INTO edw.fact_order (order_id, created_date_key, filled_date_key, settled_date_key, customer_sk,
  instrument_sk, channel_sk, promo_sk, order_profile_sk, order_units, order_amount_idr, filled_units,
  filled_amount_idr, lag_fill_days, lag_settle_days, reject_reason, created_at, updated_at, batch_id)
SELECT o.order_id,
       to_char(o.created_at, 'YYYYMMDD')::int,
       coalesce(to_char(t.first_trade_at, 'YYYYMMDD')::int, -1),
       coalesce(to_char(t.settle_date, 'YYYYMMDD')::int, -1),
       coalesce(dc.customer_sk, -1), coalesce(di.instrument_sk, -1), coalesce(ch.channel_sk, -1),
       coalesce(dp.promo_sk, CASE WHEN o.promo_code IS NULL THEN 0 ELSE -1 END),
       coalesce(op.order_profile_sk, -1),
       o.order_units, o.order_amount, coalesce(t.units, 0), coalesce(t.amount, 0),
       t.first_trade_at::date - o.created_at::date,
       t.settle_date - o.created_at::date,
       o.reject_reason,
       o.created_at, o.updated_at, %(batch_id)s
FROM int.orders o
LEFT JOIN (SELECT order_id, min(trade_at) AS first_trade_at, max(settlement_date) AS settle_date,
                  sum(units) AS units, sum(gross_amount) AS amount
           FROM int.trades
           WHERE order_id IN (SELECT order_id FROM int.orders
                              WHERE updated_at >= %(window_start)s::timestamptz
                                AND updated_at <  %(window_end)s::timestamptz)
           GROUP BY order_id) t USING (order_id)
LEFT JOIN edw.dim_customer dc ON dc.customer_id = o.customer_id
      AND o.created_at >= dc.valid_from AND o.created_at < dc.valid_to
LEFT JOIN edw.dim_instrument di ON di.instrument_id = o.instrument_id
      AND o.created_at >= di.valid_from AND o.created_at < di.valid_to
LEFT JOIN edw.dim_channel ch ON ch.channel_code = o.channel_code
LEFT JOIN edw.dim_promotion dp ON dp.promo_code = o.promo_code
LEFT JOIN int.ref_risk_matrix rm ON rm.risk_profile = dc.risk_profile
LEFT JOIN edw.dim_order_profile op ON op.side = o.side AND op.order_type = o.order_type AND op.status = o.status
      AND op.is_suitability_mismatch = coalesce(o.side = 'BUY' AND di.risk_level > rm.max_risk_level, false)
      AND op.is_override = coalesce(o.is_override, false)
WHERE o.updated_at >= %(window_start)s::timestamptz AND o.updated_at < %(window_end)s::timestamptz
ON CONFLICT (order_id, created_date_key) DO UPDATE SET
  filled_date_key = EXCLUDED.filled_date_key, settled_date_key = EXCLUDED.settled_date_key,
  channel_sk = EXCLUDED.channel_sk, promo_sk = EXCLUDED.promo_sk, order_profile_sk = EXCLUDED.order_profile_sk,
  order_units = EXCLUDED.order_units, order_amount_idr = EXCLUDED.order_amount_idr,
  filled_units = EXCLUDED.filled_units, filled_amount_idr = EXCLUDED.filled_amount_idr,
  lag_fill_days = EXCLUDED.lag_fill_days, lag_settle_days = EXCLUDED.lag_settle_days,
  reject_reason = EXCLUDED.reject_reason,
  updated_at = EXCLUDED.updated_at, batch_id = EXCLUDED.batch_id;

-- ---------- fact_trade (transaction); konteks dimensi diambil dari fact_order ----------
INSERT INTO edw.fact_trade (trade_id, order_id, trade_date_key, settlement_date_key, customer_sk, instrument_sk,
  channel_sk, promo_sk, order_profile_sk, units, price, gross_amount_idr, fee_broker_idr, tax_idr,
  fee_expected_idr, fee_waived_idr, fee_variance_idr, batch_id)
SELECT t.trade_id, t.order_id,
       to_char(t.trade_at, 'YYYYMMDD')::int, to_char(t.settlement_date, 'YYYYMMDD')::int,
       fo.customer_sk, fo.instrument_sk, fo.channel_sk, fo.promo_sk, fo.order_profile_sk,
       t.units, t.price, t.gross_amount, t.fee_broker, t.tax,
       x.expected, x.waived, t.fee_broker - x.expected, %(batch_id)s
FROM int.trades t
JOIN int.orders o USING (order_id)
JOIN edw.fact_order fo ON fo.order_id = t.order_id
JOIN edw.dim_instrument di ON di.instrument_sk = fo.instrument_sk
LEFT JOIN int.promotions pr ON pr.promo_code = o.promo_code
LEFT JOIN int.ref_fee_schedule fs ON fs.asset_class = di.asset_class AND fs.side = o.side
      AND fs.fee_type = 'BROKER' AND t.trade_at::date BETWEEN fs.effective_from AND fs.effective_to
CROSS JOIN LATERAL (
  SELECT CASE WHEN o.side = 'BUY' AND pr.promo_type = 'FREE_FEE_BUY'
               AND t.trade_at::date BETWEEN pr.start_date AND pr.end_date
              THEN pr.fee_discount_pct / 100 ELSE 0 END AS disc) d
CROSS JOIN LATERAL (
  SELECT round(t.gross_amount * coalesce(fs.rate, 0) * (1 - d.disc), 2) AS expected,
         round(t.gross_amount * coalesce(fs.rate, 0) * d.disc, 2)       AS waived) x
WHERE t.updated_at >= %(window_start)s::timestamptz AND t.updated_at < %(window_end)s::timestamptz
ON CONFLICT (trade_id, trade_date_key) DO UPDATE SET
  units = EXCLUDED.units, price = EXCLUDED.price, gross_amount_idr = EXCLUDED.gross_amount_idr,
  fee_broker_idr = EXCLUDED.fee_broker_idr, tax_idr = EXCLUDED.tax_idr,
  fee_expected_idr = EXCLUDED.fee_expected_idr, fee_waived_idr = EXCLUDED.fee_waived_idr,
  fee_variance_idr = EXCLUDED.fee_variance_idr, order_profile_sk = EXCLUDED.order_profile_sk,
  batch_id = EXCLUDED.batch_id;

-- ---------- fact_cash_movement ----------
INSERT INTO edw.fact_cash_movement (movement_id, date_key, customer_sk, channel_sk, cash_profile_sk, amount_idr,
  signed_amount_idr, created_at, batch_id)
SELECT m.movement_id, to_char(m.created_at, 'YYYYMMDD')::int, coalesce(dc.customer_sk, -1),
       coalesce(ch.channel_sk, -1), coalesce(cp.cash_profile_sk, -1), m.amount,
       CASE WHEN m.status <> 'SUCCESS' THEN 0
            WHEN m.movement_type = 'WITHDRAW' THEN -m.amount ELSE m.amount END,
       m.created_at, %(batch_id)s
FROM int.cash_movements m
LEFT JOIN edw.dim_customer dc ON dc.customer_id = m.customer_id
      AND m.created_at >= dc.valid_from AND m.created_at < dc.valid_to
LEFT JOIN edw.dim_channel ch ON ch.channel_code = m.channel_code
LEFT JOIN edw.dim_cash_profile cp ON cp.movement_type = m.movement_type AND cp.bank_code = m.bank_code
      AND cp.status = m.status
WHERE m.updated_at >= %(window_start)s::timestamptz AND m.updated_at < %(window_end)s::timestamptz
ON CONFLICT (movement_id) DO UPDATE SET amount_idr = EXCLUDED.amount_idr,
  signed_amount_idr = EXCLUDED.signed_amount_idr, cash_profile_sk = EXCLUDED.cash_profile_sk,
  batch_id = EXCLUDED.batch_id;

-- ---------- fact_market_price_daily ----------
INSERT INTO edw.fact_market_price_daily (date_key, instrument_id, instrument_sk, open, high, low, close, adj_close,
  volume, return_1d, is_price_estimated, source, batch_id)
SELECT to_char(p.date, 'YYYYMMDD')::int, p.instrument_id, coalesce(di.instrument_sk, -1), p.open, p.high, p.low,
       p.close, p.adj_close, p.volume, p.r, p.is_price_estimated, p.source, %(batch_id)s
FROM (SELECT p.*, p.adj_close / nullif(lag(p.adj_close) OVER (PARTITION BY p.instrument_id ORDER BY p.date), 0) - 1 AS r
      FROM int.market_price_daily p
      WHERE p.date >= %(price_from)s::date - 15 AND p.date < %(window_end)s::date) p
LEFT JOIN edw.dim_instrument di ON di.instrument_id = p.instrument_id
      AND (p.date + time '16:00')::timestamptz >= di.valid_from
      AND (p.date + time '16:00')::timestamptz <  di.valid_to
WHERE p.date >= %(price_from)s::date
ON CONFLICT (date_key, instrument_id) DO UPDATE SET instrument_sk = EXCLUDED.instrument_sk,
  open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low, close = EXCLUDED.close,
  adj_close = EXCLUDED.adj_close, volume = EXCLUDED.volume, return_1d = EXCLUDED.return_1d,
  is_price_estimated = EXCLUDED.is_price_estimated, source = EXCLUDED.source, batch_id = EXCLUDED.batch_id;

-- ---------- fact_fx_daily ----------
INSERT INTO edw.fact_fx_daily (date_key, currency_sk, idr_per_unit, is_rate_carried, batch_id)
SELECT to_char(f.date, 'YYYYMMDD')::int, c.currency_sk, f.idr_per_unit, f.is_rate_carried, %(batch_id)s
FROM int.fx_daily f JOIN edw.dim_currency c ON c.currency_code = f.currency
WHERE f.date >= %(price_from)s::date AND f.date < %(window_end)s::date
ON CONFLICT (date_key, currency_sk) DO UPDATE SET idr_per_unit = EXCLUDED.idr_per_unit,
  is_rate_carried = EXCLUDED.is_rate_carried, batch_id = EXCLUDED.batch_id;
