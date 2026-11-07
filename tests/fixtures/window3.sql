TRUNCATE stg.customers, stg.customer_profile_history, stg.accounts, stg.instruments, stg.instrument_history,
  stg.channels, stg.promotions, stg.orders, stg.trades, stg.fee_charges, stg.cash_movements, stg.prices, stg.nav,
  stg.fx, stg.ref_bi_rate, stg.ref_fee_schedule, stg.ref_risk_matrix;
INSERT INTO audit.etl_batch (dag_id, run_id, window_start, window_end) VALUES ('test','w3','2021-03-02','2021-03-11');
INSERT INTO stg.cash_movements VALUES
 ('10','20','TOPUP','200000000','BRI','WEB','SUCCESS','2021-03-02 09:00+07','2021-03-02 09:00+07'),
 ('11','20','TOPUP','200000000','BRI','WEB','SUCCESS','2021-03-04 09:00+07','2021-03-04 09:00+07'),
 ('12','20','TOPUP','200000000','BRI','WEB','SUCCESS','2021-03-06 09:00+07','2021-03-06 09:00+07'),
 ('13','10','TOPUP','150000000','BCA','APP_ANDROID','SUCCESS','2021-03-08 10:00+07','2021-03-08 10:00+07'),
 ('14','10','WITHDRAW','140000000','BCA','APP_ANDROID','SUCCESS','2021-03-09 10:00+07','2021-03-09 10:00+07');
INSERT INTO stg.orders VALUES
 ('20','10','2','WEB',NULL,'BUY','LIMIT','100',NULL,'7000','REJECTED','SALDO_KURANG','f','2021-03-03 10:00+07','2021-03-03 10:00+07');
