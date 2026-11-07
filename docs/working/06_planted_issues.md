# Kunci jawaban masalah data yang sengaja ditanam

## NAV reksa dana (generate_nav.py, seed 20260101)

| # | Masalah | File | Dana dan tanggal | Detail |
|---|---|---|---|---|
| 1 | Baris duplikat | nav_BNT_202203.csv | BNT-SH, 2022-03-11 | baris yang sama muncul 2 kali |
| 2 | NAB negatif | nav_LTR_202311.csv | LTR-CP, 2023-11-14 | nav = -977.1991 (seharusnya 977.1991) |
| 3 | Hari hilang | nav_ARK_202405.csv | semua dana ARK, 2024-05-21 | 4 baris (satu hari bursa) tidak ada di file |
| 4 | Lonjakan +40% di pasar uang | nav_ARK_202302.csv | ARK-PU, 2023-02-14 | nav 1068.3080 -> 1495.6312 hanya pada hari itu |

Saham penyusun dana SH (10 per MI, bobot acak Dirichlet):
- ARK-SH: BBRI.JK, ARTO.JK, TOWR.JK, UNTR.JK, UNVR.JK, ICBP.JK, INDF.JK, ANTM.JK, MEDC.JK, JSMR.JK
- BNT-SH: BBRI.JK, ASII.JK, ICBP.JK, INDF.JK, KLBF.JK, AMRT.JK, ACES.JK, INCO.JK, PGAS.JK, JSMR.JK
- LTR-SH: BBCA.JK, BRIS.JK, ARTO.JK, TLKM.JK, ISAT.JK, UNVR.JK, INCO.JK, SMGR.JK, INKP.JK, JSMR.JK

## OLTP (generate_history.py, seed 20260101)

| Masalah | Jumlah |
|---|---|
| TRADE_GANDA | 4,958 |
| CHANNEL_KOSONG | 3,240 |
| EMAIL_TIDAK_VALID | 200 |
| VARIASI_KOTA | 100 |
| MUTASI_NEGATIF | 50 |
| STRUCTURING | 39 |
| ORDER_TAHUN_2030 | 30 |
| PASS_THROUGH | 25 |
| HARGA_TRADE_NOL | 20 |

ID baris lengkap ada di `06_planted_oltp_ids.csv`.
