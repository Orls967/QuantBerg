TRUNCATE stg.customers, stg.customer_profile_history, stg.accounts, stg.instruments, stg.instrument_history,
  stg.channels, stg.promotions, stg.orders, stg.trades, stg.fee_charges, stg.cash_movements, stg.prices, stg.nav,
  stg.fx, stg.ref_bi_rate, stg.ref_fee_schedule, stg.ref_risk_matrix;
INSERT INTO audit.etl_batch (dag_id, run_id, window_start, window_end) VALUES ('test','w2','2021-03-01','2021-03-02');
INSERT INTO stg.channels VALUES ('APP_ANDROID','Android'),('WEB','Web'),('SYSTEM','Auto');
INSERT INTO stg.customers VALUES
 ('1','CIF1','h1','B*** S***','gmail.com','t','123','1990-05-01','L','Bandung','Jawa Barat','Karyawan','5-10jt','agresif','ENHANCED_DD','2021-01-04 08:00+07','2021-03-01 09:00+07',NULL);
INSERT INTO stg.customer_profile_history VALUES ('5','1','agresif','5-10jt','ENHANCED_DD','Bandung','2021-03-01 09:00+07');
INSERT INTO stg.prices VALUES ('IHSG','2021-03-01','6240','6300','6200','6260','6260','100','f'),
 ('BBCA','2021-03-01','7150','7200','7100','7175','6925','1000','f');
INSERT INTO stg.nav VALUES ('ARK-PU','2021-03-01','1000.7000','5e9','c.csv');
INSERT INTO stg.orders VALUES
 ('4','20','3','WEB',NULL,'BUY','MARKET',NULL,'1000000',NULL,'FILLED',NULL,'f','2021-02-26 14:00+07','2021-03-01 09:00+07');
INSERT INTO stg.trades VALUES
 ('5','4','2021-03-01 09:00+07','999.3','1000.7','1000000','2021-03-02','2021-03-01 09:00+07','2021-03-01 09:00+07');
