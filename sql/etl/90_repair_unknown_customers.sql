-- ===== sql/etl/90_repair_unknown_customers.sql =====
-- Nasabah yang terlambat masuk dimensi: fakta lama masih memakai customer_sk = -1 (tidak dikenal).
-- Pasang kunci yang benar sesuai versi SCD2 yang berlaku saat kejadian. Aman dijalankan berulang.
-- Tanpa tanda persen di file ini (dikirim lewat psycopg).
UPDATE edw.fact_order f SET customer_sk = dc.customer_sk
FROM int.orders o
JOIN int.accounts a ON a.account_id = o.account_id
JOIN edw.dim_customer dc ON dc.customer_id = a.customer_id AND o.created_at >= dc.valid_from AND o.created_at < dc.valid_to
WHERE f.customer_sk = -1 AND f.order_id = o.order_id;

UPDATE edw.fact_trade t SET customer_sk = fo.customer_sk
FROM edw.fact_order fo
WHERE t.customer_sk = -1 AND fo.order_id = t.order_id AND fo.customer_sk <> -1;

UPDATE edw.fact_cash_movement m SET customer_sk = dc.customer_sk
FROM int.cash_movements c
JOIN edw.dim_customer dc ON dc.customer_id = c.customer_id AND c.created_at >= dc.valid_from AND c.created_at < dc.valid_to
WHERE m.customer_sk = -1 AND m.movement_id = c.movement_id;
