-- Perbaikan satu kali: bank_code 'Mandiri' (huruf campur) tidak cocok dengan dim_cash_profile ('MANDIRI').
UPDATE int.cash_movements SET bank_code = upper(btrim(bank_code)) WHERE bank_code <> upper(btrim(bank_code));

UPDATE edw.fact_cash_movement f
SET cash_profile_sk = cp.cash_profile_sk
FROM int.cash_movements m
JOIN edw.dim_cash_profile cp ON cp.movement_type = m.movement_type AND cp.bank_code = m.bank_code AND cp.status = m.status
WHERE f.movement_id = m.movement_id AND f.cash_profile_sk = -1;
