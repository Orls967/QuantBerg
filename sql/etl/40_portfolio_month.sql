-- ===== fact_portfolio_monthly (periodic snapshot) untuk SATU bulan =====
-- parameter: %(batch_id)s, %(month_start)s (YYYY-MM-01). Bulan sebelumnya harus sudah ada.
DELETE FROM edw.fact_portfolio_monthly
WHERE month_end_date_key = to_char((%(month_start)s::date + interval '1 month - 1 day'), 'YYYYMMDD')::int;

WITH prm AS (
  SELECT %(month_start)s::date AS ms,
         (%(month_start)s::date + interval '1 month - 1 day')::date AS me,
         (%(month_start)s::date + interval '1 month')::timestamptz AS next_ms,
         to_char(%(month_start)s::date, 'YYYYMMDD')::int AS ms_key,
         to_char((%(month_start)s::date + interval '1 month - 1 day'), 'YYYYMMDD')::int AS me_key,
         to_char((%(month_start)s::date - 1), 'YYYYMMDD')::int AS prev_me_key),
cur AS (
  SELECT dc.customer_id, di.instrument_id,
         sum(CASE WHEN p.side = 'BUY' THEN t.units ELSE -t.units END)                       AS net_units,
         sum(CASE WHEN p.side = 'BUY' THEN t.units ELSE 0 END)                              AS buy_units,
         sum(CASE WHEN p.side = 'BUY' THEN t.gross_amount_idr ELSE 0 END)                   AS buy_amount,
         sum(CASE WHEN p.side = 'BUY' THEN t.gross_amount_idr ELSE -t.gross_amount_idr END) AS net_flow
  FROM edw.fact_trade t
  JOIN edw.dim_order_profile p ON p.order_profile_sk = t.order_profile_sk
  JOIN edw.dim_customer dc     ON dc.customer_sk = t.customer_sk
  JOIN edw.dim_instrument di   ON di.instrument_sk = t.instrument_sk
  CROSS JOIN prm
  WHERE t.trade_date_key BETWEEN prm.ms_key AND prm.me_key
  GROUP BY 1, 2),
prev AS (
  SELECT f.customer_id, f.instrument_id, f.units_end, f.cum_buy_units, f.cum_buy_amount_idr
  FROM edw.fact_portfolio_monthly f, prm WHERE f.month_end_date_key = prm.prev_me_key),
pos AS (
  SELECT coalesce(c.customer_id, p.customer_id)                 AS customer_id,
         coalesce(c.instrument_id, p.instrument_id)             AS instrument_id,
         coalesce(p.units_end, 0) + coalesce(c.net_units, 0)    AS units_end,
         coalesce(p.cum_buy_units, 0) + coalesce(c.buy_units, 0) AS cum_buy_units,
         coalesce(p.cum_buy_amount_idr, 0) + coalesce(c.buy_amount, 0) AS cum_buy_amount,
         coalesce(c.net_flow, 0)                                AS net_flow,
         c.customer_id IS NOT NULL                              AS has_activity
  FROM cur c FULL JOIN prev p ON p.customer_id = c.customer_id AND p.instrument_id = c.instrument_id),
px AS (
  SELECT DISTINCT ON (m.instrument_id) m.instrument_id, m.close
  FROM int.market_price_daily m, prm
  WHERE m.date <= prm.me AND m.date > prm.ms - 20          -- aman untuk bulan berjalan (month-to-date)
  ORDER BY m.instrument_id, m.date DESC)
INSERT INTO edw.fact_portfolio_monthly (month_end_date_key, customer_id, instrument_id, customer_sk, instrument_sk,
  units_end, cum_buy_units, cum_buy_amount_idr, avg_cost, close_price, market_value_idr, unrealized_pnl_idr,
  net_flow_idr, batch_id)
SELECT prm.me_key, pos.customer_id, pos.instrument_id,
       coalesce(dc.customer_sk, -1), coalesce(di.instrument_sk, -1),
       pos.units_end, pos.cum_buy_units, pos.cum_buy_amount,
       round(pos.cum_buy_amount / nullif(pos.cum_buy_units, 0), 4),
       px.close,
       round(pos.units_end * px.close, 2),
       round(pos.units_end * (px.close - pos.cum_buy_amount / nullif(pos.cum_buy_units, 0)), 2),
       pos.net_flow, %(batch_id)s
FROM pos CROSS JOIN prm
LEFT JOIN px ON px.instrument_id = pos.instrument_id
LEFT JOIN edw.dim_customer dc ON dc.customer_id = pos.customer_id
      AND dc.valid_from < prm.next_ms AND dc.valid_to >= prm.next_ms
LEFT JOIN edw.dim_instrument di ON di.instrument_id = pos.instrument_id
      AND di.valid_from < prm.next_ms AND di.valid_to >= prm.next_ms
WHERE pos.units_end > 0.00005 OR pos.has_activity;
