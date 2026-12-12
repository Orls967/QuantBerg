# QuantBerg Data Warehouse

Data warehouse dimensional (metode Kimball) untuk perusahaan sekuritas fiktif **PT QuantBerg Kapital Indonesia**:
OLTP simulasi → ETL berlapis di PostgreSQL 16 → data mart → aplikasi BI Streamlit dengan akses per peran,
dijadwalkan dengan Apache Airflow.

Tugas UTS mata kuliah Kecerdasan Bisnis — **Orlando Sugian (NIM 2410817210017)**.

## Catatan data

| Jenis | Sumber | Keterangan |
|---|---|---|
| Simulasi | OLTP `qb_oltp` (nasabah, order, trade, kas, promo) | Dibangkitkan `scripts/generate_history.py` (seed tetap) dan task harian `simulasi_aplikasi`. Nama, NIK, email, telepon fiktif. |
| Simulasi | File NAB reksa dana (`data/raw/nav/`) | 12 reksa dana fiktif (3 manajer investasi × 4 jenis), dibuat `scripts/generate_nav.py` dari harga saham asli dan BI-Rate, dengan format file berbeda per MI dan masalah data yang sengaja ditanam. |
| Asli | `data/reference/master_reference.xlsx` | Sheet `bi_rate` (BI-Rate historis), `fee_schedule`, `risk_profile_matrix`. Dibuat `scripts/make_reference.py`, boleh dikoreksi manual. |
| Asli | Harga saham IDX dan IHSG (`^JKSE`) | Diunduh dengan **yfinance**. yfinance adalah pustaka tidak resmi (bukan API resmi Yahoo/IDX), jadi data bisa bolong atau berubah; kelengkapannya dicek `scripts/check_coverage.py`. |
| Asli | Kurs USD/IDR | Frankfurter API (`api.frankfurter.dev`, kurs referensi ECB). |

Folder `data/raw/` tidak di-commit; isinya dibuat ulang oleh skrip di atas.

## Arsitektur

```
 OLTP qb_oltp (PostgreSQL 16, port 5433)   File: harga yfinance, kurs, NAB, master_reference.xlsx
              │  qb_extract (read-only), PII di-hash/disamarkan di Python
              ▼
 DW qb_dw (PostgreSQL 16, port 5434)
   stg  ── salinan mentah per batch (semua kolom text)
   int  ── bersih, bertipe, upsert per kunci natural, cek DQ
   edw  ── skema bintang: dimensi (SCD1/SCD2) + fakta
   mart ── materialized view + tabel alert (RLS)
   audit── etl_batch, dq_result
              │
              ├─► Aplikasi Streamlit (login per user PostgreSQL, sesi READ ONLY)
              └─► CSV untuk Tableau (exports/tableau/)
```

Kedua database berjalan sebagai kontainer Docker (`docker-compose.yml`: layanan `oltp` dan `dw`).
Semua skema DW dimiliki role `qb_etl`.

## Model data (skema `edw`)

**Fakta**

| Tabel | Jenis | Grain |
|---|---|---|
| `fact_order` | accumulating snapshot | satu order (dibuat → terisi → settle); partisi per tanggal |
| `fact_trade` | transaction | satu eksekusi trade; partisi per tanggal |
| `fact_cash_movement` | transaction | satu top-up/penarikan dana |
| `fact_portfolio_monthly` | periodic snapshot | posisi nasabah × instrumen per akhir bulan; partisi |
| `fact_market_price_daily` | periodic snapshot | harga/NAB instrumen per hari bursa (`source`: yfinance, nav_file, carry_forward) |
| `fact_fx_daily` | periodic snapshot | kurs per mata uang per hari |

**Dimensi:** `dim_date`, `dim_customer` (SCD2 untuk `income_band`, `risk_profile`, `kyc_status`; SCD1 untuk
kota/provinsi), `dim_instrument` (SCD2 untuk `risk_level`, `is_lq45`, `board`), `dim_channel`, `dim_promotion`,
`dim_currency`, serta dua **junk dimension**: `dim_order_profile` dan `dim_cash_profile`.
Dimensi selain `dim_currency` punya baris *unknown* (`-1`) agar fakta tidak kehilangan baris.

**Mart (skema `mart`):** `brokerage_daily`, `trade_cube_daily`, `market_daily`, `executive_monthly`,
`portfolio_performance`, `portfolio_performance_customer`, `risk_concentration`, `customer_concentration`,
`suitability_mismatch`, `fee_revenue`, `promo_uplift`, `churn_cohort`, `compliance_alerts` (tabel, RLS),
`compliance_alert_summary`; view aplikasi `app_freshness`, `pipeline_volume`, `etl_layer_counts`.

## Struktur folder

| Folder | Isi |
|---|---|
| `app/` | Aplikasi Streamlit: `streamlit_app.py` dan halaman di `app/views/` |
| `qb/` | Paket Python: `config`, `db`, `extract` (OLTP, file, PII), `etl` (pipeline dan task), `dq`, `generator`, `market`, `quant`, `app` (auth, data, i18n, registri halaman, tema) |
| `sql/` | `oltp/` (DDL dan role OLTP), `dw/` (DDL, mart, grant, RLS, user aplikasi), `etl/` (SQL per tahap ETL), `tests/` (query bukti) |
| `dags/` | DAG Airflow `qb_initial_load` dan `qb_daily` |
| `airflow/` | `Dockerfile`, `docker-compose.yaml`, `requirements-airflow.txt` |
| `scripts/` | Unduh data pasar, generator, ETL manual, refresh mart, perbaikan satu kali, cek ekspor |
| `tests/` | Pytest: unit, aplikasi (AppTest), dan integrasi SQL |
| `data/` | `reference/master_reference.xlsx` (di-commit) dan `raw/` (dibuat skrip, tidak di-commit) |
| `exports/` | `tableau/`: CSV mart untuk Tableau (tanpa ID nasabah dan tanpa alert AML) |
| `docs/` | Catatan kerja (`working/`) dan `bukti_laporan.txt` |

## Prasyarat

- Docker Desktop (Docker Compose v2)
- Python 3.12
- `psql` di host hanya diperlukan untuk `tests/test_sql_pipeline.py`

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

## Menjalankan dari nol

Semua perintah dijalankan dari root proyek.

**1. Variabel lingkungan.** Salin `.env.example`, isi password dan salt, lalu muat `.env` ke shell
(lihat komentar di `.env.example` untuk pembagian `.env` dan `.env.local`).

```bash
cp .env.example .env
cp .env.example .env.local
set -a; source .env; set +a
```

**2. Database.**

```bash
docker compose up -d oltp dw
```

**3. Data file (harga, kurs, NAB).**

```bash
PYTHONPATH=. python scripts/make_reference.py      # opsional: file sudah ada di repo
PYTHONPATH=. python scripts/download_history.py    # harga saham dan IHSG (yfinance)
PYTHONPATH=. python scripts/check_coverage.py      # cek kelengkapan harga
PYTHONPATH=. python scripts/download_fx.py         # kurs USD/IDR (Frankfurter)
PYTHONPATH=. python scripts/generate_nav.py        # NAB reksa dana simulasi
```

**4. OLTP dan data simulasi.**

```bash
docker exec -i qb_oltp psql -U qb_admin -d qb_oltp -v ON_ERROR_STOP=1 < sql/oltp/01_tables.sql
docker exec -i qb_oltp psql -U qb_admin -d qb_oltp -v ON_ERROR_STOP=1 -v extract_pw="$QB_EXTRACT_PASSWORD" < sql/oltp/02_roles.sql
PYTHONPATH=. python scripts/generate_history.py    # uji cepat: --scale 0.05 --months 3
docker exec -i qb_oltp psql -U qb_admin -d qb_oltp -v ON_ERROR_STOP=1 < sql/oltp/03_sync_sequences.sql
```

**5. Skema DW.** `00` dan `71`/`73`–`75` dijalankan sebagai `qb_admin` (file `71`, `74`, `75` berpindah ke
`qb_etl` sendiri lewat `SET ROLE`); `10`–`70` dan `72` dijalankan sebagai `qb_etl`.

```bash
docker exec -i qb_dw psql -U qb_admin -d qb_dw -v ON_ERROR_STOP=1 -v etl_pw="$QB_ETL_PASSWORD" -v demo_pw="$QB_DEMO_PASSWORD" < sql/dw/00_roles_schemas.sql
for f in 10_audit 20_stg 30_int 40_dims 50_facts 60_marts 70_grants_rls; do
  ( echo "SET ROLE qb_etl;"; cat "sql/dw/$f.sql" ) | docker exec -i qb_dw psql -U qb_admin -d qb_dw -v ON_ERROR_STOP=1 -q
done
docker exec -i qb_dw psql -U qb_admin -d qb_dw -v ON_ERROR_STOP=1 -v demo_pw="$QB_DEMO_PASSWORD" < sql/dw/71_app_users.sql
( echo "SET ROLE qb_etl;"; cat sql/dw/72_app_freshness.sql ) | docker exec -i qb_dw psql -U qb_admin -d qb_dw -v ON_ERROR_STOP=1
for f in 73_demo_users 74_pipeline_views 75_etl_overview; do
  docker exec -i qb_dw psql -U qb_admin -d qb_dw -v ON_ERROR_STOP=1 < "sql/dw/$f.sql"
done
```

**6. ETL awal** (jendela 2020-12-01 s.d. 2026-10-01). Bisa sekaligus, atau per tahun agar hemat RAM.

```bash
PYTHONPATH=. python scripts/run_etl.py
# atau: PYTHONPATH=. python scripts/run_etl.py --from 2020-12-01 --to 2022-01-01   (lanjut per tahun)
```

Satu run: ekstrak OLTP dan file ke `stg` → `sql/etl/10_stg_to_int.sql` → `20_dims.sql` → `30_facts.sql` →
`40_portfolio_month.sql` (per bulan) → `50_refresh_marts.sql`, tercatat di `audit.etl_batch`. Run idempoten untuk
jendela yang sama. Alternatifnya, jalankan DAG `qb_initial_load` dari Airflow.

`sql/oltp/90_*`, `sql/etl/90_*`, `91_*`, `scripts/repair_*.py`, dan `scripts/fix_nav_after.py` adalah perbaikan
satu kali untuk data yang sudah dimuat sebelumnya; masing-masing punya petunjuk pemakaian di baris awal file.
`scripts/refresh_marts.py` menjalankan ulang refresh mart tanpa ETL.

## Airflow

Airflow 3 berjalan di `airflow/` (LocalExecutor, metadata di Postgres `af-postgres`, UI di
<http://localhost:8081>). Folder proyek di-mount ke `/opt/project` dan DAG dibaca dari `dags/`.

```bash
bash scripts/make_airflow_env.sh                  # membuat airflow/.env dari .env.local (localhost -> host.docker.internal)
cd airflow && docker compose up -d
```

| DAG | Jadwal | Alur task |
|---|---|---|
| `qb_initial_load` | manual (`schedule=None`) | `open_batch` → `extract_oltp` + `load_files` → `stg_to_int` → `dq_checks` → `dims` → `facts` → `portfolio_snapshot` → `refresh_marts` → `export_csv` → `close_batch` |
| `qb_daily` | 19:00 WIB (`0 19 * * *`) | `resolve_window` → grup `pasar` (`fetch_prices`, `fetch_fx`) → grup `simulasi_aplikasi` (`append_nav` → `simulate_oltp_day`) → grup `etl` (alur sama seperti di atas) |

Kedua DAG memakai `catchup=False` dan `max_active_runs=1`. `qb_daily` bisa di-trigger manual dengan parameter
`run_date` (YYYY-MM-DD). **Jeda (pause) `qb_daily` saat tidak dipakai**: setiap run menambah data simulasi ke OLTP,
jadi run yang tidak disengaja (misalnya saat DAG di-unpause atau di-trigger berulang) akan mengubah isi data.

Nilai `AIRFLOW__API_AUTH__JWT_SECRET`, `AIRFLOW__API__SECRET_KEY`, dan password Postgres metadata
(`airflow`) di `airflow/docker-compose.yaml` adalah nilai bawaan untuk lingkungan lokal; ganti bila dipakai di luar
laptop sendiri.

## Aplikasi Streamlit

```bash
QB_APP_DEMO_FROZEN=1 .venv/bin/streamlit run app/streamlit_app.py --server.port 8501
```

Buka <http://localhost:8501>. `QB_APP_DEMO_FROZEN=1` (mode demo beku) membuat lencana kesegaran data netral dan
menghitung keterlambatan data terhadap run ETL sukses terakhir, bukan terhadap hari ini (ETL harian sengaja
dijeda menjelang presentasi). Aplikasi login dengan user PostgreSQL langsung ke DW
(`QB_APP_HOST`/`QB_APP_PORT`/`QB_APP_DB`), mengunci sesi ke READ ONLY, dan menolak `qb_etl`, `qb_admin`,
`postgres`, superuser, serta role dengan BYPASSRLS. Tersedia dalam Bahasa Indonesia dan Inggris, tema terang dan gelap.

| Akun demo | Role | Halaman |
|---|---|---|
| `eksekutif` | `r_exec` | Sumber Data & Model, Proses ETL, Ringkasan, Portofolio Nasabah, Pendapatan Fee, Pasar |
| `operasional` | `r_ops` | Sumber Data & Model, Proses ETL, Ringkasan, Pasar, Pipeline & ETL |
| `keuangan` | `r_finance` | Sumber Data & Model, Proses ETL, Ringkasan, Pendapatan Fee |
| `pemasaran` | `r_marketing` | Sumber Data & Model, Proses ETL, Portofolio Nasabah, Pendapatan Fee, Pasar |
| `risiko` | `r_risk` | Sumber Data & Model, Proses ETL, Portofolio Nasabah, Kepatuhan (tanpa alert AML) |
| `kepatuhan` | `r_compliance` | Sumber Data & Model, Proses ETL, Portofolio Nasabah, Kepatuhan (termasuk AML) |

Akun di atas dibuat `sql/dw/73_demo_users.sql`; sandinya sandi demo lokal yang ditampilkan di expander
"Akun demo" pada halaman login (atur dengan `QB_APP_SHOW_DEMO_ACCOUNTS`). Akun lama `u_compliance`, `u_finance`,
`u_marketing` (`00_roles_schemas.sql`) serta `u_risk`, `u_exec`, `u_ops` (`71_app_users.sql`) memakai password
dari `QB_DEMO_PASSWORD`. Hak akses halaman ditentukan `qb/app/pages_registry.py` dan grant di database.

## Tes

```bash
pytest -q
```

- Sebagian besar tes (unit, generator, parser NAB, PII, DQ, dan tes aplikasi berbasis Streamlit AppTest dengan
  data tiruan) tidak butuh database.
- `tests/test_sql_pipeline.py` butuh DW menyala dan `psql` di host. Tes ini **menghapus dan membuat ulang**
  database uji `qb_dw_test` (bukan `qb_dw`):

  ```bash
  set -a; source .env; set +a
  PGHOST=localhost PGPORT=5434 pytest -q tests/test_sql_pipeline.py
  ```

- Beberapa tes di `tests/test_app_fix14.py` membaca DW asli bila tersedia dan otomatis di-*skip* bila tidak.

Query bukti (hanya `SELECT`) ada di `sql/tests/`: `07_bukti.sql`, `08_bukti_laporan.sql` (hasilnya di
`docs/bukti_laporan.txt`), `09_bukti_alert.sql`. Contoh:

```bash
docker exec -i qb_dw psql -U qb_admin -d qb_dw -v ON_ERROR_STOP=1 < sql/tests/08_bukti_laporan.sql
```

`bash scripts/fase7_cek_csv.sh` memeriksa ekspor Tableau (jumlah file, tidak ada `customer_id`, tidak ada file AML).

## Keamanan dan privasi

- **PII tidak pernah masuk DW mentah**: NIK di-hash SHA-256 dengan salt `QB_PII_SALT`, nama disamarkan, email
  hanya domain, telepon hanya 3 digit terakhir (`qb/extract/pii.py`).
- **Row Level Security** pada `mart.compliance_alerts`: `r_compliance` melihat semua alert, `r_risk` hanya alert
  non-AML. `compliance_alert_summary` tidak diberikan ke `r_risk` untuk mencegah *tipping-off*.
- **Least privilege**: ekstraksi OLTP memakai role read-only `qb_extract`; tiap peran aplikasi hanya diberi
  `SELECT` pada mart yang dibutuhkan; akun demo tanpa SUPERUSER/BYPASSRLS dan tercatat dengan `log_statement = 'all'`.
- **Ekspor Tableau** tidak memuat `compliance_alerts` maupun `portfolio_performance_customer`.
- File `.env`, `.env.local`, dan `airflow/.env` tidak di-commit; gunakan `.env.example` sebagai acuan.

## Batasan

- Data transaksi, nasabah, dan NAB adalah simulasi; angka bisnis tidak mencerminkan perusahaan nyata.
- Harga dari yfinance tidak resmi dan bisa tidak lengkap; hari kosong diisi *carry forward*.
- Seluruh sistem dirancang untuk satu mesin lokal (Docker Desktop), bukan untuk produksi; sandi demo dan secret
  Airflow adalah nilai lokal.
- Autentikasi memakai user PostgreSQL langsung, bukan SSO.
