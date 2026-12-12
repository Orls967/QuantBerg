"""Isi halaman "Proses ETL" (Perbaikan 13 butir D3): sembilan tahap sesuai urutan dags/qb_daily.py.

Semua aturan dibaca dari dags/qb_daily.py, qb/etl/tasks.py, qb/extract/*.py, qb/dq/checks.py, dan sql/etl/*.sql.
tests/test_app_fix13.py memeriksa nama tabel, kode karantina, dan nama task terhadap file-file itu.
Daftar cek kualitas tidak disalin: halaman membacanya langsung dari qb.dq.checks.CHECKS.
Halaman Pipeline & ETL berisi status run; modul ini hanya menjelaskan cara kerja.
"""
from __future__ import annotations

from dataclasses import dataclass

from qb.app.pipeline_meta import MAX_ACTIVE_RUNS, RETRIES, RETRY_DELAY_MIN, SCHEDULE_CRON
from qb.app.table_catalog import tables_in_schema

Text = tuple[str, str]

# Tidak dihitung view mart.etl_layer_counts: totalnya mencakup alert AML (anti tipping-off)
UNCOUNTED_TABLES: frozenset[str] = frozenset({"mart.compliance_alerts", "mart.compliance_alert_summary"})


@dataclass(frozen=True)
class EtlStage:
    key: str
    title: Text
    tasks: tuple[str, ...]            # task_id di dags/qb_daily.py
    input_tables: tuple[str, ...]
    input_other: Text | None          # sumber yang bukan tabel DW
    output_tables: tuple[str, ...]
    output_other: Text | None
    rules: tuple[Text, ...]


def _names(schema: str, prefix: str = "", skip: tuple[str, ...] = ()) -> tuple[str, ...]:
    return tuple(i.name for i in tables_in_schema(schema) if i.short_name.startswith(prefix) and i.short_name not in skip)


_STG = _names("stg")
_INT = _names("int")
_DIMS = _names("edw", "dim_")
_FACTS = _names("edw", "fact_", ("fact_portfolio_monthly",))
_MARTS = tuple(i.name for i in tables_in_schema("mart") if i.kind != "view")
_OPS = _names("ops", skip=("sim_log",))

ETL_STAGES: tuple[EtlStage, ...] = (
    EtlStage(
        "window",
        ("Jendela dan sumber", "Window and sources"),
        ("resolve_window", "fetch_prices", "fetch_fx", "append_nav", "simulate_oltp_day", "open_batch"),
        (),
        (
            "qb_oltp (skema ops), master_reference.xlsx, file NAB (ARK, BNT, LTR), yfinance, Frankfurter",
            "qb_oltp (ops schema), master_reference.xlsx, NAV files (ARK, BNT, LTR), yfinance, Frankfurter",
        ),
        ("audit.etl_batch",),
        ("file di data/raw: prices, fx, nav", "files in data/raw: prices, fx, nav"),
        (
            ("resolve_window menetapkan satu hari data d dengan jendela [window_start, window_end): d pukul 00.00 WIB sampai d+1 pukul 00.00 WIB.",
             "resolve_window sets one data day d with the window [window_start, window_end): d at 00:00 WIB to d+1 at 00:00 WIB."),
            ("Harga dan kurs diambil mulai d−5, sehingga koreksi dari penyedia ikut terbaca.",
             "Prices and rates are fetched from d−5, so corrections by the provider are picked up."),
            ("append_nav dan simulate_oltp_day adalah SIMULASI: menulis file NAB dan transaksi satu hari ke qb_oltp.",
             "append_nav and simulate_oltp_day are a SIMULATION: they write the NAV files and one day of transactions to qb_oltp."),
            ("open_batch menulis satu baris ke audit.etl_batch. batch_id dari baris itu ditempelkan ke semua baris fakta.",
             "open_batch writes one row to audit.etl_batch. The batch_id of that row is attached to all fact rows."),
        ),
    ),
    EtlStage(
        "extract",
        ("Extract → stg", "Extract → stg"),
        ("extract_oltp", "load_files"),
        _OPS,
        (
            "master_reference.xlsx, file NAB, file harga yfinance, file kurs Frankfurter",
            "master_reference.xlsx, NAV files, yfinance price files, Frankfurter rate files",
        ),
        _STG,
        None,
        (
            ("Semua tabel stg dikosongkan lalu diisi ulang setiap run, dan semua kolomnya bertipe teks.",
             "All stg tables are truncated and reloaded on every run, and all their columns are text."),
            ("OLTP: customers, accounts, orders, trades, fee_charges, dan cash_movements diambil bila updated_at berada di jendela.",
             "OLTP: customers, accounts, orders, trades, fee_charges, and cash_movements are taken when updated_at falls in the window."),
            ("customer_profile_history dan instrument_history memakai effective_at; channels, promotions, dan instruments diambil penuh.",
             "customer_profile_history and instrument_history use effective_at; channels, promotions, and instruments are taken in full."),
            ("Data pribadi disamarkan sebelum masuk stg: NIK menjadi hash SHA-256 dengan salt, nama disamarkan, email hanya domain, telepon hanya tiga digit terakhir. Nomor RDN tidak diambil.",
             "Personal data is masked before it reaches stg: the national ID becomes a salted SHA-256 hash, names are masked, emails keep the domain only, phones keep the last three digits. The RDN number is not taken."),
            ("File NAB dibaca parser per manajer investasi: ARK dan LTR memakai pemisah koma dan tanggal ISO; BNT memakai titik koma, desimal koma, dan tanggal dd/mm/yyyy.",
             "NAV files are read by one parser per fund manager: ARK and LTR use comma separators and ISO dates; BNT uses semicolons, decimal commas, and dd/mm/yyyy dates."),
            ("master_reference.xlsx dibaca read_excel: sheet bi_rate, fee_schedule, dan risk_profile_matrix.",
             "master_reference.xlsx is read with read_excel: sheets bi_rate, fee_schedule, and risk_profile_matrix."),
        ),
    ),
    EtlStage(
        "clean",
        ("Pembersihan → int", "Cleansing → int"),
        ("stg_to_int",),
        _STG,
        None,
        (*_INT, "audit.dq_quarantine"),
        None,
        (
            ("Teks dikonversi ke tipe angka, tanggal, dan boolean.", "Text is cast to numeric, date, and boolean types."),
            ("Kota dan provinsi memakai initcap(btrim()), risk_profile lower(btrim()), dan bank_code upper(btrim()).",
             "City and province use initcap(btrim()), risk_profile lower(btrim()), and bank_code upper(btrim())."),
            ("customer_id pada order dan mutasi dana dicari lewat int.accounts.",
             "customer_id on orders and cash movements is looked up through int.accounts."),
            ("Baris stg.fee_charges diubah menjadi kolom fee_broker dan tax di int.trades.",
             "Rows of stg.fee_charges become the fee_broker and tax columns of int.trades."),
            ("Tanggal harga IHSG menandai hari bursa di edw.dim_date. Hari bursa tanpa harga atau kurs memakai nilai terakhir dan ditandai is_price_estimated atau is_rate_carried.",
             "IHSG price dates mark trading days in edw.dim_date. Trading days without a price or rate use the last value and are flagged is_price_estimated or is_rate_carried."),
            ("Baris yang ditolak disimpan utuh di audit.dq_quarantine bersama kode alasannya.",
             "Rejected rows are kept in full in audit.dq_quarantine with their reason code."),
        ),
    ),
    EtlStage(
        "quality",
        ("Cek kualitas", "Quality checks"),
        ("dq_checks",),
        ("int.orders", "int.trades", "int.cash_movements", "int.market_price_daily", "int.customers", "audit.dq_quarantine"),
        None,
        ("audit.dq_result",),
        None,
        (
            ("Setiap cek menghasilkan satu angka, yaitu jumlah atau porsi baris gagal, lalu dibandingkan dengan batasnya. quarantine_by_reason mencatat satu hasil per kode karantina.",
             "Each check returns one number, the count or share of failed rows, which is compared with its limit. quarantine_by_reason logs one result per quarantine code."),
            ("Cek CRITICAL yang gagal menggagalkan task tanpa retry, sehingga tahap 5 dan seterusnya tidak berjalan. Cek WARN hanya dicatat.",
             "A failed CRITICAL check fails the task without a retry, so stage 5 and later do not run. WARN checks are only logged."),
            ("Cek rekonsiliasi membandingkan baris staging dengan baris int ditambah baris karantina.",
             "Reconciliation checks compare staging rows with int rows plus quarantined rows."),
            ("Lima cek lain berjalan di tahap 9, setelah fakta terisi.", "Five other checks run in stage 9, after the facts are loaded."),
        ),
    ),
    EtlStage(
        "dims",
        ("Dimensi → edw.dim_*", "Dimensions → edw.dim_*"),
        ("dims",),
        ("int.customers", "int.customer_profile_history", "int.instruments", "int.instrument_history", "int.channels", "int.promotions"),
        None,
        _DIMS,
        None,
        (
            ("edw.dim_customer menyimpan versi baru (SCD2) saat risk_profile, income_band, atau kyc_status berubah. Atribut city, province, email_domain, is_email_valid, dan occupation ditimpa (SCD1).",
             "edw.dim_customer stores a new version (SCD2) when risk_profile, income_band, or kyc_status changes. The city, province, email_domain, is_email_valid, and occupation attributes are overwritten (SCD1)."),
            ("edw.dim_instrument menyimpan versi baru (SCD2) saat risk_level, is_lq45, atau board berubah. Atribut symbol, name, sector, fund_type, mi_code, lot_size, dan is_tradable ditimpa (SCD1).",
             "edw.dim_instrument stores a new version (SCD2) when risk_level, is_lq45, or board changes. The symbol, name, sector, fund_type, mi_code, lot_size, and is_tradable attributes are overwritten (SCD1)."),
            ("Perubahan dikenali dari hash md5 (row_hash). Versi lama ditutup lewat valid_to dan is_current = false.",
             "Changes are detected with an md5 hash (row_hash). The old version is closed through valid_to and is_current = false."),
            ("edw.dim_channel dan edw.dim_promotion memakai SCD1 lewat ON CONFLICT DO UPDATE.",
             "edw.dim_channel and edw.dim_promotion use SCD1 through ON CONFLICT DO UPDATE."),
            ("edw.dim_date, edw.dim_order_profile, edw.dim_cash_profile, dan edw.dim_currency diisi saat tabel dibuat, bukan oleh task ini.",
             "edw.dim_date, edw.dim_order_profile, edw.dim_cash_profile, and edw.dim_currency are filled when the tables are created, not by this task."),
            ("Setiap dimensi punya surrogate key. Semua kecuali edw.dim_currency punya baris UNKNOWN berkunci -1; edw.dim_promotion juga punya baris 0 untuk tanpa promo.",
             "Every dimension has a surrogate key. All except edw.dim_currency have an UNKNOWN row with key -1; edw.dim_promotion also has row 0 for no promotion."),
        ),
    ),
    EtlStage(
        "facts",
        ("Fakta → edw.fact_*", "Facts → edw.fact_*"),
        ("facts",),
        ("int.orders", "int.trades", "int.cash_movements", "int.market_price_daily", "int.fx_daily", "int.promotions",
         "int.ref_fee_schedule", "int.ref_risk_matrix", *_DIMS),
        None,
        _FACTS,
        None,
        (
            ("Semua fakta di tahap ini di-upsert dengan INSERT … ON CONFLICT (kunci utama) DO UPDATE, sehingga run ulang tidak menggandakan baris.",
             "All facts in this stage are upserted with INSERT … ON CONFLICT (primary key) DO UPDATE, so a repeated run does not duplicate rows."),
            ("edw.fact_order: accumulating snapshot, kunci (order_id, created_date_key). Tanggal terpenuhi dan setelmen diisi saat transaksinya ada. Versi dimensi yang dipakai adalah yang berlaku saat order dibuat.",
             "edw.fact_order: accumulating snapshot, key (order_id, created_date_key). The fill and settlement dates are set once the trades exist. It uses the dimension version valid when the order was created."),
            ("edw.fact_trade: transaction fact, kunci (trade_id, trade_date_key). Kunci dimensinya diambil dari edw.fact_order.",
             "edw.fact_trade: transaction fact, key (trade_id, trade_date_key). Its dimension keys come from edw.fact_order."),
            ("Fee seharusnya = nilai bruto × tarif × (1 − potongan promo); varians = fee broker − fee seharusnya. Potongan hanya berlaku untuk transaksi beli dengan promo FREE_FEE_BUY yang masih berlaku.",
             "Expected fee = gross value × rate × (1 − promotion discount); variance = broker fee − expected fee. The discount applies only to buy trades with a valid FREE_FEE_BUY promotion."),
            ("edw.fact_cash_movement: transaction fact, kunci movement_id. signed_amount_idr negatif untuk penarikan dan 0 bila gagal.",
             "edw.fact_cash_movement: transaction fact, key movement_id. signed_amount_idr is negative for withdrawals and 0 when failed."),
            ("edw.fact_market_price_daily: snapshot harian, kunci (date_key, instrument_id). return_1d dihitung dari adj_close.",
             "edw.fact_market_price_daily: daily snapshot, key (date_key, instrument_id). return_1d is computed from adj_close."),
            ("edw.fact_fx_daily: satu kurs per mata uang per tanggal, kunci (date_key, currency_sk).",
             "edw.fact_fx_daily: one rate per currency per date, key (date_key, currency_sk)."),
            ("Junk dimension: sisi, tipe, status, ketidaksesuaian, dan override order dipetakan ke edw.dim_order_profile; tipe mutasi, bank, dan status ke edw.dim_cash_profile. Tanpa pasangan, kuncinya -1.",
             "Junk dimensions: order side, type, status, mismatch, and override map to edw.dim_order_profile; movement type, bank, and status map to edw.dim_cash_profile. Without a match the key is -1."),
        ),
    ),
    EtlStage(
        "portfolio",
        ("Snapshot portofolio", "Portfolio snapshot"),
        ("portfolio_snapshot",),
        ("edw.fact_trade", "edw.dim_order_profile", "edw.dim_customer", "edw.dim_instrument", "int.market_price_daily"),
        None,
        ("edw.fact_portfolio_monthly",),
        None,
        (
            ("Grain: satu nasabah × satu instrumen × satu akhir bulan. Bulan yang tersentuh jendela run dihapus lalu dihitung ulang (DELETE + INSERT).",
             "Grain: one customer × one instrument × one month end. Months touched by the run window are deleted and recomputed (DELETE + INSERT)."),
            ("Unit akhir = unit akhir bulan sebelumnya + unit beli − unit jual.", "Ending units = previous month-end units + units bought − units sold."),
            ("Harga beli rata-rata = nilai beli kumulatif ÷ unit beli kumulatif.", "Average cost = cumulative buy value ÷ cumulative buy units."),
            ("Nilai pasar = unit akhir × harga penutupan terakhir. Untung rugi belum terealisasi = unit akhir × (harga penutupan − harga beli rata-rata).",
             "Market value = ending units × last closing price. Unrealized profit or loss = ending units × (closing price − average cost)."),
            ("Arus bersih = nilai beli − nilai jual pada bulan itu.", "Net flow = buy value − sell value in the month."),
        ),
    ),
    EtlStage(
        "marts",
        ("Mart → mart.*", "Marts → mart.*"),
        ("refresh_marts",),
        (*_names("edw", "fact_"), "edw.dim_customer", "edw.dim_instrument", "edw.dim_date", "int.ref_bi_rate"),
        None,
        _MARTS,
        None,
        (
            ("mart.compliance_alerts adalah tabel biasa yang dibangun ulang dengan TRUNCATE + INSERT. Mart lain adalah materialized view yang di-refresh dengan REFRESH MATERIALIZED VIEW CONCURRENTLY, sehingga tetap bisa dibaca.",
             "mart.compliance_alerts is a regular table rebuilt with TRUNCATE + INSERT. The other marts are materialized views refreshed with REFRESH MATERIALIZED VIEW CONCURRENTLY, so they stay readable."),
            ("Aturan Structuring: minimal 3 top-up berhasil dalam 7 hari, masing-masing di bawah Rp500 juta, dengan total Rp500 juta atau lebih.",
             "Structuring rule: at least 3 successful top-ups within 7 days, each below Rp500 million, with a total of Rp500 million or more."),
            ("Aturan Pass-through: top-up Rp100 juta atau lebih yang ditarik minimal 90% paling lambat 3 hari kalender kemudian, tanpa transaksi di antaranya.",
             "Pass-through rule: a top-up of Rp100 million or more of which at least 90% is withdrawn within 3 calendar days, with no trades in between."),
            ("Aturan Repeated mismatch: minimal 3 order beli di atas profil risiko dalam satu bulan.",
             "Repeated mismatch rule: at least 3 buy orders above the risk profile in one month."),
            ("Row Level Security pada mart.compliance_alerts: peran Kepatuhan membaca semua baris, peran Risiko hanya baris non-AML. Peran lain tidak punya hak baca.",
             "Row Level Security on mart.compliance_alerts: the Compliance role reads all rows, the Risk role only non-AML rows. Other roles have no read access."),
        ),
    ),
    EtlStage(
        "close",
        ("Ekspor dan penutupan", "Export and closing"),
        ("export_csv", "close_batch"),
        (*tuple(m for m in _MARTS if m not in ("mart.compliance_alerts", "mart.portfolio_performance_customer")),
         "edw.fact_order", "edw.fact_cash_movement", "edw.fact_portfolio_monthly", "audit.dq_quarantine"),
        None,
        ("audit.dq_result", "audit.etl_batch"),
        ("exports/tableau/*.csv", "exports/tableau/*.csv"),
        (
            ("export_csv menulis satu CSV per mart. mart.compliance_alerts dan mart.portfolio_performance_customer tidak diekspor karena berisi data per nasabah.",
             "export_csv writes one CSV per mart. mart.compliance_alerts and mart.portfolio_performance_customer are not exported because they hold customer-level data."),
            ("close_batch menjalankan lima cek tahap akhir, mencatat jumlah karantina per kode ke kolom row_counts, lalu mengisi status SUCCESS dan waktu selesai.",
             "close_batch runs the five final checks, records quarantined rows per code in the row_counts column, then sets the SUCCESS status and the finish time."),
            (f"DAG dijadwalkan dengan cron {SCHEDULE_CRON} zona WIB, yaitu pukul 19.00 setiap hari.",
             f"The DAG is scheduled with cron {SCHEDULE_CRON} in the WIB time zone, which is 19:00 every day."),
            (f"Task yang gagal karena sebab lain diulang {RETRIES} kali dengan jeda {RETRY_DELAY_MIN} menit. max_active_runs={MAX_ACTIVE_RUNS} mencegah dua run menulis bersamaan.",
             f"A task that fails for any other reason is retried {RETRIES} times, {RETRY_DELAY_MIN} minutes apart. max_active_runs={MAX_ACTIVE_RUNS} prevents two runs from writing at the same time."),
        ),
    ),
)


# Kode karantina di sql/etl/10_stg_to_int.sql: kode -> (tabel sumber, arti)
QUARANTINE_CODES: dict[str, tuple[tuple[str, ...], Text]] = {
    "FUTURE_TIMESTAMP": (("stg.orders",), (
        "Waktu order lebih dari 1 hari setelah akhir jendela.", "Order time is more than 1 day after the window end.")),
    "INVALID_PRICE": (("stg.trades", "stg.prices"), (
        "Harga kosong atau tidak lebih dari nol.", "Price is empty or not above zero.")),
    "ORPHAN_ORDER": (("stg.trades",), (
        "Transaksi tanpa order induk di int.orders.", "Trade without a parent order in int.orders.")),
    "DUPLICATE_POSTING": (("stg.trades",), (
        "Order, waktu, unit, dan harga sama dengan transaksi ber-ID lebih kecil.",
        "Same order, time, units, and price as a trade with a smaller ID.")),
    "NON_POSITIVE_AMOUNT": (("stg.cash_movements",), (
        "Nominal mutasi kosong atau tidak lebih dari nol.", "Movement amount is empty or not above zero.")),
    "INVALID_NAV": (("stg.nav",), (
        "NAB kosong atau tidak lebih dari nol.", "NAV is empty or not above zero.")),
    "DUPLICATE_ROW": (("stg.nav",), (
        "Reksa dana dan tanggal yang sama muncul lebih dari sekali; satu baris tetap dimuat.",
        "The same fund and date appear more than once; one row is still loaded.")),
    "NAV_SPIKE": (("stg.nav", "int.market_price_daily"), (
        "NAB reksa dana pasar uang atau pendapatan tetap bergerak lebih dari 5% lalu berbalik lebih dari 5% pada data berikutnya. Baris dihapus dari int.market_price_daily.",
        "NAV of a money market or fixed income fund moves more than 5% and reverses more than 5% in the next record. The row is removed from int.market_price_daily.")),
}

# Tahap cek di qb/dq/checks.py -> task yang menjalankannya
CHECK_STAGE_TASK: dict[str, str] = {"post_int": "dq_checks", "close": "close_batch"}
