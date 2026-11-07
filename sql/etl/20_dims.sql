-- ===== dimensi: SCD1 + SCD2 =====
-- parameter: %(window_start)s, %(window_end)s
INSERT INTO edw.dim_channel (channel_code, channel_name, channel_group)
SELECT channel_code, channel_name,
       CASE WHEN channel_code LIKE 'APP%%' THEN 'MOBILE' WHEN channel_code = 'WEB' THEN 'WEB' ELSE 'SYSTEM' END
FROM int.channels
ON CONFLICT (channel_code) DO UPDATE SET channel_name = EXCLUDED.channel_name, channel_group = EXCLUDED.channel_group;

INSERT INTO edw.dim_promotion (promo_code, promo_name, promo_type, start_date, end_date, fee_discount_pct)
SELECT promo_code, promo_name, promo_type, start_date, end_date, fee_discount_pct FROM int.promotions
ON CONFLICT (promo_code) DO UPDATE SET promo_name = EXCLUDED.promo_name, promo_type = EXCLUDED.promo_type,
  start_date = EXCLUDED.start_date, end_date = EXCLUDED.end_date, fee_discount_pct = EXCLUDED.fee_discount_pct;

-- ---------- dim_customer (SCD2 atas risk_profile, income_band, kyc_status) ----------
CREATE TEMP TABLE tmp_cust_ver ON COMMIT DROP AS
SELECT h2.* FROM (
  SELECT h.customer_id, h.effective_at, h.risk_profile, h.income_band, h.kyc_status, h.row_hash,
         lag(h.row_hash) OVER (PARTITION BY h.customer_id ORDER BY h.effective_at) AS prev_hash
  FROM (SELECT customer_id, effective_at, risk_profile, income_band, kyc_status,
               md5(concat_ws('|', risk_profile, income_band, kyc_status)) AS row_hash
        FROM int.customer_profile_history) h) h2
WHERE h2.effective_at >= %(window_start)s::timestamptz AND h2.effective_at < %(window_end)s::timestamptz
  AND (h2.prev_hash IS NULL OR h2.prev_hash <> h2.row_hash)
  AND EXISTS (SELECT 1 FROM int.customers c WHERE c.customer_id = h2.customer_id)
  AND NOT EXISTS (SELECT 1 FROM edw.dim_customer d
                  WHERE d.customer_id = h2.customer_id AND d.valid_from = h2.effective_at);

UPDATE edw.dim_customer d SET valid_to = f.first_at, is_current = false
FROM (SELECT customer_id, min(effective_at) AS first_at FROM tmp_cust_ver GROUP BY 1) f
WHERE d.customer_id = f.customer_id AND d.is_current AND d.valid_from < f.first_at;

INSERT INTO edw.dim_customer (customer_id, cif_no, nik_hash, name_masked, email_domain, is_email_valid, gender,
  age_band, city, province, occupation, income_band, risk_profile, kyc_status, registered_date, cohort_month,
  row_hash, valid_from, valid_to, is_current)
SELECT v.customer_id, c.cif_no, c.nik_hash, c.name_masked, c.email_domain, c.is_email_valid, c.gender,
       CASE WHEN a.age < 25 THEN '18-24' WHEN a.age < 35 THEN '25-34' WHEN a.age < 45 THEN '35-44'
            WHEN a.age < 55 THEN '45-54' WHEN a.age IS NULL THEN 'UNKNOWN' ELSE '55+' END,
       c.city, c.province, c.occupation, v.income_band, v.risk_profile, v.kyc_status,
       c.registered_at::date, to_char(c.registered_at, 'YYYY-MM'), v.row_hash, v.effective_at,
       coalesce(lead(v.effective_at) OVER w, '9999-12-31'::timestamptz),
       lead(v.effective_at) OVER w IS NULL
FROM tmp_cust_ver v
JOIN int.customers c USING (customer_id)
CROSS JOIN LATERAL (SELECT extract(year FROM age(c.registered_at::date, c.birth_date))::int AS age) a
WINDOW w AS (PARTITION BY v.customer_id ORDER BY v.effective_at);

-- atribut SCD1: ditimpa di semua versi
UPDATE edw.dim_customer d
SET city = c.city, province = c.province, email_domain = c.email_domain,
    is_email_valid = c.is_email_valid, occupation = c.occupation
FROM int.customers c
WHERE d.customer_id = c.customer_id
  AND c.updated_at >= %(window_start)s::timestamptz AND c.updated_at < %(window_end)s::timestamptz
  AND (d.city, d.province, d.email_domain, d.is_email_valid, d.occupation)
      IS DISTINCT FROM (c.city, c.province, c.email_domain, c.is_email_valid, c.occupation);

-- ---------- dim_instrument (SCD2 atas risk_level, is_lq45, board) ----------
CREATE TEMP TABLE tmp_inst_ver ON COMMIT DROP AS
SELECT h2.* FROM (
  SELECT h.instrument_id, h.effective_at, h.risk_level, h.is_lq45, h.board, h.row_hash,
         lag(h.row_hash) OVER (PARTITION BY h.instrument_id ORDER BY h.effective_at) AS prev_hash
  FROM (SELECT instrument_id, effective_at, risk_level, is_lq45, board,
               md5(concat_ws('|', risk_level, is_lq45, board)) AS row_hash
        FROM int.instrument_history) h) h2
WHERE h2.effective_at >= %(window_start)s::timestamptz AND h2.effective_at < %(window_end)s::timestamptz
  AND (h2.prev_hash IS NULL OR h2.prev_hash <> h2.row_hash)
  AND EXISTS (SELECT 1 FROM int.instruments i WHERE i.instrument_id = h2.instrument_id)
  AND NOT EXISTS (SELECT 1 FROM edw.dim_instrument d
                  WHERE d.instrument_id = h2.instrument_id AND d.valid_from = h2.effective_at);

UPDATE edw.dim_instrument d SET valid_to = f.first_at, is_current = false
FROM (SELECT instrument_id, min(effective_at) AS first_at FROM tmp_inst_ver GROUP BY 1) f
WHERE d.instrument_id = f.instrument_id AND d.is_current AND d.valid_from < f.first_at;

INSERT INTO edw.dim_instrument (instrument_id, symbol, name, asset_class, sector, fund_type, mi_code, lot_size,
  is_tradable, risk_level, is_lq45, board, row_hash, valid_from, valid_to, is_current)
SELECT v.instrument_id, i.symbol, i.name, i.asset_class, i.sector, i.fund_type, i.mi_code, i.lot_size,
       i.is_tradable, v.risk_level, v.is_lq45, v.board, v.row_hash, v.effective_at,
       coalesce(lead(v.effective_at) OVER w, '9999-12-31'::timestamptz),
       lead(v.effective_at) OVER w IS NULL
FROM tmp_inst_ver v
JOIN int.instruments i USING (instrument_id)
WINDOW w AS (PARTITION BY v.instrument_id ORDER BY v.effective_at);

UPDATE edw.dim_instrument d
SET symbol = i.symbol, name = i.name, sector = i.sector, fund_type = i.fund_type, mi_code = i.mi_code,
    lot_size = i.lot_size, is_tradable = i.is_tradable
FROM int.instruments i
WHERE d.instrument_id = i.instrument_id
  AND (d.symbol, d.name, d.sector, d.fund_type, d.mi_code, d.lot_size, d.is_tradable)
      IS DISTINCT FROM (i.symbol, i.name, i.sector, i.fund_type, i.mi_code, i.lot_size, i.is_tradable);
