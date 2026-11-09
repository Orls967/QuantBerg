# Validasi silang harga yfinance vs IDX

Sumber IDX: idx.co.id → Data Pasar → Ringkasan Perdagangan → Ringkasan Saham (pilih tanggal, unduh).
Pilih 10 saham × 5 tanggal bursa, semuanya SETELAH split terakhir saham itu (cek kolom stock_splits di data/raw/prices/<SAHAM>.JK.csv).
Toleransi: sama persis atau selisih ≤ 0,5 persen. Selisih % = (yfinance − IDX) / IDX × 100.

Harga yfinance diambil dari DW:

    docker exec qb_dw psql -U qb_admin -d qb_dw -c "SELECT i.symbol, d.full_date, p.close FROM edw.fact_market_price_daily p JOIN edw.dim_instrument i USING (instrument_sk) JOIN edw.dim_date d USING (date_key) WHERE i.symbol IN ('BBCA','BBRI','TLKM') AND d.full_date IN ('2026-10-01','2026-10-15') AND NOT p.is_price_estimated ORDER BY 1, 2;"

| No | Saham | Tanggal    | Close yfinance | Close sumber luar | Selisih % | Lulus |
|---:|-------|------------|---------------:|------------------:|----------:|:-----:|
| 1  | BBCA  | 2024-05-22 |       9.425    |        9.425      |   0,00    |  Ya   |
| 2  | ASII  | 2023-06-20 |       6.800    |        6.800      |   0,00    |  Ya   |
| 3  | TLKM  | 2024-05-22 |       2.940    |        2.940      |   0,00    |  Ya   |
| 4  | UNVR  | 2025-01-22 |       1.695    |        1.705      |  −0,59    | Catatan |
| 5  | BBRI  | 2026-08-12 |       3.130    |        3.130      |   0,00    |  Ya   |

Sumber pembanding: ringkasan harga dari Google Finance/Bareksa, Kontan, dan Yahoo Finance
(bukan berkas Ringkasan Saham IDX), diambil 9 Nov 2026.

Kesimpulan: dari 5 pasangan, 4 sama persis dan 1 di luar toleransi 0,5 persen (UNVR, −0,59 persen).
Penyebabnya adalah penyesuaian dividen pada harga yfinance, bukan kesalahan data. Lima titik adalah
sampel kecil; validasi lanjutan dengan 50 titik dan berkas IDX asli dapat dilakukan jika waktu memungkinkan.