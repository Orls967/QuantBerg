TRUNCATE stg.customers, stg.customer_profile_history, stg.accounts, stg.instruments, stg.instrument_history,
  stg.channels, stg.promotions, stg.orders, stg.trades, stg.fee_charges, stg.cash_movements, stg.prices, stg.nav,
  stg.fx, stg.ref_bi_rate, stg.ref_fee_schedule, stg.ref_risk_matrix;
INSERT INTO audit.etl_batch (dag_id, run_id, window_start, window_end) VALUES ('test','w1','2020-12-01','2021-03-01');
INSERT INTO stg.channels VALUES ('APP_ANDROID','Android'),('WEB','Web'),('SYSTEM','Auto');
INSERT INTO stg.promotions VALUES ('PROMO2102','Bebas fee beli Feb','FREE_FEE_BUY','2021-02-01','2021-02-28','100');
INSERT INTO stg.ref_bi_rate VALUES ('2021-01','3.75'),('2021-02','3.50');
INSERT INTO stg.ref_fee_schedule VALUES ('2021-01-01','2023-06-30','SAHAM','BUY','BROKER','0.0015','0'),
 ('2021-01-01','2023-06-30','SAHAM','SELL','BROKER','0.0015','0'),('2021-01-01','9999-12-31','SAHAM','SELL','TAX_PPH','0.0010','0'),
 ('2021-01-01','9999-12-31','REKSA_DANA','BUY','BROKER','0','0');
INSERT INTO stg.ref_risk_matrix VALUES ('konservatif','2'),('moderat','4'),('agresif','5');
INSERT INTO stg.customers VALUES
 ('1','CIF1','h1','B*** S***','gmail.com','t','123','1990-05-01','L','jakarta selatan ','DKI JAKARTA','Karyawan','5-10jt','Moderat','VERIFIED','2021-01-04 08:00+07','2021-02-20 09:00+07',NULL),
 ('2','CIF2','h2','A*** W***','yahoo','f','456','1975-01-01','P','Surabaya','Jawa Timur','Wiraswasta','>25jt','agresif','VERIFIED','2021-01-05 08:00+07','2021-01-05 08:00+07',NULL);
INSERT INTO stg.customer_profile_history VALUES
 ('1','1','moderat','5-10jt','VERIFIED','Jakarta Selatan','2021-01-04 08:00+07'),
 ('2','2','agresif','>25jt','VERIFIED','Surabaya','2021-01-05 08:00+07'),
 ('3','1','agresif','5-10jt','VERIFIED','Jakarta Selatan','2021-02-15 10:00+07'),
 ('4','1','agresif','5-10jt','VERIFIED','Bandung','2021-02-20 09:00+07');
INSERT INTO stg.accounts VALUES ('10','1','SID1','BCA','ACTIVE','2021-01-04 08:00+07','2021-01-04 08:00+07'),
 ('20','2','SID2','BRI','ACTIVE','2021-01-05 08:00+07','2021-01-05 08:00+07');
INSERT INTO stg.instruments VALUES
 ('1','IHSG','Indeks Harga Saham Gabungan','INDEKS',NULL,NULL,NULL,NULL,NULL,NULL,NULL,'f','1983-04-01','2021-01-01 00:00+07'),
 ('2','BBCA','Bank Central Asia','SAHAM','Keuangan',NULL,NULL,'5','f','UTAMA','100','t','2000-05-31','2021-02-10 00:00+07'),
 ('3','ARK-PU','Arunika Pasar Uang','REKSA_DANA',NULL,'PASAR_UANG','ARK','1',NULL,NULL,NULL,'t','2020-12-01','2021-01-01 00:00+07');
INSERT INTO stg.instrument_history VALUES ('1','1',NULL,NULL,NULL,'2021-01-01 00:00+07'),
 ('2','2','4','t','UTAMA','2021-01-01 00:00+07'),('3','3','1',NULL,NULL,'2021-01-01 00:00+07'),
 ('4','2','5','f','UTAMA','2021-02-10 00:00+07');
INSERT INTO stg.prices VALUES
 ('IHSG','2021-01-04','6000','6100','5990','6050','6050','100','f'),('IHSG','2021-01-05','6050','6100','6000','6080','6080','100','f'),
 ('IHSG','2021-01-06','6080','6090','5950','5990','5990','100','f'),('IHSG','2021-02-01','6100','6150','6050','6120','6120','100','f'),
 ('IHSG','2021-02-12','6200','6250','6150','6220','6220','100','f'),('IHSG','2021-02-16','6250','6300','6200','6280','6280','100','f'),
 ('IHSG','2021-02-26','6200','6250','6150','6240','6240','100','f'),
 ('BBCA','2021-01-04','6800','6900','6750','6850','6600','1000','f'),('BBCA','2021-01-05','6850','6900','6800','6875','6625','1000','f'),
 ('BBCA','2021-01-06','6875','6900','6700','6725','6480','1000','f'),('BBCA','2021-02-01','6900','7000','6850','6950','6700','1000','f'),
 ('BBCA','2021-02-12','7000','7100','6950','7050','6800','1000','f'),('BBCA','2021-02-26','7100','7200','7050','7150','6900','1000','f');
INSERT INTO stg.nav VALUES ('ARK-PU','2021-01-04','1000.0000','5e9','a.csv'),('ARK-PU','2021-01-05','1000.1000','5e9','a.csv'),
 ('ARK-PU','2021-01-05','1000.1000','5e9','a.csv'),('ARK-PU','2021-01-06','1400.0000','5e9','a.csv'),
 ('ARK-PU','2021-02-01','1000.3000','5e9','b.csv'),('ARK-PU','2021-02-12','1000.4000','5e9','b.csv'),
 ('ARK-PU','2021-02-16','1000.5000','5e9','b.csv'),('ARK-PU','2021-02-26','1000.6000','5e9','b.csv');
INSERT INTO stg.fx VALUES ('2021-01-04','USD','13877'),('2021-01-05','USD','13915');
INSERT INTO stg.orders VALUES
 ('1','10','2',NULL,NULL,'BUY','MARKET','100',NULL,NULL,'FILLED',NULL,'f','2021-01-04 10:00+07','2021-01-04 10:00:05+07'),
 ('2','10','2','APP_ANDROID',NULL,'BUY','MARKET','100',NULL,NULL,'FILLED',NULL,'f','2021-02-12 10:00+07','2021-02-12 10:00:05+07'),
 ('3','10','2','APP_ANDROID','PROMO2102','BUY','MARKET','200',NULL,NULL,'FILLED',NULL,'f','2021-02-16 10:00+07','2021-02-16 10:00:05+07'),
 ('4','20','3','WEB',NULL,'BUY','MARKET',NULL,'1000000',NULL,'OPEN',NULL,'f','2021-02-26 14:00+07','2021-02-26 14:00+07'),
 ('5','20','2','WEB',NULL,'BUY','MARKET','100',NULL,NULL,'FILLED',NULL,'f','2030-01-01 10:00+07','2021-02-26 10:00+07'),
 ('6','20','2','WEB',NULL,'SELL','MARKET','100',NULL,NULL,'FILLED',NULL,'f','2021-02-26 11:00+07','2021-02-26 11:00:05+07');
INSERT INTO stg.trades VALUES
 ('1','1','2021-01-04 10:00:05+07','100','6850','685000','2021-01-06','2021-01-04 10:00:05+07','2021-01-04 10:00:05+07'),
 ('2','2','2021-02-12 10:00:05+07','100','7050','705000','2021-02-16','2021-02-12 10:00:05+07','2021-02-12 10:00:05+07'),
 ('3','3','2021-02-16 10:00:05+07','200','7100','1420000','2021-02-18','2021-02-16 10:00:05+07','2021-02-16 10:00:05+07'),
 ('33','3','2021-02-16 10:00:05+07','200','7100','1420000','2021-02-18','2021-02-16 10:00:05+07','2021-02-16 10:00:05+07'),
 ('4','6','2021-02-26 11:00:05+07','100','0','0','2021-03-02','2021-02-26 11:00:05+07','2021-02-26 11:00:05+07');
INSERT INTO stg.fee_charges VALUES ('1','1','BROKER','1027.50','2021-01-04','2021-01-04'),('2','2','BROKER','1410.00','2021-02-12','2021-02-12'),
 ('3','3','BROKER','0','2021-02-16','2021-02-16');
INSERT INTO stg.cash_movements VALUES
 ('1','10','TOPUP','50000000','BCA','APP_ANDROID','SUCCESS','2021-01-04 09:00+07','2021-01-04 09:00+07'),
 ('2','20','TOPUP','-5','BRI','WEB','SUCCESS','2021-01-05 09:00+07','2021-01-05 09:00+07'),
 ('3','10','WITHDRAW','1000000','BCA','APP_ANDROID','SUCCESS','2021-02-20 09:00+07','2021-02-20 09:00+07');
