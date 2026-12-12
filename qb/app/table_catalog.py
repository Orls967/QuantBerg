"""Katalog metadata tabel untuk popup "Info tabel" (Perbaikan 13 butir A2).

Satu sumber untuk semua nama tabel yang tampil di aplikasi: ops.*, stg.*, int.*, edw.*, mart.*, audit.*.
Isi diambil dari DDL dan SQL di repo (sql/oltp/01_tables.sql, sql/dw/10_audit.sql s.d. 75_etl_overview.sql,
sql/etl/*.sql, qb/extract/*.py); tests/test_app_fix13.py mem-parse DDL dan gagal bila ada kolom atau tabel
yang tidak ada di sana. Peran pembaca mart/audit dihitung dari pages_registry.ROLE_MARTS.
Modul ini tidak membaca data dan tidak mengimpor streamlit. Setiap teks berupa pasangan (ID, EN).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from qb.app.pages_registry import ROLE_MARTS, VALID_ROLES

Text = tuple[str, str]

SCHEMAS: tuple[str, ...] = ("ops", "stg", "int", "edw", "mart", "audit")


@dataclass(frozen=True)
class ColumnInfo:
    name: str
    meaning: Text


@dataclass(frozen=True)
class TableInfo:
    name: str                          # schema.tabel
    kind: str                          # table | mview | view
    grain: Text                        # arti satu baris
    columns: tuple[ColumnInfo, ...]    # kolom utama
    sources: tuple[str, ...]           # tabel asal (schema.tabel) atau nama file/API
    refresh: Text                      # kapan diperbarui

    @property
    def schema(self) -> str:
        return self.name.split(".", 1)[0]

    @property
    def short_name(self) -> str:
        return self.name.split(".", 1)[1]


# ---------------------------------------------------------------------------
# Teks "kapan diperbarui"
# ---------------------------------------------------------------------------
_OPS: Text = (
    "Ditulis oleh aplikasi; di proyek ini oleh generator dan task simulate_oltp_day pada run qb_daily.",
    "Written by the application; in this project by the generator and the simulate_oltp_day task of the qb_daily run.",
)
_OPS_INIT: Text = (
    "Data induk di database OLTP. ETL membacanya penuh pada setiap run.",
    "Master data in the OLTP database. The ETL reads it in full on every run.",
)
_STG_OLTP: Text = (
    "Dikosongkan (TRUNCATE) lalu diisi ulang setiap run qb_daily, task extract_oltp. Isinya hanya baris jendela run terakhir.",
    "Truncated and reloaded on every qb_daily run by the extract_oltp task. It only holds rows of the latest run window.",
)
_STG_FULL: Text = (
    "Dikosongkan (TRUNCATE) lalu diisi penuh setiap run qb_daily, task extract_oltp.",
    "Truncated and fully reloaded on every qb_daily run by the extract_oltp task.",
)
_STG_FILE: Text = (
    "Dikosongkan (TRUNCATE) lalu diisi ulang setiap run qb_daily, task load_files.",
    "Truncated and reloaded on every qb_daily run by the load_files task.",
)
_INT: Text = (
    "Di-upsert (ON CONFLICT) setiap run qb_daily, task stg_to_int. Baris lama tetap tersimpan.",
    "Upserted (ON CONFLICT) on every qb_daily run by the stg_to_int task. Older rows are kept.",
)
_INT_REPLACE: Text = (
    "Diganti penuh setiap run qb_daily, task stg_to_int, bila staging terisi.",
    "Fully replaced on every qb_daily run by the stg_to_int task when staging has rows.",
)
_DIM: Text = ("Diperbarui setiap run qb_daily, task dims.", "Updated on every qb_daily run by the dims task.")
_DIM_STATIC: Text = (
    "Diisi sekali saat tabel dibuat (sql/dw/40_dims.sql); tidak diubah oleh ETL harian.",
    "Filled once when the table was created (sql/dw/40_dims.sql); not changed by the daily ETL.",
)
_FACT: Text = (
    "Di-upsert (ON CONFLICT) setiap run qb_daily, task facts.",
    "Upserted (ON CONFLICT) on every qb_daily run by the facts task.",
)
_MV: Text = (
    "Di-refresh setiap run qb_daily, task refresh_marts (REFRESH MATERIALIZED VIEW CONCURRENTLY).",
    "Refreshed on every qb_daily run by the refresh_marts task (REFRESH MATERIALIZED VIEW CONCURRENTLY).",
)
_VIEW: Text = (
    "View: dihitung dari tabel asal setiap kali dibaca.",
    "View: computed from its source tables each time it is read.",
)


def _t(name: str, kind: str, grain: Text, columns: list[tuple[str, str, str]], sources: tuple[str, ...], refresh: Text) -> TableInfo:
    return TableInfo(
        name=name,
        kind=kind,
        grain=grain,
        columns=tuple(ColumnInfo(c, (i, e)) for c, i, e in columns),
        sources=sources,
        refresh=refresh,
    )


_TABLES: tuple[TableInfo, ...] = (
    # =====================================================================
    # OLTP qb_oltp (sql/oltp/01_tables.sql)
    # =====================================================================
    _t("ops.channels", "table", ("Satu kanal transaksi.", "One transaction channel."), [
        ("channel_code", "kode kanal (kunci utama)", "channel code (primary key)"),
        ("channel_name", "nama kanal", "channel name"),
    ], (), _OPS_INIT),
    _t("ops.promotions", "table", ("Satu program promosi.", "One promotion program."), [
        ("promo_code", "kode promo (kunci utama)", "promotion code (primary key)"),
        ("promo_type", "jenis promo", "promotion type"),
        ("start_date", "tanggal mulai", "start date"),
        ("end_date", "tanggal berakhir", "end date"),
        ("fee_discount_pct", "potongan fee dalam persen", "fee discount in percent"),
    ], (), _OPS_INIT),
    _t("ops.customers", "table", ("Satu nasabah.", "One customer."), [
        ("customer_id", "ID nasabah (kunci utama)", "customer ID (primary key)"),
        ("cif_no", "nomor CIF, unik", "CIF number, unique"),
        ("risk_profile", "profil risiko saat ini", "current risk profile"),
        ("kyc_status", "status KYC", "KYC status"),
        ("registered_at", "waktu pendaftaran", "registration time"),
        ("updated_at", "waktu perubahan terakhir, dipakai ekstraksi", "last change time, used by the extraction"),
    ], (), _OPS),
    _t("ops.customer_profile_history", "table",
       ("Satu penilaian profil nasabah pada satu waktu berlaku.", "One customer profile assessment at one effective time."), [
        ("hist_id", "ID riwayat (kunci utama)", "history ID (primary key)"),
        ("customer_id", "nasabah (FK ke ops.customers)", "customer (FK to ops.customers)"),
        ("risk_profile", "profil risiko hasil penilaian", "assessed risk profile"),
        ("income_band", "kelompok penghasilan", "income band"),
        ("effective_at", "waktu mulai berlaku", "effective time"),
    ], (), _OPS),
    _t("ops.accounts", "table", ("Satu rekening efek; satu nasabah punya satu rekening.", "One securities account; one account per customer."), [
        ("account_id", "ID rekening (kunci utama)", "account ID (primary key)"),
        ("customer_id", "pemilik (FK ke ops.customers), unik", "owner (FK to ops.customers), unique"),
        ("rdn_bank", "bank rekening dana nasabah", "customer fund account bank"),
        ("status", "status rekening", "account status"),
    ], (), _OPS),
    _t("ops.instruments", "table", ("Satu instrumen: saham, reksa dana, atau indeks.", "One instrument: stock, mutual fund, or index."), [
        ("instrument_id", "ID instrumen (kunci utama)", "instrument ID (primary key)"),
        ("symbol", "kode instrumen, unik", "instrument symbol, unique"),
        ("asset_class", "SAHAM, REKSA_DANA, atau INDEKS", "SAHAM (stock), REKSA_DANA (fund), or INDEKS (index)"),
        ("risk_level", "tingkat risiko saat ini", "current risk level"),
    ], (), _OPS_INIT),
    _t("ops.instrument_history", "table",
       ("Satu versi atribut instrumen pada satu waktu berlaku.", "One version of instrument attributes at one effective time."), [
        ("hist_id", "ID riwayat (kunci utama)", "history ID (primary key)"),
        ("instrument_id", "instrumen (FK ke ops.instruments)", "instrument (FK to ops.instruments)"),
        ("risk_level", "tingkat risiko", "risk level"),
        ("is_lq45", "termasuk indeks LQ45", "member of the LQ45 index"),
        ("effective_at", "waktu mulai berlaku", "effective time"),
    ], (), _OPS),
    _t("ops.orders", "table", ("Satu order beli atau jual.", "One buy or sell order."), [
        ("order_id", "ID order (kunci utama)", "order ID (primary key)"),
        ("account_id", "rekening (FK ke ops.accounts)", "account (FK to ops.accounts)"),
        ("instrument_id", "instrumen (FK ke ops.instruments)", "instrument (FK to ops.instruments)"),
        ("side", "BUY atau SELL", "BUY or SELL"),
        ("status", "FILLED, PARTIAL, CANCELED, REJECTED, EXPIRED, atau OPEN", "FILLED, PARTIAL, CANCELED, REJECTED, EXPIRED, or OPEN"),
        ("is_suitability_override", "nasabah menyetujui pembelian di luar profilnya", "customer accepted a purchase outside their profile"),
    ], (), _OPS),
    _t("ops.trades", "table", ("Satu transaksi (eksekusi) dari sebuah order.", "One trade (execution) of an order."), [
        ("trade_id", "ID transaksi (kunci utama)", "trade ID (primary key)"),
        ("order_id", "order induk (FK ke ops.orders)", "parent order (FK to ops.orders)"),
        ("units", "jumlah unit", "units"),
        ("price", "harga per unit", "price per unit"),
        ("gross_amount", "nilai bruto", "gross amount"),
        ("settlement_date", "tanggal setelmen", "settlement date"),
    ], (), _OPS),
    _t("ops.fee_charges", "table", ("Satu biaya pada satu transaksi.", "One charge on one trade."), [
        ("fee_id", "ID biaya (kunci utama)", "charge ID (primary key)"),
        ("trade_id", "transaksi (FK ke ops.trades)", "trade (FK to ops.trades)"),
        ("fee_type", "BROKER atau TAX_PPH", "BROKER or TAX_PPH"),
        ("amount", "nominal biaya", "charge amount"),
    ], (), _OPS),
    _t("ops.cash_movements", "table", ("Satu mutasi dana: top-up atau penarikan.", "One cash movement: top-up or withdrawal."), [
        ("movement_id", "ID mutasi (kunci utama)", "movement ID (primary key)"),
        ("account_id", "rekening (FK ke ops.accounts)", "account (FK to ops.accounts)"),
        ("movement_type", "TOPUP atau WITHDRAW", "TOPUP or WITHDRAW"),
        ("amount", "nominal", "amount"),
        ("status", "SUCCESS atau FAILED", "SUCCESS or FAILED"),
    ], (), _OPS),
    _t("ops.sim_log", "table",
       ("Satu tanggal yang sudah dibangkitkan simulator. Tidak diambil ETL.",
        "One date already generated by the simulator. Not extracted by the ETL."), [
        ("sim_date", "tanggal simulasi (kunci utama)", "simulated date (primary key)"),
        ("created_at", "waktu pencatatan", "record time"),
    ], (), _OPS),

    # =====================================================================
    # stg (sql/dw/20_stg.sql): semua kolom bertipe text
    # =====================================================================
    _t("stg.customers", "table", ("Satu nasabah yang berubah pada jendela run, data pribadi sudah disamarkan.",
                                   "One customer changed within the run window, personal data already masked."), [
        ("customer_id", "ID nasabah", "customer ID"),
        ("nik_hash", "hash SHA-256 NIK dengan salt", "salted SHA-256 hash of the national ID"),
        ("name_masked", "nama yang disamarkan", "masked name"),
        ("email_domain", "domain email saja", "email domain only"),
        ("phone_last3", "tiga digit terakhir telepon", "last three phone digits"),
    ], ("ops.customers",), _STG_OLTP),
    _t("stg.customer_profile_history", "table", ("Satu penilaian profil dengan effective_at di jendela run.",
                                                  "One profile assessment with effective_at in the run window."), [
        ("hist_id", "ID riwayat", "history ID"),
        ("customer_id", "ID nasabah", "customer ID"),
        ("effective_at", "waktu mulai berlaku", "effective time"),
    ], ("ops.customer_profile_history",), _STG_OLTP),
    _t("stg.accounts", "table", ("Satu rekening yang berubah pada jendela run. Nomor RDN tidak diambil.",
                                  "One account changed within the run window. The RDN number is not extracted."), [
        ("account_id", "ID rekening", "account ID"),
        ("customer_id", "ID nasabah", "customer ID"),
        ("status", "status rekening", "account status"),
    ], ("ops.accounts",), _STG_OLTP),
    _t("stg.instruments", "table", ("Satu instrumen.", "One instrument."), [
        ("instrument_id", "ID instrumen", "instrument ID"),
        ("symbol", "kode instrumen", "instrument symbol"),
        ("asset_class", "kelas aset", "asset class"),
    ], ("ops.instruments",), _STG_FULL),
    _t("stg.instrument_history", "table", ("Satu versi atribut instrumen dengan effective_at di jendela run.",
                                            "One instrument attribute version with effective_at in the run window."), [
        ("hist_id", "ID riwayat", "history ID"),
        ("instrument_id", "ID instrumen", "instrument ID"),
        ("effective_at", "waktu mulai berlaku", "effective time"),
    ], ("ops.instrument_history",), _STG_OLTP),
    _t("stg.channels", "table", ("Satu kanal transaksi.", "One transaction channel."), [
        ("channel_code", "kode kanal", "channel code"),
        ("channel_name", "nama kanal", "channel name"),
    ], ("ops.channels",), _STG_FULL),
    _t("stg.promotions", "table", ("Satu program promosi.", "One promotion program."), [
        ("promo_code", "kode promo", "promotion code"),
        ("promo_type", "jenis promo", "promotion type"),
        ("fee_discount_pct", "potongan fee dalam persen", "fee discount in percent"),
    ], ("ops.promotions",), _STG_FULL),
    _t("stg.orders", "table", ("Satu order yang berubah pada jendela run.", "One order changed within the run window."), [
        ("order_id", "ID order", "order ID"),
        ("status", "status order", "order status"),
        ("created_at", "waktu order dibuat", "order creation time"),
        ("updated_at", "waktu perubahan terakhir", "last change time"),
    ], ("ops.orders",), _STG_OLTP),
    _t("stg.trades", "table", ("Satu transaksi yang berubah pada jendela run.", "One trade changed within the run window."), [
        ("trade_id", "ID transaksi", "trade ID"),
        ("order_id", "ID order induk", "parent order ID"),
        ("price", "harga per unit", "price per unit"),
    ], ("ops.trades",), _STG_OLTP),
    _t("stg.fee_charges", "table", ("Satu biaya transaksi yang berubah pada jendela run.", "One trade charge changed within the run window."), [
        ("fee_id", "ID biaya", "charge ID"),
        ("trade_id", "ID transaksi", "trade ID"),
        ("fee_type", "BROKER atau TAX_PPH", "BROKER or TAX_PPH"),
        ("amount", "nominal biaya", "charge amount"),
    ], ("ops.fee_charges",), _STG_OLTP),
    _t("stg.cash_movements", "table", ("Satu mutasi dana yang berubah pada jendela run.", "One cash movement changed within the run window."), [
        ("movement_id", "ID mutasi", "movement ID"),
        ("movement_type", "TOPUP atau WITHDRAW", "TOPUP or WITHDRAW"),
        ("amount", "nominal", "amount"),
        ("bank_code", "kode bank, belum distandarkan", "bank code, not yet standardized"),
    ], ("ops.cash_movements",), _STG_OLTP),
    _t("stg.prices", "table", ("Satu harga satu simbol pada satu tanggal, dari file CSV harga.",
                                "One symbol price on one date, from the price CSV files."), [
        ("symbol", "kode saham atau IHSG", "stock symbol or IHSG"),
        ("date", "tanggal harga", "price date"),
        ("close", "harga penutupan", "closing price"),
        ("adj_close", "penutupan disesuaikan", "adjusted close"),
        ("source_file", "nama file asal", "source file name"),
    ], ("yfinance (data/raw/prices)",), _STG_FILE),
    _t("stg.nav", "table", ("Satu baris NAB satu reksa dana pada satu tanggal, dari file manajer investasi.",
                             "One NAV row of one fund on one date, from the fund manager files."), [
        ("fund_code", "kode reksa dana", "fund code"),
        ("date", "tanggal NAB", "NAV date"),
        ("nav", "NAB per unit", "NAV per unit"),
        ("source_file", "nama file asal", "source file name"),
    ], ("data/raw/nav (ARK, BNT, LTR)",), _STG_FILE),
    _t("stg.fx", "table", ("Satu kurs satu mata uang pada satu tanggal.", "One exchange rate of one currency on one date."), [
        ("date", "tanggal kurs", "rate date"),
        ("currency", "kode mata uang", "currency code"),
        ("idr_per_unit", "rupiah per satu unit mata uang", "rupiah per one currency unit"),
    ], ("Frankfurter v1 (data/raw/fx)",), _STG_FILE),
    _t("stg.ref_bi_rate", "table", ("Satu BI-Rate per bulan.", "One BI-Rate per month."), [
        ("month", "bulan", "month"),
        ("bi_rate_pct", "BI-Rate dalam persen", "BI-Rate in percent"),
    ], ("master_reference.xlsx (bi_rate)",), _STG_FILE),
    _t("stg.ref_fee_schedule", "table", ("Satu tarif per kelas aset, sisi, jenis biaya, dan masa berlaku.",
                                          "One rate per asset class, side, fee type, and validity period."), [
        ("effective_from", "awal berlaku", "valid from"),
        ("asset_class", "kelas aset", "asset class"),
        ("rate", "tarif terhadap nilai bruto", "rate applied to gross value"),
    ], ("master_reference.xlsx (fee_schedule)",), _STG_FILE),
    _t("stg.ref_risk_matrix", "table", ("Satu batas tingkat risiko per profil risiko.", "One risk level limit per risk profile."), [
        ("risk_profile", "profil risiko", "risk profile"),
        ("max_risk_level", "tingkat risiko instrumen tertinggi yang sesuai", "highest suitable instrument risk level"),
    ], ("master_reference.xlsx (risk_profile_matrix)",), _STG_FILE),

    # =====================================================================
    # int (sql/dw/30_int.sql)
    # =====================================================================
    _t("int.customers", "table", ("Satu nasabah, keadaan terakhir.", "One customer, latest state."), [
        ("customer_id", "ID nasabah (kunci utama)", "customer ID (primary key)"),
        ("city", "kota, huruf awal kapital", "city, title case"),
        ("risk_profile", "profil risiko, huruf kecil", "risk profile, lower case"),
        ("is_email_valid", "format email valid", "email format is valid"),
    ], ("stg.customers",), _INT),
    _t("int.customer_profile_history", "table", ("Satu penilaian profil nasabah.", "One customer profile assessment."), [
        ("hist_id", "ID riwayat (kunci utama)", "history ID (primary key)"),
        ("customer_id", "ID nasabah", "customer ID"),
        ("effective_at", "waktu mulai berlaku, menjadi valid_from di dimensi", "effective time, becomes valid_from in the dimension"),
    ], ("stg.customer_profile_history",), _INT),
    _t("int.accounts", "table", ("Satu rekening, keadaan terakhir.", "One account, latest state."), [
        ("account_id", "ID rekening (kunci utama)", "account ID (primary key)"),
        ("customer_id", "ID nasabah pemilik", "owner customer ID"),
    ], ("stg.accounts",), _INT),
    _t("int.instruments", "table", ("Satu instrumen, keadaan terakhir.", "One instrument, latest state."), [
        ("instrument_id", "ID instrumen (kunci utama)", "instrument ID (primary key)"),
        ("symbol", "kode instrumen, unik", "instrument symbol, unique"),
        ("fund_type", "jenis reksa dana", "fund type"),
    ], ("stg.instruments",), _INT),
    _t("int.instrument_history", "table", ("Satu versi atribut instrumen.", "One instrument attribute version."), [
        ("hist_id", "ID riwayat (kunci utama)", "history ID (primary key)"),
        ("instrument_id", "ID instrumen", "instrument ID"),
        ("effective_at", "waktu mulai berlaku", "effective time"),
    ], ("stg.instrument_history",), _INT),
    _t("int.channels", "table", ("Satu kanal transaksi.", "One transaction channel."), [
        ("channel_code", "kode kanal (kunci utama)", "channel code (primary key)"),
        ("channel_name", "nama kanal", "channel name"),
    ], ("stg.channels",), _INT),
    _t("int.promotions", "table", ("Satu program promosi.", "One promotion program."), [
        ("promo_code", "kode promo (kunci utama)", "promotion code (primary key)"),
        ("start_date", "tanggal mulai", "start date"),
        ("end_date", "tanggal berakhir", "end date"),
        ("fee_discount_pct", "potongan fee dalam persen", "fee discount in percent"),
    ], ("stg.promotions",), _INT),
    _t("int.orders", "table", ("Satu order, keadaan terakhir.", "One order, latest state."), [
        ("order_id", "ID order (kunci utama)", "order ID (primary key)"),
        ("customer_id", "nasabah, dicari lewat int.accounts", "customer, looked up through int.accounts"),
        ("status", "status order", "order status"),
        ("updated_at", "waktu perubahan terakhir", "last change time"),
    ], ("stg.orders", "int.accounts"), _INT),
    _t("int.trades", "table", ("Satu transaksi valid, dengan fee dan pajak sebagai kolom.", "One valid trade, with fee and tax as columns."), [
        ("trade_id", "ID transaksi (kunci utama)", "trade ID (primary key)"),
        ("order_id", "ID order induk", "parent order ID"),
        ("fee_broker", "jumlah biaya bertipe BROKER", "sum of BROKER charges"),
        ("tax", "jumlah biaya bertipe TAX_PPH", "sum of TAX_PPH charges"),
    ], ("stg.trades", "stg.fee_charges"), _INT),
    _t("int.cash_movements", "table", ("Satu mutasi dana bernominal positif.", "One cash movement with a positive amount."), [
        ("movement_id", "ID mutasi (kunci utama)", "movement ID (primary key)"),
        ("customer_id", "nasabah, dicari lewat int.accounts", "customer, looked up through int.accounts"),
        ("bank_code", "kode bank, huruf besar tanpa spasi tepi", "bank code, upper case and trimmed"),
    ], ("stg.cash_movements", "int.accounts"), _INT),
    _t("int.market_price_daily", "table", ("Satu harga satu instrumen pada satu tanggal.", "One instrument price on one date."), [
        ("instrument_id", "ID instrumen", "instrument ID"),
        ("date", "tanggal", "date"),
        ("close", "harga penutupan atau NAB", "closing price or NAV"),
        ("is_price_estimated", "harga dibawa dari hari sebelumnya", "price carried forward from an earlier day"),
        ("source", "yfinance, nav_file, atau carry_forward", "yfinance, nav_file, or carry_forward"),
    ], ("stg.prices", "stg.nav", "int.instruments"), _INT),
    _t("int.fx_daily", "table", ("Satu kurs satu mata uang pada satu tanggal.", "One exchange rate of one currency on one date."), [
        ("currency", "kode mata uang", "currency code"),
        ("date", "tanggal", "date"),
        ("idr_per_unit", "rupiah per satu unit mata uang", "rupiah per one currency unit"),
        ("is_rate_carried", "kurs dibawa dari hari sebelumnya", "rate carried forward from an earlier day"),
    ], ("stg.fx",), _INT),
    _t("int.ref_bi_rate", "table", ("Satu BI-Rate per bulan.", "One BI-Rate per month."), [
        ("month", "bulan (kunci utama)", "month (primary key)"),
        ("bi_rate", "BI-Rate sebagai pecahan", "BI-Rate as a fraction"),
    ], ("stg.ref_bi_rate",), _INT),
    _t("int.ref_fee_schedule", "table", ("Satu tarif per kelas aset, sisi, jenis biaya, dan awal berlaku.",
                                          "One rate per asset class, side, fee type, and start date."), [
        ("effective_from", "awal berlaku", "valid from"),
        ("effective_to", "akhir berlaku", "valid to"),
        ("rate", "tarif terhadap nilai bruto", "rate applied to gross value"),
    ], ("stg.ref_fee_schedule",), _INT_REPLACE),
    _t("int.ref_risk_matrix", "table", ("Satu batas tingkat risiko per profil risiko.", "One risk level limit per risk profile."), [
        ("risk_profile", "profil risiko (kunci utama)", "risk profile (primary key)"),
        ("max_risk_level", "tingkat risiko instrumen tertinggi yang sesuai", "highest suitable instrument risk level"),
    ], ("stg.ref_risk_matrix",), _INT_REPLACE),

    # =====================================================================
    # edw: dimensi (sql/dw/40_dims.sql, sql/etl/20_dims.sql)
    # =====================================================================
    _t("edw.dim_date", "table", ("Satu tanggal kalender, 1 Des 2020 s.d. 31 Des 2027, plus baris -1 (Unknown).",
                                  "One calendar date, Dec 1, 2020 to Dec 31, 2027, plus row -1 (Unknown)."), [
        ("date_key", "kunci YYYYMMDD", "YYYYMMDD key"),
        ("full_date", "tanggal", "date"),
        ("year_month", "bulan YYYY-MM", "YYYY-MM month"),
        ("month_end_key", "kunci tanggal akhir bulan", "month-end date key"),
        ("is_trading_day", "hari bursa, ditandai dari tanggal harga IHSG", "trading day, flagged from IHSG price dates"),
    ], ("int.market_price_daily",), (
        "Tanggal diisi sekali (sql/dw/40_dims.sql); is_trading_day diperbarui task stg_to_int.",
        "Dates are filled once (sql/dw/40_dims.sql); is_trading_day is updated by the stg_to_int task.",
    )),
    _t("edw.dim_customer", "table", ("Satu versi nasabah untuk satu masa berlaku (SCD2).", "One customer version for one validity period (SCD2)."), [
        ("customer_sk", "surrogate key versi (kunci utama)", "version surrogate key (primary key)"),
        ("customer_id", "ID nasabah (kunci natural)", "customer ID (natural key)"),
        ("risk_profile", "profil risiko pada versi ini (SCD2)", "risk profile in this version (SCD2)"),
        ("income_band", "kelompok penghasilan (SCD2)", "income band (SCD2)"),
        ("kyc_status", "status KYC (SCD2)", "KYC status (SCD2)"),
        ("valid_from", "awal masa berlaku", "start of validity"),
        ("valid_to", "akhir masa berlaku", "end of validity"),
        ("is_current", "versi yang berlaku sekarang", "current version"),
    ], ("int.customers", "int.customer_profile_history"), _DIM),
    _t("edw.dim_instrument", "table", ("Satu versi instrumen untuk satu masa berlaku (SCD2).", "One instrument version for one validity period (SCD2)."), [
        ("instrument_sk", "surrogate key versi (kunci utama)", "version surrogate key (primary key)"),
        ("instrument_id", "ID instrumen (kunci natural)", "instrument ID (natural key)"),
        ("symbol", "kode instrumen", "instrument symbol"),
        ("risk_level", "tingkat risiko (SCD2)", "risk level (SCD2)"),
        ("is_lq45", "termasuk indeks LQ45 (SCD2)", "member of the LQ45 index (SCD2)"),
        ("board", "papan pencatatan (SCD2)", "listing board (SCD2)"),
        ("valid_from", "awal masa berlaku", "start of validity"),
        ("valid_to", "akhir masa berlaku", "end of validity"),
    ], ("int.instruments", "int.instrument_history"), _DIM),
    _t("edw.dim_channel", "table", ("Satu kanal transaksi, plus baris -1 (UNKNOWN).", "One transaction channel, plus row -1 (UNKNOWN)."), [
        ("channel_sk", "surrogate key (kunci utama)", "surrogate key (primary key)"),
        ("channel_code", "kode kanal", "channel code"),
        ("channel_group", "MOBILE, WEB, atau SYSTEM", "MOBILE, WEB, or SYSTEM"),
    ], ("int.channels",), _DIM),
    _t("edw.dim_promotion", "table", ("Satu promo, plus baris -1 (UNKNOWN) dan 0 (NONE, tanpa promo).",
                                       "One promotion, plus rows -1 (UNKNOWN) and 0 (NONE, no promotion)."), [
        ("promo_sk", "surrogate key (kunci utama)", "surrogate key (primary key)"),
        ("promo_code", "kode promo", "promotion code"),
        ("promo_type", "jenis promo", "promotion type"),
        ("fee_discount_pct", "potongan fee dalam persen", "fee discount in percent"),
    ], ("int.promotions",), _DIM),
    _t("edw.dim_order_profile", "table", ("Satu kombinasi sisi, tipe, status, ketidaksesuaian, dan override order (junk dimension).",
                                           "One combination of order side, type, status, mismatch, and override (junk dimension)."), [
        ("order_profile_sk", "surrogate key (kunci utama)", "surrogate key (primary key)"),
        ("side", "BUY atau SELL", "BUY or SELL"),
        ("order_type", "MARKET, LIMIT, atau AUTODEBIT", "MARKET, LIMIT, or AUTODEBIT"),
        ("status", "status order", "order status"),
        ("is_suitability_mismatch", "order beli di atas batas risiko profil", "buy order above the profile risk limit"),
        ("is_override", "nasabah memberi persetujuan override", "customer gave an override consent"),
    ], (), _DIM_STATIC),
    _t("edw.dim_cash_profile", "table", ("Satu kombinasi tipe mutasi, bank, dan status (junk dimension).",
                                          "One combination of movement type, bank, and status (junk dimension)."), [
        ("cash_profile_sk", "surrogate key (kunci utama)", "surrogate key (primary key)"),
        ("movement_type", "TOPUP atau WITHDRAW", "TOPUP or WITHDRAW"),
        ("bank_code", "kode bank", "bank code"),
        ("status", "SUCCESS atau FAILED", "SUCCESS or FAILED"),
    ], (), _DIM_STATIC),
    _t("edw.dim_currency", "table", ("Satu mata uang.", "One currency."), [
        ("currency_sk", "surrogate key (kunci utama)", "surrogate key (primary key)"),
        ("currency_code", "IDR atau USD", "IDR or USD"),
        ("currency_name", "nama mata uang", "currency name"),
    ], (), _DIM_STATIC),

    # =====================================================================
    # edw: fakta (sql/dw/50_facts.sql, sql/etl/30_facts.sql, 40_portfolio_month.sql)
    # =====================================================================
    _t("edw.fact_order", "table", ("Satu order; baris diperbarui saat order terpenuhi dan setelmen.",
                                    "One order; the row is updated when the order fills and settles."), [
        ("order_id", "ID order (degenerate dimension)", "order ID (degenerate dimension)"),
        ("created_date_key", "tanggal order dibuat", "order creation date"),
        ("filled_units", "unit terpenuhi", "filled units"),
        ("filled_amount_idr", "nilai terpenuhi", "filled value"),
        ("lag_fill_days", "hari dari order dibuat ke transaksi pertama", "days from order creation to the first trade"),
        ("lag_settle_days", "hari kalender dari order dibuat ke setelmen", "calendar days from order creation to settlement"),
        ("reject_reason", "alasan order ditolak", "order reject reason"),
    ], ("int.orders", "int.trades", "int.ref_risk_matrix", "edw.dim_customer", "edw.dim_instrument",
        "edw.dim_channel", "edw.dim_promotion", "edw.dim_order_profile"), _FACT),
    _t("edw.fact_trade", "table", ("Satu transaksi (eksekusi).", "One trade (execution)."), [
        ("trade_id", "ID transaksi", "trade ID"),
        ("units", "jumlah unit", "units"),
        ("gross_amount_idr", "nilai bruto", "gross value"),
        ("fee_broker_idr", "fee broker aktual", "actual broker fee"),
        ("fee_expected_idr", "fee seharusnya menurut tarif dan promo", "expected fee from the schedule and promotion"),
        ("fee_waived_idr", "fee yang dibebaskan promo", "fee waived by the promotion"),
        ("fee_variance_idr", "fee aktual dikurangi fee seharusnya", "actual fee minus expected fee"),
    ], ("int.trades", "int.orders", "int.promotions", "int.ref_fee_schedule", "edw.fact_order", "edw.dim_instrument"), _FACT),
    _t("edw.fact_portfolio_monthly", "table", ("Satu posisi satu nasabah pada satu instrumen di akhir bulan.",
                                                "One position of one customer in one instrument at month end."), [
        ("month_end_date_key", "akhir bulan", "month end"),
        ("units_end", "unit dimiliki di akhir bulan", "units held at month end"),
        ("avg_cost", "harga beli rata-rata kumulatif", "cumulative average purchase cost"),
        ("market_value_idr", "unit dikali harga penutupan terakhir", "units times the last closing price"),
        ("unrealized_pnl_idr", "untung atau rugi belum terealisasi", "unrealized profit or loss"),
        ("net_flow_idr", "nilai beli dikurangi nilai jual bulan itu", "buy value minus sell value in the month"),
    ], ("edw.fact_trade", "edw.dim_order_profile", "edw.dim_customer", "edw.dim_instrument", "int.market_price_daily"), (
        "Bulan yang tersentuh jendela run dihapus lalu dihitung ulang setiap run qb_daily, task portfolio_snapshot.",
        "Months touched by the run window are deleted and recomputed on every qb_daily run by the portfolio_snapshot task.",
    )),
    _t("edw.fact_cash_movement", "table", ("Satu mutasi dana nasabah.", "One customer cash movement."), [
        ("movement_id", "ID mutasi (kunci utama)", "movement ID (primary key)"),
        ("amount_idr", "nominal", "amount"),
        ("signed_amount_idr", "positif untuk top-up, negatif untuk penarikan, 0 bila gagal", "positive for top-ups, negative for withdrawals, 0 when failed"),
    ], ("int.cash_movements", "edw.dim_customer", "edw.dim_channel", "edw.dim_cash_profile"), _FACT),
    _t("edw.fact_market_price_daily", "table", ("Satu harga satu instrumen pada satu tanggal.", "One instrument price on one date."), [
        ("date_key", "tanggal", "date"),
        ("close", "harga penutupan atau NAB", "closing price or NAV"),
        ("return_1d", "perubahan adj_close terhadap baris harga sebelumnya", "change of adj_close from the previous price row"),
        ("is_price_estimated", "harga dibawa dari hari sebelumnya", "price carried forward from an earlier day"),
    ], ("int.market_price_daily", "edw.dim_instrument"), _FACT),
    _t("edw.fact_fx_daily", "table", ("Satu kurs satu mata uang pada satu tanggal.", "One exchange rate of one currency on one date."), [
        ("date_key", "tanggal", "date"),
        ("currency_sk", "mata uang", "currency"),
        ("idr_per_unit", "rupiah per satu unit mata uang", "rupiah per one currency unit"),
        ("is_rate_carried", "kurs dibawa dari hari sebelumnya", "rate carried forward from an earlier day"),
    ], ("int.fx_daily", "edw.dim_currency"), _FACT),

    # =====================================================================
    # mart (sql/dw/60_marts.sql, 72, 74, 75)
    # =====================================================================
    _t("mart.executive_monthly", "mview", ("Satu akhir bulan untuk seluruh perusahaan.", "One month end for the whole company."), [
        ("month_end_date_key", "akhir bulan", "month end"),
        ("aum_idr", "jumlah nilai pasar semua posisi", "total market value of all positions"),
        ("aum_usd", "AUM dibagi kurs terakhir bulan itu", "AUM divided by the last rate of the month"),
        ("usd_idr", "kurs terakhir pada bulan itu", "last exchange rate of the month"),
        ("investors", "nasabah dengan posisi bernilai di atas 0", "customers with a position value above 0"),
        ("active_customers", "nasabah dengan minimal satu order", "customers with at least one order"),
        ("registered_customers", "pendaftaran kumulatif", "cumulative registrations"),
        ("net_cash_flow_idr", "top-up dikurangi penarikan", "top-ups minus withdrawals"),
        ("fee_revenue_idr", "jumlah fee broker aktual", "sum of actual broker fees"),
    ], ("edw.fact_portfolio_monthly", "edw.fact_fx_daily", "edw.fact_order", "edw.fact_cash_movement", "edw.fact_trade",
        "edw.dim_customer", "edw.dim_currency", "edw.dim_date"), _MV),
    _t("mart.brokerage_daily", "mview", ("Satu kombinasi tanggal, kelas aset, grup kanal, sisi, dan alasan tolak.",
                                          "One combination of date, asset class, channel group, side, and reject reason."), [
        ("full_date", "tanggal order dibuat", "order creation date"),
        ("orders", "jumlah order", "number of orders"),
        ("filled_orders", "order berstatus FILLED atau PARTIAL", "orders with FILLED or PARTIAL status"),
        ("rejected_orders", "order berstatus REJECTED", "orders with REJECTED status"),
        ("canceled_orders", "order berstatus CANCELED", "orders with CANCELED status"),
        ("filled_value_idr", "nilai terpenuhi", "filled value"),
        ("avg_lag_settle_days", "rata-rata hari dari order dibuat ke setelmen", "average days from order creation to settlement"),
    ], ("edw.fact_order", "edw.dim_date", "edw.dim_instrument", "edw.dim_channel", "edw.dim_order_profile"), _MV),
    _t("mart.trade_cube_daily", "mview", ("Satu kombinasi tanggal, instrumen, grup kanal, profil risiko, dan sisi.",
                                           "One combination of date, instrument, channel group, risk profile, and side."), [
        ("full_date", "tanggal transaksi", "trade date"),
        ("symbol", "kode instrumen", "instrument symbol"),
        ("sector", "sektor saham atau jenis reksa dana", "stock sector or fund type"),
        ("trades", "jumlah transaksi", "number of trades"),
        ("units", "jumlah unit", "units"),
        ("gross_value_idr", "nilai bruto", "gross value"),
        ("fee_idr", "fee broker aktual", "actual broker fee"),
    ], ("edw.fact_trade", "edw.dim_date", "edw.dim_instrument", "edw.dim_channel", "edw.dim_customer",
        "edw.dim_order_profile"), _MV),
    _t("mart.market_daily", "mview", ("Satu tanggal yang punya harga IHSG, order, atau mutasi kas.",
                                       "One date that has an IHSG price, orders, or cash movements."), [
        ("full_date", "tanggal", "date"),
        ("ihsg_close", "penutupan IHSG", "IHSG close"),
        ("ihsg_return", "perubahan harian IHSG", "IHSG daily change"),
        ("orders", "jumlah order", "number of orders"),
        ("sell_orders", "jumlah order jual", "number of sell orders"),
        ("sell_ratio", "order jual dibagi seluruh order", "sell orders divided by all orders"),
        ("net_cash_flow_idr", "top-up dikurangi penarikan", "top-ups minus withdrawals"),
        ("is_panic_day", "IHSG turun 3% atau lebih", "IHSG fell by 3% or more"),
    ], ("edw.fact_market_price_daily", "edw.fact_order", "edw.fact_cash_movement", "edw.dim_date", "edw.dim_instrument",
        "edw.dim_order_profile"), _MV),
    _t("mart.portfolio_performance", "mview", ("Satu profil risiko pada satu akhir bulan.", "One risk profile at one month end."), [
        ("month_end_date_key", "akhir bulan", "month end"),
        ("risk_profile", "profil risiko yang berlaku di akhir bulan", "risk profile valid at month end"),
        ("customers", "jumlah nasabah yang dinilai", "number of evaluated customers"),
        ("return_m_median", "median imbal hasil bulanan", "median monthly return"),
        ("share_positive", "porsi nasabah berimbal hasil di atas 0", "share of customers with a return above 0"),
        ("sharpe_12m_median", "median rasio Sharpe 12 bulan", "median 12-month Sharpe ratio"),
        ("drawdown_median", "median drawdown dari puncak 12 bulan", "median drawdown from the 12-month peak"),
        ("ihsg_return_m", "imbal hasil bulanan IHSG", "IHSG monthly return"),
    ], ("mart.portfolio_performance_customer", "edw.dim_customer", "edw.fact_market_price_daily", "edw.dim_instrument",
        "edw.dim_date"), _MV),
    _t("mart.portfolio_performance_customer", "mview", ("Satu nasabah pada satu akhir bulan.", "One customer at one month end."), [
        ("month_end_date_key", "akhir bulan", "month end"),
        ("customer_id", "ID nasabah", "customer ID"),
        ("mv_begin", "nilai portofolio akhir bulan sebelumnya", "portfolio value at the previous month end"),
        ("mv_end", "nilai portofolio akhir bulan", "portfolio value at month end"),
        ("return_m", "imbal hasil bulanan (Modified Dietz)", "monthly return (Modified Dietz)"),
        ("sharpe_12m", "rasio Sharpe 12 bulan", "12-month Sharpe ratio"),
        ("drawdown_from_12m_peak", "penurunan dari puncak 12 bulan", "decline from the 12-month peak"),
    ], ("edw.fact_portfolio_monthly", "int.ref_bi_rate"), _MV),
    _t("mart.risk_concentration", "mview", ("Satu instrumen pada satu akhir bulan.", "One instrument at one month end."), [
        ("month_end_date_key", "akhir bulan", "month end"),
        ("symbol", "kode instrumen", "instrument symbol"),
        ("market_value_idr", "nilai pasar posisi semua nasabah", "market value of all customer positions"),
        ("share_of_aum", "nilai pasar dibagi AUM bulan itu", "market value divided by the month AUM"),
        ("holders", "jumlah nasabah pemegang", "number of holding customers"),
        ("rank_in_month", "peringkat nilai pasar pada bulan itu", "market value rank in the month"),
        ("vol_annualized", "simpangan baku imbal hasil harian bulan itu dikali √252", "standard deviation of the month daily returns times √252"),
    ], ("edw.fact_portfolio_monthly", "edw.fact_market_price_daily", "edw.dim_instrument", "edw.dim_date"), _MV),
    _t("mart.customer_concentration", "mview", ("Satu profil risiko pada satu akhir bulan.", "One risk profile at one month end."), [
        ("month_end_date_key", "akhir bulan", "month end"),
        ("risk_profile", "profil risiko", "risk profile"),
        ("customers", "nasabah dengan posisi bernilai di atas 0", "customers with a position value above 0"),
        ("customers_over_50pct", "nasabah dengan satu instrumen di atas 50% portofolio", "customers with one instrument above 50% of the portfolio"),
    ], ("edw.fact_portfolio_monthly", "edw.dim_customer"), _MV),
    _t("mart.suitability_mismatch", "mview", ("Satu kombinasi bulan, profil risiko, kelas aset, dan tingkat risiko instrumen (order beli saja).",
                                               "One combination of month, risk profile, asset class, and instrument risk level (buy orders only)."), [
        ("year_month", "bulan", "month"),
        ("buy_orders", "jumlah order beli", "number of buy orders"),
        ("mismatch_orders", "order beli di atas batas risiko profil", "buy orders above the profile risk limit"),
        ("mismatch_with_override", "order tidak sesuai dengan persetujuan override", "mismatched orders with an override consent"),
        ("mismatch_value_idr", "nilai terpenuhi order tidak sesuai", "filled value of mismatched orders"),
    ], ("edw.fact_order", "edw.dim_date", "edw.dim_customer", "edw.dim_instrument", "edw.dim_order_profile"), _MV),
    _t("mart.compliance_alerts", "table", ("Satu alert untuk satu nasabah menurut satu aturan.", "One alert for one customer under one rule."), [
        ("alert_id", "ID alert (kunci utama)", "alert ID (primary key)"),
        ("rule_code", "kode aturan", "rule code"),
        ("sensitivity", "AML atau NORMAL, dipakai Row Level Security", "AML or NORMAL, used by Row Level Security"),
        ("customer_id", "ID nasabah", "customer ID"),
        ("alert_date", "tanggal alert", "alert date"),
        ("amount_idr", "nominal terkait", "related amount"),
    ], ("edw.fact_cash_movement", "edw.fact_order", "edw.fact_trade", "edw.dim_customer", "edw.dim_cash_profile",
        "edw.dim_order_profile", "edw.dim_date"), (
        "Dibangun ulang (TRUNCATE + INSERT) setiap run qb_daily, task refresh_marts. Baris yang terbaca disaring Row Level Security.",
        "Rebuilt (TRUNCATE + INSERT) on every qb_daily run by the refresh_marts task. Readable rows are filtered by Row Level Security.",
    )),
    _t("mart.compliance_alert_summary", "mview", ("Satu aturan pada satu bulan.", "One rule in one month."), [
        ("year_month", "bulan", "month"),
        ("rule_code", "kode aturan", "rule code"),
        ("alerts", "jumlah alert", "number of alerts"),
        ("customers", "jumlah nasabah unik", "number of unique customers"),
    ], ("mart.compliance_alerts",), _MV),
    _t("mart.fee_revenue", "mview", ("Satu kombinasi bulan, kelas aset, sisi, grup kanal, dan kode promo.",
                                      "One combination of month, asset class, side, channel group, and promotion code."), [
        ("year_month", "bulan transaksi", "trade month"),
        ("trades", "jumlah transaksi", "number of trades"),
        ("gross_value_idr", "nilai bruto", "gross value"),
        ("fee_actual_idr", "fee broker aktual", "actual broker fee"),
        ("fee_expected_idr", "fee menurut jadwal tarif dan promo", "fee from the schedule and promotion"),
        ("fee_waived_idr", "fee yang dibebaskan promo", "fee waived by the promotion"),
        ("fee_variance_idr", "fee aktual dikurangi fee jadwal", "actual fee minus scheduled fee"),
        ("tax_idr", "pajak PPh", "withholding tax"),
    ], ("edw.fact_trade", "edw.dim_date", "edw.dim_instrument", "edw.dim_order_profile", "edw.dim_channel",
        "edw.dim_promotion"), _MV),
    _t("mart.promo_uplift", "mview", ("Satu bulan yang punya order.", "One month that has orders."), [
        ("year_month", "bulan", "month"),
        ("promo_codes", "promo yang berlaku pada bulan itu", "promotions valid in the month"),
        ("is_promo_month", "ada minimal satu promo", "has at least one promotion"),
        ("new_customers", "nasabah yang mendaftar", "customers who registered"),
        ("orders_per_active", "order dibagi nasabah aktif", "orders divided by active customers"),
        ("fee_waived_idr", "fee yang dibebaskan promo", "fee waived by promotions"),
    ], ("edw.dim_date", "edw.dim_customer", "edw.fact_order", "edw.fact_trade", "edw.dim_promotion"), _MV),
    _t("mart.churn_cohort", "mview", ("Satu kohort pendaftaran pada satu bulan aktivitas.", "One registration cohort in one activity month."), [
        ("cohort_month", "bulan pendaftaran", "registration month"),
        ("activity_month", "bulan aktivitas", "activity month"),
        ("months_since_signup", "selisih bulan", "month difference"),
        ("active_customers", "nasabah kohort dengan minimal satu order", "cohort customers with at least one order"),
        ("cohort_size", "jumlah nasabah kohort", "number of cohort customers"),
        ("retention_rate", "nasabah aktif dibagi ukuran kohort", "active customers divided by cohort size"),
    ], ("edw.fact_order", "edw.dim_customer", "edw.dim_date"), _MV),
    _t("mart.app_freshness", "view", ("Satu baris: kesegaran data DW.", "One row: the data freshness of the DW."), [
        ("last_success_at", "waktu selesai run SUCCESS terakhir", "finish time of the latest SUCCESS run"),
        ("data_until", "akhir jendela SUCCESS terakhir dikurangi 1 hari", "end of the latest SUCCESS window minus 1 day"),
    ], ("audit.etl_batch",), _VIEW),
    _t("mart.pipeline_volume", "view", ("Satu tabel fakta pada satu batch, 30 batch terakhir.", "One fact table in one batch, last 30 batches."), [
        ("batch_id", "ID batch", "batch ID"),
        ("fact_name", "nama tabel fakta", "fact table name"),
        ("row_count", "jumlah baris dengan batch_id itu", "number of rows with that batch_id"),
    ], ("audit.etl_batch", "edw.fact_order", "edw.fact_trade", "edw.fact_cash_movement", "edw.fact_portfolio_monthly"), _VIEW),
    _t("mart.etl_layer_counts", "view", ("Satu tabel DW dengan jumlah barisnya saat ini.", "One DW table with its current row count."), [
        ("layer", "lapisan: stg, int, edw, mart, atau audit", "layer: stg, int, edw, mart, or audit"),
        ("table_name", "nama tabel", "table name"),
        ("row_count", "hasil count(*)", "result of count(*)"),
    ], (), _VIEW),

    # =====================================================================
    # audit (sql/dw/10_audit.sql)
    # =====================================================================
    _t("audit.etl_batch", "table", ("Satu run ETL.", "One ETL run."), [
        ("batch_id", "ID batch (kunci utama)", "batch ID (primary key)"),
        ("run_id", "ID run Airflow", "Airflow run ID"),
        ("window_start", "awal jendela data", "data window start"),
        ("window_end", "akhir jendela data (tidak termasuk)", "data window end (exclusive)"),
        ("status", "RUNNING, SUCCESS, atau FAILED", "RUNNING, SUCCESS, or FAILED"),
        ("row_counts", "jumlah baris karantina per alasan (JSON)", "quarantined rows per reason (JSON)"),
    ], (), (
        "Dibuka task open_batch dan ditutup task close_batch pada setiap run qb_daily.",
        "Opened by the open_batch task and closed by the close_batch task on every qb_daily run.",
    )),
    _t("audit.dq_result", "table", ("Satu hasil cek kualitas data pada satu batch.", "One data quality check result in one batch."), [
        ("dq_id", "ID hasil (kunci utama)", "result ID (primary key)"),
        ("batch_id", "batch yang dicek", "checked batch"),
        ("check_name", "nama cek", "check name"),
        ("severity", "CRITICAL atau WARN", "CRITICAL or WARN"),
        ("failed_rows", "jumlah baris gagal", "number of failed rows"),
        ("passed", "lulus atau tidak", "passed or not"),
    ], (), (
        "Ditulis task dq_checks dan close_batch pada setiap run qb_daily.",
        "Written by the dq_checks and close_batch tasks on every qb_daily run.",
    )),
    _t("audit.dq_quarantine", "table", ("Satu baris sumber yang ditolak untuk satu alasan.", "One source row rejected for one reason."), [
        ("q_id", "ID karantina (kunci utama)", "quarantine ID (primary key)"),
        ("source_table", "tabel sumber", "source table"),
        ("natural_key", "kunci baris di sumber", "row key in the source"),
        ("reason", "kode alasan karantina", "quarantine reason code"),
        ("payload", "isi baris asli (JSON)", "original row content (JSON)"),
    ], ("stg.orders", "stg.trades", "stg.cash_movements", "stg.prices", "stg.nav", "int.market_price_daily"), (
        "Ditambah task stg_to_int pada setiap run qb_daily; kunci unik mencegah baris ganda saat run diulang.",
        "Appended by the stg_to_int task on every qb_daily run; a unique key prevents duplicates when a run is repeated.",
    )),
)

TABLE_CATALOG: dict[str, TableInfo] = {tbl.name: tbl for tbl in _TABLES}

# mart.etl_layer_counts menghitung isi lapisan ini (alert kepatuhan sengaja tidak dihitung, lihat 75_etl_overview.sql)
KIND_KEYS: dict[str, str] = {
    "table": "tableinfo.kind_table",
    "mview": "tableinfo.kind_mview",
    "view": "tableinfo.kind_view",
}

# Nama pendek yang aman dikenali tanpa skema (fact_*, dim_* hanya ada di edw)
_BARE_EDW = {tbl.short_name: tbl.name for tbl in _TABLES if tbl.schema == "edw"}
_NAME_RE = re.compile(r"(?<![\w./])(?:(ops|stg|int|edw|mart|audit)\.([a-z0-9_]+)|((?:fact|dim)_[a-z_]+))")


def resolve_table_name(name: str) -> str | None:
    """Nama katalog dari teks bebas: 'mart.x', 'x' (mart), 'audit.etl_batch.row_counts', 'fact_order'."""
    raw = str(name or "").strip().strip("`")
    if raw in TABLE_CATALOG:
        return raw
    parts = raw.split(".")
    if len(parts) >= 2 and ".".join(parts[:2]) in TABLE_CATALOG:
        return ".".join(parts[:2])
    if f"mart.{raw}" in TABLE_CATALOG:
        return f"mart.{raw}"
    return _BARE_EDW.get(raw)


def get_table_info(name: str) -> TableInfo:
    resolved = resolve_table_name(name)
    if resolved is None:
        raise KeyError(f"Tabel tidak ada di katalog: {name}")
    return TABLE_CATALOG[resolved]


def find_table_names(*texts: object) -> list[str]:
    """Nama tabel katalog yang disebut di dalam teks, urut kemunculan pertama, tanpa duplikat."""
    found: list[str] = []
    for text in texts:
        for m in _NAME_RE.finditer(str(text or "")):
            name = f"{m.group(1)}.{m.group(2)}" if m.group(1) else _BARE_EDW.get(m.group(3), "")
            if name in TABLE_CATALOG and name not in found:
                found.append(name)
    return found


def reader_roles(name: str) -> tuple[str, ...]:
    """Peran aplikasi yang punya hak baca.

    mart dan audit: pages_registry.ROLE_MARTS. edw: hanya r_compliance (GRANT di sql/dw/70_grants_rls.sql).
    ops, stg, int, dan audit.dq_quarantine: tidak ada peran aplikasi.
    """
    info = get_table_info(name)
    if info.schema == "mart":
        key = info.short_name
    elif info.schema == "audit":
        key = info.name
    elif info.schema == "edw":
        return ("r_compliance",)
    else:
        return ()
    return tuple(r for r in VALID_ROLES if key in ROLE_MARTS[r])


def tables_in_schema(schema: str) -> tuple[TableInfo, ...]:
    return tuple(tbl for tbl in _TABLES if tbl.schema == schema)
