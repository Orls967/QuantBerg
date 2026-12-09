"""Internasionalisasi (Indonesia & Inggris), terjemahan t(), serta format angka & tanggal."""
from __future__ import annotations

import math
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pandas as pd

SUPPORTED_LANGS: tuple[str, ...] = ("id", "en")
DEFAULT_LANG = "id"
LANG_LABELS: dict[str, str] = {"id": "Indonesia", "en": "English"}

MONTH_ABBR: dict[str, tuple[str, ...]] = {
    "id": ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"),
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
}

TRANSLATIONS: dict[str, dict[str, str]] = {
    "id": {
        # Identitas & Sidebar
        "app.brand": "QuantBerg",
        "app.subtitle": "Analitik Data Warehouse PT QuantBerg Kapital Indonesia",
        "sidebar.navigation": "Navigasi Halaman",
        "sidebar.language": "Bahasa",
        "sidebar.theme": "Tema Warna",
        "sidebar.user_label": "Pengguna Aktif",
        "sidebar.role_label": "Peran",
        "sidebar.logout": "Keluar",
        "lang.id": "Indonesia",
        "lang.en": "Inggris",
        "theme.light": "Terang (Light)",
        "theme.dark": "Gelap (Dark)",
        # Login & Otentikasi
        "auth.title": "Masuk ke Portal Analitik QuantBerg",
        "auth.caption": "Gunakan akun basis data sesuai peran Anda. Hak akses dan Row Level Security ditegakkan langsung oleh PostgreSQL.",
        "auth.username": "Nama Pengguna DB",
        "auth.password": "Kata Sandi",
        "auth.submit": "Masuk",
        "auth.error_generic": "Gagal masuk. Periksa kembali nama pengguna dan kata sandi, atau pastikan layanan Data Warehouse sedang aktif.",
        "auth.error_empty": "Nama pengguna dan kata sandi wajib diisi.",
        "auth.session_expired": "Sesi koneksi basis data telah berakhir. Silakan masuk kembali.",
        "auth.access_denied": "Peran Anda tidak memiliki izin untuk membuka halaman ini.",
        "auth.logout_dialog_title": "Keluar dari portal?",
        "auth.logout_dialog_body": "Sesi koneksi basis data Anda saat ini akan diakhiri dan Anda akan kembali ke halaman masuk.",
        "auth.logout_confirm": "Ya, keluar",
        "auth.logout_cancel": "Batal",
        # Peran
        "role.r_exec": "Eksekutif",
        "role.r_ops": "Operasional",
        "role.r_finance": "Keuangan",
        "role.r_marketing": "Pemasaran",
        "role.r_risk": "Risiko",
        "role.r_compliance": "Kepatuhan",
        # Judul 6 Halaman
        "page.overview": "Ringkasan",
        "page.portfolio": "Portofolio Nasabah",
        "page.compliance": "Kepatuhan",
        "page.fee": "Pendapatan Fee",
        "page.market": "Pasar",
        "page.data_quality": "Kualitas Data dan ETL",
        # Komponen Umum
        "common.period_filter": "Filter Periode",
        "common.start_date": "Dari Tanggal",
        "common.end_date": "Sampai Tanggal",
        "common.start_month": "Dari Bulan",
        "common.end_month": "Sampai Bulan",
        "common.search": "Cari pada tabel detail",
        "common.search_placeholder": "Ketik kata kunci atau ID...",
        "common.download_csv": "Unduh CSV",
        "common.detail_table": "Tabel Detail",
        "common.table_source": "Sumber Tabel Detail",
        "common.row_limit_note": "Menampilkan hingga {count} baris (batas maksimum 1.000 baris).",
        "common.row_count_summary": "Menampilkan {shown} dari {total} baris.",
        "common.row_count_capped": "Menampilkan {shown} dari {total} baris (terbaru).",
        "common.row_count_capped_top": "Menampilkan {shown} dari {total} baris (nilai terbesar).",
        "common.no_data": "Tidak ada data yang cocok dengan filter terpilih.",
        "common.db_error": "Data sedang tidak dapat dimuat dari Data Warehouse. Detail teknis telah dicatat ke log lokal.",
        "common.all": "Semua",
        "common.yes": "Ya",
        "common.no": "Tidak",
        # Halaman 1: Ringkasan
        "overview.subtitle": "Ringkasan kinerja bisnis bulanan dan aktivitas operasional order harian.",
        "overview.kpi_aum": "AUM Total Akhir Periode",
        "overview.kpi_active_customers": "Nasabah Aktif Terakhir",
        "overview.kpi_fee_revenue": "Total Pendapatan Fee",
        "overview.kpi_net_cash": "Total Arus Kas Bersih",
        "overview.kpi_total_orders": "Total Order",
        "overview.kpi_fill_rate": "Rasio Order Terpenuhi",
        "overview.kpi_filled_value": "Nilai Order Terpenuhi",
        "overview.kpi_settle_lag": "Rata-rata Hari Setelmen",
        "overview.kpi_days_unit": "{val} hari",
        "overview.kpi_registered_sub": "Terdaftar: {val}",
        "overview.chart_exec_trend": "Tren Bulanan AUM dan Pendapatan Fee",
        "overview.chart_exec_customers": "Perkembangan Investor dan Nasabah Aktif",
        "overview.chart_brok_trend": "Tren Bulanan Nilai dan Volume Order Terpenuhi",
        "overview.chart_brok_status": "Komposisi Status Order per Kanal",
        "overview.axis_aum_idr": "AUM / Nilai (IDR)",
        "overview.axis_filled_val_idr": "Nilai order terpenuhi (IDR)",
        "overview.axis_fee_idr": "Pendapatan Fee (IDR)",
        "overview.axis_customers": "Jumlah Nasabah",
        "overview.axis_orders": "Jumlah order",
        "overview.series_aum": "AUM (IDR)",
        "overview.series_fee": "Pendapatan Fee (IDR)",
        "overview.series_investors": "Investor Berposisi",
        "overview.series_active": "Nasabah Aktif",
        "overview.series_filled_val": "Nilai Terpenuhi (IDR)",
        "overview.series_filled": "Terpenuhi",
        "overview.series_rejected": "Ditolak",
        "overview.series_canceled": "Dibatalkan",
        "overview.source_exec": "Ringkasan Eksekutif Bulanan (executive_monthly)",
        "overview.source_brok": "Aktivitas Order Harian (brokerage_daily)",
        # Halaman 2: Portofolio Nasabah
        "portfolio.subtitle": "Evaluasi imbal hasil portofolio agregat, konsentrasi instrumen, dan eksposur risiko nasabah.",
        "portfolio.filter_risk_profile": "Profil Risiko",
        "portfolio.filter_asset_class": "Kelas Aset",
        "portfolio.kpi_customers": "Nasabah Dinilai (Akhir)",
        "portfolio.kpi_median_return": "Median Imbal Hasil Bulanan",
        "portfolio.kpi_median_sharpe": "Median Rasio Sharpe (12B)",
        "portfolio.kpi_positive_share": "Proporsi Portofolio Positif",
        "portfolio.kpi_total_aum": "Nilai Pasar 10 Instrumen Teratas",
        "portfolio.kpi_top_share": "Pangsa Instrumen Terbesar",
        "portfolio.kpi_over50_pct": "Nasabah Konsentrasi >50%",
        "portfolio.kpi_avg_vol": "Rata-rata Volatilitas Tahunan",
        "portfolio.chart_perf_vs_ihsg": "Median Imbal Hasil Portofolio vs IHSG per Bulan",
        "portfolio.chart_perf_quartiles": "Sebaran Kuartil Imbal Hasil (P25, Median, P75) per Profil Risiko",
        "portfolio.chart_top_instruments": "10 Instrumen Teratas berdasarkan Pangsa AUM (Bulan Terakhir)",
        "portfolio.chart_cust_conc": "Tren Persentase Nasabah dengan Konsentrasi >50% di Satu Instrumen",
        "portfolio.axis_return_pct": "Imbal Hasil (%)",
        "portfolio.axis_share_pct": "Pangsa AUM (%)",
        "portfolio.axis_customer_share_pct": "Porsi nasabah (%)",
        "portfolio.series_ihsg": "Imbal Hasil IHSG",
        "portfolio.series_p25": "Kuartil Bawah (P25)",
        "portfolio.series_median": "Median (P50)",
        "portfolio.series_p75": "Kuartil Atas (P75)",
        "portfolio.source_perf": "Kinerja Agregat (portfolio_performance)",
        "portfolio.source_risk_conc": "Konsentrasi Instrumen (risk_concentration)",
        "portfolio.source_cust_conc": "Konsentrasi Nasabah (customer_concentration)",
        "portfolio.source_cust_perf": "Kinerja per Nasabah (portfolio_performance_customer)",
        # Halaman 3: Kepatuhan
        "compliance.subtitle": "Pemantauan alert kepatuhan transaksi, ringkasan bulanan, dan ketidaksesuaian profil risiko.",
        "compliance.rls_notice_compliance": "Mode Kepatuhan Penuh: menampilkan seluruh alert termasuk sensitivitas AML.",
        "compliance.rls_notice_risk": "Mode Risiko (RLS Aktif): hanya menampilkan alert non-AML sesuai larangan tipping-off.",
        "compliance.filter_rules": "Jenis Aturan Alert",
        "compliance.rules_help": "Structuring: pemecahan transaksi di bawah ambang pelaporan; Pass-through: dana masuk segera ditarik kembali; Repeated mismatch: pembelian berulang melebihi profil risiko.",
        "compliance.rules_help_risk": "Repeated mismatch: pembelian instrumen berulang yang melebihi profil risiko nasabah.",
        "compliance.kpi_total_alerts": "Total Alert Terdeteksi",
        "compliance.kpi_affected_customers": "Nasabah Terdampak Unik",
        "compliance.kpi_alert_amount": "Total Nilai Alert",
        "compliance.kpi_mismatch_orders": "Order Beli Tidak Sesuai",
        "compliance.kpi_override_sub": "Override: {val}",
        "compliance.chart_monthly_alerts": "Ringkasan Alert Bulanan per Jenis Aturan",
        "compliance.chart_mismatch": "Order Beli Tidak Sesuai Profil Risiko & Override per Bulan",
        "compliance.axis_alerts": "Jumlah Alert",
        "compliance.axis_orders": "Jumlah Order",
        "compliance.series_mismatch": "Order Tidak Sesuai",
        "compliance.series_override": "Dengan Override",
        "compliance.source_alerts": "Daftar Alert Nasabah (compliance_alerts)",
        "compliance.source_summary": "Ringkasan Alert Bulanan per Jenis Aturan",
        "compliance.source_mismatch": "Ketidaksesuaian Produk (suitability_mismatch)",
        "compliance.no_recent_alerts_caption": "Alert terakhir: {last_date}. Tidak ada transaksi yang memenuhi aturan pada {empty_period} (lihat Tentang data).",
        "compliance.about_alerts_note": "Pola mencurigakan hanya ada di data riwayat; simulasi harian sejak 1 Okt 2026 tidak memunculkan pola yang memenuhi aturan.",
        # Halaman 4: Pendapatan Fee
        "fee.subtitle": "Analisis pendapatan komisi broker, diskon promosi, varians tarif, dan retensi kohort nasabah.",
        "fee.kpi_fee_actual": "Total Fee Aktual",
        "fee.kpi_fee_waived": "Total Fee Dibebaskan Promo",
        "fee.kpi_fee_variance": "Total Varians Fee",
        "fee.kpi_variance_trades": "Transaksi Bervarians",
        "fee.kpi_new_customers": "Total Nasabah Baru",
        "fee.kpi_orders_per_active": "Rata-rata Order / Aktif",
        "fee.kpi_promo_months": "Jumlah Bulan Promo",
        "fee.kpi_retention_m3": "Rata-rata Retensi Bulan ke-3",
        "fee.chart_fee_trend": "Tren Bulanan Fee Aktual, Fee Jadwal, dan Diskon Promo",
        "fee.chart_fee_channel": "Pendapatan Fee Aktual per Kanal dan Kelas Aset",
        "fee.chart_promo_uplift": "Jumlah Order per Bulan (Bulan Promo vs Normal)",
        "fee.chart_cohort_curve": "Kurva Rata-rata Retensi Nasabah berdasarkan Bulan Sejak Daftar",
        "fee.axis_idr": "Nilai (IDR)",
        "fee.axis_months_since": "Bulan Sejak Pendaftaran",
        "fee.axis_retention_pct": "Tingkat Retensi (%)",
        "fee.series_actual": "Fee Aktual",
        "fee.series_expected": "Fee Jadwal",
        "fee.series_waived": "Diskon Promo",
        "fee.series_promo_month": "Bulan Promo",
        "fee.series_normal_month": "Bulan Normal",
        "fee.source_fee": "Pendapatan & Varians Fee (fee_revenue)",
        "fee.source_promo": "Dampak Promosi Bulanan (promo_uplift)",
        "fee.source_cohort": "Retensi Kohort Nasabah (churn_cohort)",
        # Halaman 5: Pasar
        "market.subtitle": "Dinamika harian IHSG, perilaku jual nasabah saat gejolak pasar, dan kubus transaksi.",
        "market.filter_panic_only": "Hanya tampilkan hari Panic Sell (IHSG <= -3%)",
        "market.filter_trading_days_only": "Hanya hari bursa",
        "market.kpi_ihsg_close": "Penutupan IHSG Terakhir",
        "market.kpi_panic_days": "Hari Panic Sell",
        "market.kpi_avg_sell_ratio": "Rata-rata Rasio Order Jual",
        "market.kpi_net_cash": "Total Arus Kas Bersih",
        "market.chart_ihsg_sell": "Pergerakan Penutupan IHSG dan Hari Panic Sell",
        "market.chart_sector_cube": "Nilai Transaksi Bruto per Sektor dan Sisi Transaksi",
        "market.chart_panic_compare": "Perbandingan Rasio Jual pada Hari Panic Sell vs Hari Normal",
        "market.axis_ihsg": "Indeks IHSG",
        "market.axis_gross_idr": "Nilai Transaksi Bruto (IDR)",
        "market.axis_sell_ratio": "Rasio Order Jual (%)",
        "market.series_ihsg_close": "Penutupan IHSG",
        "market.series_panic_day": "Hari Panic Sell",
        "market.series_normal_day": "Hari Normal",
        "market.source_market_daily": "Pasar & Perilaku Harian (market_daily)",
        "market.source_trade_cube": "Ringkasan Instrumen Kubus Transaksi (trade_cube_daily)",
        # Halaman 6: Kualitas Data dan ETL
        "dq.subtitle": "Pemantauan eksekusi batch ETL Airflow dan hasil pengecekan kualitas data (CRITICAL / WARN).",
        "dq.filter_severity": "Tingkat Keparahan DQ",
        "dq.filter_status": "Status Batch ETL",
        "dq.severity_help": "CRITICAL: pelanggaran keras yang menghentikan batch ETL; WARN: peringatan anomali yang dicatat tanpa menghentikan batch.",
        "dq.severity_caption": "Keparahan: CRITICAL = pelanggaran keras penghenti batch; WARN = peringatan pemantauan.",
        "dq.kpi_total_batches": "Total Batch ETL",
        "dq.kpi_batch_success_rate": "Rasio Batch Sukses",
        "dq.kpi_dq_pass_rate": "Rasio Lulus Cek DQ",
        "dq.kpi_critical_failures": "Kegagalan DQ Kritis",
        "dq.chart_batch_duration": "Durasi Batch ETL Selesai per Status",
        "dq.chart_dq_checks": "Ringkasan Baris Gagal per Aturan Cek Kualitas Data",
        "dq.axis_duration_sec": "Durasi (Detik)",
        "dq.axis_failed_rows": "Total Baris Gagal",
        "dq.source_batches": "Riwayat Batch ETL (audit.etl_batch)",
        "dq.source_results": "Hasil Pengecekan DQ (audit.dq_result)",
        "dq.axis_duration": "Durasi ({unit})",
        "dq.running_title": "{n} batch belum selesai (sedang berjalan atau macet), tidak dihitung di grafik durasi:",
        "dq.running_item": "Batch {batch_id} ({dag_id}), mulai {started}, berjalan {age}",
        "dq.running_stuck": "kemungkinan macet",
        "dq.axis_clipped_note": "Sumbu Y dibatasi sekitar persentil 95 agar batch normal terbaca; {n} batch yang lebih lama diberi label durasinya.",
        "dq.log_scale": "Skala logaritmik",
        "dq.range_note": "Filter tanggal memakai tanggal eksekusi batch. Bawaan mencakup seluruh {n} batch: dijalankan {run_min} s.d. {run_max}, memproses jendela data {win_min} s.d. {win_max}.",
        "unit.sec": "detik",
        "unit.min": "menit",
        "dur.d": "hari", "dur.h": "jam", "dur.m": "mnt", "dur.s": "dtk",
        "channel.MOBILE": "Mobile",
        "channel.WEB": "Web",
        "channel.SYSTEM": "Sistem (otomatis)",
        "channel.UNKNOWN": "Tidak diketahui",
        "channel.unknown_note": "Kanal \"Tidak diketahui\": {orders} order ({share}) dari fakta order yang kanalnya tidak tercatat di sumber (baris unknown dim_channel).",
        "col.running_age_sec": "Lama Berjalan (Detik)",
        # Label Kolom Tabel (snake_case -> Tampilan ID)
        "col.month_end_date_key": "Akhir Bulan",
        "col.date_key": "Kunci Tanggal",
        "col.full_date": "Tanggal",
        "col.year_month": "Bulan",
        "col.cohort_month": "Bulan Kohort",
        "col.activity_month": "Bulan Aktivitas",
        "col.months_since_signup": "Bulan Sejak Daftar",
        "col.aum_idr": "AUM (IDR)",
        "col.aum_usd": "AUM (USD)",
        "col.usd_idr": "Kurs USD/IDR",
        "col.investors": "Investor",
        "col.active_customers": "Nasabah Aktif",
        "col.registered_customers": "Nasabah Terdaftar",
        "col.new_customers": "Nasabah Baru",
        "col.net_cash_flow_idr": "Arus Kas Bersih (IDR)",
        "col.fee_revenue_idr": "Pendapatan Fee (IDR)",
        "col.asset_class": "Kelas Aset",
        "col.channel_group": "Grup Kanal",
        "col.side": "Sisi",
        "col.reject_reason": "Alasan Tolak",
        "col.orders": "Order",
        "col.filled_orders": "Order Terpenuhi",
        "col.rejected_orders": "Order Ditolak",
        "col.canceled_orders": "Order Batal",
        "col.filled_value_idr": "Nilai Terpenuhi (IDR)",
        "col.avg_lag_settle_days": "Rata-rata Hari Setelmen",
        "col.risk_profile": "Profil Risiko",
        "col.customers": "Jumlah Nasabah",
        "col.customers_over_50pct": "Nasabah >50%",
        "col.share_over_50pct": "Porsi >50%",
        "col.return_m_p25": "Imbal Hasil P25",
        "col.return_m_median": "Median Imbal Hasil",
        "col.return_m_p75": "Imbal Hasil P75",
        "col.share_positive": "Porsi Positif",
        "col.sharpe_12m_median": "Median Sharpe 12B",
        "col.drawdown_median": "Median Drawdown",
        "col.ihsg_return_m": "Imbal Hasil IHSG",
        "col.customer_id": "ID Nasabah",
        "col.mv_begin": "Nilai Awal (IDR)",
        "col.mv_end": "Nilai Akhir (IDR)",
        "col.net_flow_idr": "Arus Bersih (IDR)",
        "col.return_m": "Imbal Hasil Bulanan",
        "col.return_12m": "Imbal Hasil 12B",
        "col.sharpe_12m": "Sharpe 12B",
        "col.vol_12m_annualized": "Volatilitas 12B",
        "col.drawdown_from_12m_peak": "Drawdown dari Puncak 12B",
        "col.symbol": "Simbol",
        "col.sector": "Sektor / Jenis",
        "col.market_value_idr": "Nilai Pasar (IDR)",
        "col.share_of_aum": "Pangsa AUM",
        "col.holders": "Pemegang",
        "col.rank_in_month": "Peringkat Bulan",
        "col.vol_annualized": "Volatilitas Tahunan",
        "col.alert_id": "ID Alert",
        "col.rule_code": "Kode Aturan",
        "col.sensitivity": "Sensitivitas",
        "col.alert_date": "Tanggal Alert",
        "col.amount_idr": "Nominal (IDR)",
        "col.detail": "Rincian",
        "col.refreshed_at": "Diperbarui Pada",
        "col.alerts": "Jumlah Alert",
        "col.instrument_risk_level": "Tingkat Risiko Instrumen",
        "col.buy_orders": "Order Beli",
        "col.mismatch_orders": "Order Tidak Sesuai",
        "col.mismatch_with_override": "Tidak Sesuai + Override",
        "col.mismatch_value_idr": "Nilai Tidak Sesuai (IDR)",
        "col.promo_code": "Kode Promo",
        "col.promo_codes": "Daftar Kode Promo",
        "col.is_promo_month": "Bulan Promo",
        "col.orders_per_active": "Order per Aktif",
        "col.trades": "Transaksi",
        "col.units": "Unit",
        "col.gross_value_idr": "Nilai Bruto (IDR)",
        "col.fee_idr": "Fee Broker (IDR)",
        "col.fee_actual_idr": "Fee Aktual (IDR)",
        "col.fee_expected_idr": "Fee Jadwal (IDR)",
        "col.fee_waived_idr": "Fee Promo (IDR)",
        "col.fee_variance_idr": "Varians Fee (IDR)",
        "col.trades_with_variance": "Transaksi Bervarians",
        "col.tax_idr": "Pajak PPh (IDR)",
        "col.cohort_size": "Ukuran Kohort",
        "col.retention_rate": "Tingkat Retensi",
        "col.ihsg_close": "Penutupan IHSG",
        "col.ihsg_return": "Perubahan IHSG Harian",
        "col.sell_orders": "Order Jual",
        "col.sell_ratio": "Rasio Jual",
        "col.is_panic_day": "Hari Panic Sell",
        "col.batch_id": "ID Batch",
        "col.dag_id": "ID DAG",
        "col.run_id": "ID Eksekusi",
        "col.window_start": "Awal Jendela",
        "col.window_end": "Akhir Jendela",
        "col.started_at": "Mulai Pada",
        "col.finished_at": "Selesai Pada",
        "col.duration_sec": "Durasi (Detik)",
        "col.status": "Status",
        "col.dq_id": "ID Cek DQ",
        "col.check_name": "Nama Cek",
        "col.table_name": "Nama Tabel",
        "col.severity": "Keparahan",
        "col.failed_rows": "Baris Gagal",
        "col.passed": "Lulus",
        "col.checked_at": "Diperiksa Pada",
        # Tambahan UI Hidup (B3, B4, B5, B6, B7, B8, A4, A5)
        "sidebar.preferences": "Preferensi Tampilan",
        "greeting.morning": "Selamat pagi, {user}",
        "greeting.afternoon": "Selamat siang, {user}",
        "greeting.evening": "Selamat sore, {user}",
        "greeting.night": "Selamat malam, {user}",
        "freshness.updated": "Data s.d. {date}",
        "freshness.updated_age": "Data s.d. {date} ({days} hari lalu)",
        "freshness.delayed": "Data s.d. {date} · Terlambat {days} hari",
        "freshness.refreshed_sub": "diperbarui {ts}",
        "freshness.page_data_until": "Data halaman ini sampai {date}",
        "common.ongoing": "berjalan",
        "kpi.vs_period": "vs {period}",
        "common.quick_range": "Periode Cepat",
        "chip.1M": "1B",
        "chip.6M": "6B",
        "chip.1Y": "1T",
        "chip.ALL": "Semua",
        "tab.detail_table": "Tabel detail",
        "tab.downloads": "Unduhan",
        "tab.about_data": "Tentang data",
        "table.prev_page": "Sebelumnya",
        "table.next_page": "Berikutnya",
        "table.page_indicator": "Halaman {page} dari {pages}",
        "table.page_range": "(Halaman {page}/{pages}, baris {start}–{end})",
        "common.kpi_info_short": "Definisi",
        "common.data_source_label": "Sumber mart",
        "common.filter_chip": "Filter: {val} ✕",
        "common.chart_click_hint": "Klik batang atau titik pada grafik untuk memfilter tabel detail.",
        "delta.none_in": "tidak ada di {period}",
        "delta.new_in": "baru di {period}",
        "common.chart_filter_not_applicable": "Filter dari grafik tidak berlaku untuk sumber tabel ini.",
        "market.sector_filter_cube_only": "Filter sektor hanya berlaku pada sumber tabel Kubus Transaksi.",
        "toast.csv_downloaded": "Berkas CSV lengkap berhasil disiapkan.",
        "toast.filter_applied": "Filter diterapkan: {label}",
        "toast.filter_cleared": "Filter grafik dihapus.",
        "toast.lang_changed": "Bahasa diubah ke {label}.",
        "toast.theme_changed": "Tema diubah ke {label}.",
        "about.title": "Tentang Sumber Data & Definisi KPI",
        "about.marts_label": "Objek Mart / Audit",
        "about.window_label": "Jendela Data Aktif",
        "about.access_label": "Hak Akses Peran",
        "about.notes_label": "Catatan Data",
        "about.kpi_defs_label": "Definisi KPI",
        "about.access_standard": "Hanya membaca mart agregat sesuai peran PostgreSQL dalam sesi read-only.",
        "about.access_compliance": "Akses penuh kepatuhan termasuk alert sensitivitas AML dan kinerja per nasabah (tanpa PII).",
        "about.access_risk": "Row Level Security aktif: alert AML disembunyikan sesuai larangan tipping-off.",
        "about.access_ops_audit": "Khusus peran Operasional: membaca log batch ETL dan hasil pengecekan kualitas data.",
        "downloads.title": "Ekspor Data Lengkap (CSV)",
        "downloads.rows_label": "Cakupan Ekspor",
        "downloads.rows_value": "{count} baris hasil aktif (dari {total} baris cocok di DW, seluruh halaman).",
        "downloads.cta": "Unduh Seluruh Hasil (CSV)",
        "market.axis_gross_short": "Nilai Bruto (IDR)",
        "kpi.action_highlight_on": "Hapus sorotan",
        "kpi.action_focus_orders": "Sorot order",
        "kpi.action_focus_fee": "Sorot fee",
        "kpi.action_focus_panic": "Filter Panic Sell",
        "kpi.action_focus_alerts": "Sorot alert",
        "kpi.action_focus_critical": "Filter CRITICAL",
        "kpi.action_focus_promo": "Sorot bulan promo",
        "kpi.action_focus_conc": "Sorot >50%",
        # Definisi KPI untuk Popover (ⓘ) & Tentang Data
        "kpi_def.ov_aum": "AUM total: nilai pasar SELURUH posisi nasabah (semua saham + reksa dana) pada akhir bulan terakhir periode terpilih (mart.executive_monthly). Saldo kas tidak termasuk. Berbeda dengan KPI Portofolio yang hanya menjumlah 10 instrumen teratas.",
        "kpi_def.ov_active": "Jumlah nasabah unik yang memiliki transaksi atau posisi aktif pada bulan terakhir.",
        "kpi_def.ov_fee": "Akumulasi pendapatan komisi broker aktual sepanjang rentang periode terpilih.",
        "kpi_def.ov_net_cash": "Total arus kas bersih (setoran dikurangi penarikan) selama periode terpilih.",
        "kpi_def.ov_orders": "Jumlah keseluruhan order yang masuk melalui seluruh kanal pada periode terpilih.",
        "kpi_def.ov_fill_rate": "Persentase order yang berhasil terpenuhi (filled) terhadap total order masuk.",
        "kpi_def.ov_filled_val": "Total nilai transaksi dalam IDR dari order yang berhasil terpenuhi.",
        "kpi_def.ov_settle_lag": "Rata-rata selisih hari kerja dari eksekusi transaksi hingga penyelesaian (setelmen).",
        "kpi_def.pf_customers": "Jumlah nasabah yang dievaluasi imbal hasilnya pada akhir bulan terakhir.",
        "kpi_def.pf_med_ret": "Nilai tengah (median) imbal hasil bulanan portofolio nasabah pada periode terpilih.",
        "kpi_def.pf_sharpe": "Nilai tengah rasio Sharpe 12 bulan untuk mengukur imbal hasil terhadap volatilitas.",
        "kpi_def.pf_pos_share": "Rata-rata proporsi nasabah yang mencatat imbal hasil bulanan positif.",
        "kpi_def.pf_total_aum": "Jumlah nilai pasar 10 instrumen dengan nilai terbesar pada bulan terakhir periode, sesuai filter kelas aset (mart.risk_concentration). Ini hanya BAGIAN dari AUM total; AUM total (seluruh saham + reksa dana) ada di KPI Ringkasan.",
        "kpi_def.pf_top_share": "Persentase pangsa AUM yang ditempati satu instrumen terbesar pada bulan terakhir.",
        "kpi_def.pf_over50": "Persentase nasabah dengan konsentrasi kepemilikan melebihi 50% pada satu instrumen.",
        "kpi_def.pf_avg_vol": "Rata-rata volatilitas tahunan dari instrumen teratas pada bulan terakhir.",
        "kpi_def.comp_alerts": "Total alert kepatuhan yang terdeteksi sesuai peran (RLS) dan filter aturan aktif.",
        "kpi_def.comp_customers": "Jumlah nasabah unik (hanya ID) yang memicu minimal satu alert pada periode terpilih.",
        "kpi_def.comp_amount": "Akumulasi nominal transaksi terkait alert kepatuhan selama periode terpilih.",
        "kpi_def.comp_mismatch": "Total order beli instrumen berisiko lebih tinggi dari profil risiko nasabah.",
        "kpi_def.fee_actual": "Total pendapatan komisi broker aktual yang diterima setelah diskon promosi.",
        "kpi_def.fee_waived": "Total potongan komisi broker yang dibebaskan karena program promosi.",
        "kpi_def.fee_variance": "Selisih antara komisi aktual dengan komisi jadwal (expected) di luar promosi.",
        "kpi_def.fee_var_trades": "Jumlah transaksi yang memiliki varians tarif komisi.",
        "kpi_def.mkt_new_cust": "Total pendaftaran nasabah baru sepanjang periode terpilih.",
        "kpi_def.mkt_ord_active": "Rata-rata jumlah order per nasabah aktif per bulan.",
        "kpi_def.mkt_promo_months": "Jumlah bulan yang memiliki kampanye promosi aktif dalam rentang tanggal.",
        "kpi_def.mkt_ret_m3": "Rata-rata tingkat retensi kohort pada bulan ke-3 sejak pendaftaran.",
        "kpi_def.market_ihsg": "Nilai penutupan indeks IHSG pada hari bursa terakhir dalam periode terpilih.",
        "kpi_def.market_panic": "Jumlah hari bursa dengan penurunan harian IHSG <= -3% (Panic Sell).",
        "kpi_def.market_sell_ratio": "Rata-rata rasio order jual terhadap total order harian nasabah.",
        "kpi_def.market_net_cash": "Total arus kas bersih nasabah selama periode pasar terpilih.",
        "kpi_def.dq_batches": "Jumlah total eksekusi batch ETL Airflow yang tercatat pada rentang tanggal.",
        "kpi_def.dq_batch_rate": "Persentase batch ETL yang selesai dengan status SUCCESS.",
        "kpi_def.dq_pass_rate": "Persentase aturan pengecekan kualitas data yang lulus tanpa kegagalan.",
        "kpi_def.dq_crit_fail": "Jumlah pengecekan berkeparahan CRITICAL yang gagal dan menghentikan batch.",
    },
    "en": {
        # Brand & Sidebar
        "app.brand": "QuantBerg",
        "app.subtitle": "PT QuantBerg Kapital Indonesia Data Warehouse Analytics",
        "sidebar.navigation": "Page Navigation",
        "sidebar.language": "Language",
        "sidebar.theme": "Color Theme",
        "sidebar.user_label": "Signed-in User",
        "sidebar.role_label": "Role",
        "sidebar.logout": "Sign Out",
        "lang.id": "Indonesian",
        "lang.en": "English",
        "theme.light": "Light",
        "theme.dark": "Dark",
        # Login & Authentication
        "auth.title": "Sign In to QuantBerg Analytics Portal",
        "auth.caption": "Sign in with your role-assigned database account. Permissions and Row Level Security are enforced directly by PostgreSQL.",
        "auth.username": "DB Username",
        "auth.password": "Password",
        "auth.submit": "Sign In",
        "auth.error_generic": "Sign-in failed. Please verify your username and password, or ensure the Data Warehouse service is running.",
        "auth.error_empty": "Username and password are required.",
        "auth.session_expired": "Your database session has ended. Please sign in again.",
        "auth.access_denied": "Your role does not have permission to view this page.",
        "auth.logout_dialog_title": "Sign out?",
        "auth.logout_dialog_body": "Your current database session will end and you will return to the sign-in page.",
        "auth.logout_confirm": "Yes, sign out",
        "auth.logout_cancel": "Cancel",
        # Roles
        "role.r_exec": "Executive",
        "role.r_ops": "Operations",
        "role.r_finance": "Finance",
        "role.r_marketing": "Marketing",
        "role.r_risk": "Risk",
        "role.r_compliance": "Compliance",
        # 6 Page Titles
        "page.overview": "Overview",
        "page.portfolio": "Customer Portfolio",
        "page.compliance": "Compliance",
        "page.fee": "Fee Revenue",
        "page.market": "Market",
        "page.data_quality": "Data Quality and ETL",
        # Common UI Controls
        "common.period_filter": "Period Filter",
        "common.start_date": "Start Date",
        "common.end_date": "End Date",
        "common.start_month": "Start Month",
        "common.end_month": "End Month",
        "common.search": "Search detail table",
        "common.search_placeholder": "Type keyword or ID...",
        "common.download_csv": "Download CSV",
        "common.detail_table": "Detail Table",
        "common.table_source": "Detail Table Source",
        "common.row_limit_note": "Showing up to {count} rows (maximum 1,000 rows).",
        "common.row_count_summary": "Showing {shown} of {total} rows.",
        "common.row_count_capped": "Showing {shown} of {total} rows (most recent).",
        "common.row_count_capped_top": "Showing {shown} of {total} rows (highest value).",
        "common.no_data": "No data matches the selected filters.",
        "common.db_error": "Unable to load data from the Data Warehouse right now. Technical details have been written to the local log.",
        "common.all": "All",
        "common.yes": "Yes",
        "common.no": "No",
        # Page 1: Overview
        "overview.subtitle": "Monthly executive business metrics and daily brokerage order operations.",
        "overview.kpi_aum": "Total Ending AUM",
        "overview.kpi_active_customers": "Latest Active Customers",
        "overview.kpi_fee_revenue": "Total Fee Revenue",
        "overview.kpi_net_cash": "Total Net Cash Flow",
        "overview.kpi_total_orders": "Total Orders",
        "overview.kpi_fill_rate": "Order Fill Rate",
        "overview.kpi_filled_value": "Filled Order Value",
        "overview.kpi_settle_lag": "Avg Settlement Lag",
        "overview.kpi_days_unit": "{val} days",
        "overview.kpi_registered_sub": "Registered: {val}",
        "overview.chart_exec_trend": "Monthly AUM and Fee Revenue Trend",
        "overview.chart_exec_customers": "Investors and Active Customers Trend",
        "overview.chart_brok_trend": "Monthly Filled Order Value and Volume Trend",
        "overview.chart_brok_status": "Order Status Breakdown by Channel",
        "overview.axis_aum_idr": "AUM / Value (IDR)",
        "overview.axis_filled_val_idr": "Filled order value (IDR)",
        "overview.axis_fee_idr": "Fee Revenue (IDR)",
        "overview.axis_customers": "Customers",
        "overview.axis_orders": "Order count",
        "overview.series_aum": "AUM (IDR)",
        "overview.series_fee": "Fee Revenue (IDR)",
        "overview.series_investors": "Holding Investors",
        "overview.series_active": "Active Customers",
        "overview.series_filled_val": "Filled Value (IDR)",
        "overview.series_filled": "Filled",
        "overview.series_rejected": "Rejected",
        "overview.series_canceled": "Canceled",
        "overview.source_exec": "Monthly Executive Summary (executive_monthly)",
        "overview.source_brok": "Daily Brokerage Activity (brokerage_daily)",
        # Page 2: Customer Portfolio
        "portfolio.subtitle": "Aggregate portfolio return benchmarks, instrument concentration, and customer risk exposure.",
        "portfolio.filter_risk_profile": "Risk Profile",
        "portfolio.filter_asset_class": "Asset Class",
        "portfolio.kpi_customers": "Evaluated Customers (Latest)",
        "portfolio.kpi_median_return": "Median Monthly Return",
        "portfolio.kpi_median_sharpe": "Median 12M Sharpe Ratio",
        "portfolio.kpi_positive_share": "Positive Return Share",
        "portfolio.kpi_total_aum": "Market Value of Top 10 Instruments",
        "portfolio.kpi_top_share": "Top Instrument Share",
        "portfolio.kpi_over50_pct": "Customers >50% Single Asset",
        "portfolio.kpi_avg_vol": "Avg Annualized Volatility",
        "portfolio.chart_perf_vs_ihsg": "Median Portfolio Return vs IDX Composite (IHSG) by Month",
        "portfolio.chart_perf_quartiles": "Monthly Return Quartiles (P25, Median, P75) by Risk Profile",
        "portfolio.chart_top_instruments": "Top 10 Instruments by Share of AUM (Latest Month)",
        "portfolio.chart_cust_conc": "Share of Customers with >50% Concentration in One Instrument",
        "portfolio.axis_return_pct": "Return (%)",
        "portfolio.axis_share_pct": "Share of AUM (%)",
        "portfolio.axis_customer_share_pct": "Share of customers (%)",
        "portfolio.series_ihsg": "IHSG Return",
        "portfolio.series_p25": "Lower Quartile (P25)",
        "portfolio.series_median": "Median (P50)",
        "portfolio.series_p75": "Upper Quartile (P75)",
        "portfolio.source_perf": "Aggregate Performance (portfolio_performance)",
        "portfolio.source_risk_conc": "Instrument Concentration (risk_concentration)",
        "portfolio.source_cust_conc": "Customer Concentration (customer_concentration)",
        "portfolio.source_cust_perf": "Customer-Level Performance (portfolio_performance_customer)",
        # Page 3: Compliance
        "compliance.subtitle": "Transaction compliance alerts, monthly rule summaries, and product suitability mismatches.",
        "compliance.rls_notice_compliance": "Full Compliance Mode: displaying all alerts including AML-sensitive records.",
        "compliance.rls_notice_risk": "Risk Mode (RLS Active): displaying non-AML alerts only in accordance with anti-tipping-off rules.",
        "compliance.filter_rules": "Alert Rule Types",
        "compliance.rules_help": "Structuring: split transactions below reporting threshold; Pass-through: rapid pass-through deposit and withdrawal; Repeated mismatch: repeated buys exceeding risk profile.",
        "compliance.rules_help_risk": "Repeated mismatch: repeated instrument purchases exceeding the customer's risk profile.",
        "compliance.kpi_total_alerts": "Total Alerts Detected",
        "compliance.kpi_affected_customers": "Unique Affected Customers",
        "compliance.kpi_alert_amount": "Total Alert Amount",
        "compliance.kpi_mismatch_orders": "Suitability Mismatch Buys",
        "compliance.kpi_override_sub": "Overrides: {val}",
        "compliance.chart_monthly_alerts": "Monthly Alert Summary by Rule Type",
        "compliance.chart_mismatch": "Monthly Suitability Mismatch Buy Orders & Overrides",
        "compliance.axis_alerts": "Alerts",
        "compliance.axis_orders": "Orders",
        "compliance.series_mismatch": "Mismatch Orders",
        "compliance.series_override": "With Override",
        "compliance.source_alerts": "Customer Alerts (compliance_alerts)",
        "compliance.source_summary": "Monthly Alert Summary by Rule Type",
        "compliance.source_mismatch": "Suitability Mismatch (suitability_mismatch)",
        "compliance.no_recent_alerts_caption": "Latest alert: {last_date}. No transactions matched the rules in {empty_period} (see About Data).",
        "compliance.about_alerts_note": "Suspicious patterns exist only in historical data; daily simulations since Oct 01, 2026 have not produced patterns matching the alert rules.",
        # Page 4: Fee Revenue
        "fee.subtitle": "Brokerage fee realization, promotional waivers, schedule variances, and cohort retention.",
        "fee.kpi_fee_actual": "Total Actual Fee",
        "fee.kpi_fee_waived": "Total Promotional Fee Waived",
        "fee.kpi_fee_variance": "Total Fee Variance",
        "fee.kpi_variance_trades": "Trades with Variance",
        "fee.kpi_new_customers": "Total New Customers",
        "fee.kpi_orders_per_active": "Avg Orders / Active User",
        "fee.kpi_promo_months": "Promo Months Count",
        "fee.kpi_retention_m3": "Avg Month-3 Retention",
        "fee.chart_fee_trend": "Monthly Actual Fee, Scheduled Fee, and Promotional Waivers",
        "fee.chart_fee_channel": "Actual Fee Revenue by Channel and Asset Class",
        "fee.chart_promo_uplift": "Monthly Orders (Promo vs Regular Months)",
        "fee.chart_cohort_curve": "Average Customer Retention Curve by Months Since Signup",
        "fee.axis_idr": "Amount (IDR)",
        "fee.axis_months_since": "Months Since Signup",
        "fee.axis_retention_pct": "Retention Rate (%)",
        "fee.series_actual": "Actual Fee",
        "fee.series_expected": "Scheduled Fee",
        "fee.series_waived": "Promo Waived",
        "fee.series_promo_month": "Promo Month",
        "fee.series_normal_month": "Regular Month",
        "fee.source_fee": "Fee Revenue & Variance (fee_revenue)",
        "fee.source_promo": "Monthly Promo Uplift (promo_uplift)",
        "fee.source_cohort": "Customer Cohort Retention (churn_cohort)",
        # Page 5: Market
        "market.subtitle": "Daily IDX Composite (IHSG) dynamics, panic-selling behavior, and multidimensional trade cube.",
        "market.filter_panic_only": "Show Panic Sell days only (IHSG <= -3%)",
        "market.filter_trading_days_only": "Trading days only",
        "market.kpi_ihsg_close": "Latest IHSG Close",
        "market.kpi_panic_days": "Panic Sell Days",
        "market.kpi_avg_sell_ratio": "Average Sell Order Ratio",
        "market.kpi_net_cash": "Total Net Cash Flow",
        "market.chart_ihsg_sell": "IHSG Closing Level and Panic Sell Days",
        "market.chart_sector_cube": "Gross Trade Value by Sector and Side",
        "market.chart_panic_compare": "Sell Order Ratio on Panic Sell vs Normal Days",
        "market.axis_ihsg": "IHSG Index",
        "market.axis_gross_idr": "Gross Trade Value (IDR)",
        "market.axis_sell_ratio": "Sell Order Ratio (%)",
        "market.series_ihsg_close": "IHSG Close",
        "market.series_panic_day": "Panic Sell Day",
        "market.series_normal_day": "Normal Day",
        "market.source_market_daily": "Daily Market & Behavior (market_daily)",
        "market.source_trade_cube": "Trade Cube Instrument Summary (trade_cube_daily)",
        # Page 6: Data Quality and ETL
        "dq.subtitle": "Airflow ETL batch run history and data quality check outcomes (CRITICAL / WARN).",
        "dq.filter_severity": "DQ Severity",
        "dq.filter_status": "ETL Batch Status",
        "dq.severity_help": "CRITICAL: hard failure that halts the ETL batch; WARN: anomaly warning logged without halting the batch.",
        "dq.severity_caption": "Severity: CRITICAL = batch-halting hard failure; WARN = monitoring warning.",
        "dq.kpi_total_batches": "Total ETL Batches",
        "dq.kpi_batch_success_rate": "Batch Success Rate",
        "dq.kpi_dq_pass_rate": "DQ Check Pass Rate",
        "dq.kpi_critical_failures": "Critical DQ Failures",
        "dq.chart_batch_duration": "Finished ETL Batch Duration by Status",
        "dq.chart_dq_checks": "Failed Rows Summary by Data Quality Check Rule",
        "dq.axis_duration_sec": "Duration (Seconds)",
        "dq.axis_failed_rows": "Total Failed Rows",
        "dq.source_batches": "ETL Batch History (audit.etl_batch)",
        "dq.source_results": "DQ Check Results (audit.dq_result)",
        "dq.axis_duration": "Duration ({unit})",
        "dq.running_title": "{n} batch(es) not finished (running or stuck), excluded from the duration chart:",
        "dq.running_item": "Batch {batch_id} ({dag_id}), started {started}, running for {age}",
        "dq.running_stuck": "likely stuck",
        "dq.axis_clipped_note": "Y axis is capped near the 95th percentile so normal batches stay readable; {n} longer batch(es) are labelled with their duration.",
        "dq.log_scale": "Logarithmic scale",
        "dq.range_note": "Date filter uses batch run date. Default covers all {n} batches: run {run_min} to {run_max}, processing data windows {win_min} to {win_max}.",
        "unit.sec": "seconds",
        "unit.min": "minutes",
        "dur.d": "d", "dur.h": "h", "dur.m": "min", "dur.s": "s",
        "channel.MOBILE": "Mobile",
        "channel.WEB": "Web",
        "channel.SYSTEM": "System (automated)",
        "channel.UNKNOWN": "Unknown",
        "channel.unknown_note": "\"Unknown\" channel: {orders} orders ({share}) from order facts whose channel was not recorded at source (dim_channel unknown member).",
        "col.running_age_sec": "Running For (Sec)",
        # Table Column Labels (snake_case -> EN Display)
        "col.month_end_date_key": "Month End",
        "col.date_key": "Date Key",
        "col.full_date": "Date",
        "col.year_month": "Month",
        "col.cohort_month": "Cohort Month",
        "col.activity_month": "Activity Month",
        "col.months_since_signup": "Months Since Signup",
        "col.aum_idr": "AUM (IDR)",
        "col.aum_usd": "AUM (USD)",
        "col.usd_idr": "USD/IDR Rate",
        "col.investors": "Investors",
        "col.active_customers": "Active Customers",
        "col.registered_customers": "Registered Customers",
        "col.new_customers": "New Customers",
        "col.net_cash_flow_idr": "Net Cash Flow (IDR)",
        "col.fee_revenue_idr": "Fee Revenue (IDR)",
        "col.asset_class": "Asset Class",
        "col.channel_group": "Channel Group",
        "col.side": "Side",
        "col.reject_reason": "Reject Reason",
        "col.orders": "Orders",
        "col.filled_orders": "Filled Orders",
        "col.rejected_orders": "Rejected Orders",
        "col.canceled_orders": "Canceled Orders",
        "col.filled_value_idr": "Filled Value (IDR)",
        "col.avg_lag_settle_days": "Avg Settle Lag (Days)",
        "col.risk_profile": "Risk Profile",
        "col.customers": "Customers",
        "col.customers_over_50pct": "Customers >50%",
        "col.share_over_50pct": "Share >50%",
        "col.return_m_p25": "Return P25",
        "col.return_m_median": "Median Return",
        "col.return_m_p75": "Return P75",
        "col.share_positive": "Positive Share",
        "col.sharpe_12m_median": "Median 12M Sharpe",
        "col.drawdown_median": "Median Drawdown",
        "col.ihsg_return_m": "IHSG Monthly Return",
        "col.customer_id": "Customer ID",
        "col.mv_begin": "Beginning Value (IDR)",
        "col.mv_end": "Ending Value (IDR)",
        "col.net_flow_idr": "Net Flow (IDR)",
        "col.return_m": "Monthly Return",
        "col.return_12m": "12M Return",
        "col.sharpe_12m": "12M Sharpe",
        "col.vol_12m_annualized": "12M Volatility",
        "col.drawdown_from_12m_peak": "12M Peak Drawdown",
        "col.symbol": "Symbol",
        "col.sector": "Sector / Type",
        "col.market_value_idr": "Market Value (IDR)",
        "col.share_of_aum": "Share of AUM",
        "col.holders": "Holders",
        "col.rank_in_month": "Monthly Rank",
        "col.vol_annualized": "Annualized Volatility",
        "col.alert_id": "Alert ID",
        "col.rule_code": "Rule Code",
        "col.sensitivity": "Sensitivity",
        "col.alert_date": "Alert Date",
        "col.amount_idr": "Amount (IDR)",
        "col.detail": "Detail",
        "col.refreshed_at": "Refreshed At",
        "col.alerts": "Alerts",
        "col.instrument_risk_level": "Instrument Risk Level",
        "col.buy_orders": "Buy Orders",
        "col.mismatch_orders": "Mismatch Orders",
        "col.mismatch_with_override": "Mismatch + Override",
        "col.mismatch_value_idr": "Mismatch Value (IDR)",
        "col.promo_code": "Promo Code",
        "col.promo_codes": "Promo Codes",
        "col.is_promo_month": "Promo Month",
        "col.orders_per_active": "Orders per Active",
        "col.trades": "Trades",
        "col.units": "Units",
        "col.gross_value_idr": "Gross Value (IDR)",
        "col.fee_idr": "Broker Fee (IDR)",
        "col.fee_actual_idr": "Actual Fee (IDR)",
        "col.fee_expected_idr": "Scheduled Fee (IDR)",
        "col.fee_waived_idr": "Promo Waived Fee (IDR)",
        "col.fee_variance_idr": "Fee Variance (IDR)",
        "col.trades_with_variance": "Trades w/ Variance",
        "col.tax_idr": "Withholding Tax (IDR)",
        "col.cohort_size": "Cohort Size",
        "col.retention_rate": "Retention Rate",
        "col.ihsg_close": "IHSG Close",
        "col.ihsg_return": "IHSG Daily Return",
        "col.sell_orders": "Sell Orders",
        "col.sell_ratio": "Sell Ratio",
        "col.is_panic_day": "Panic Sell Day",
        "col.batch_id": "Batch ID",
        "col.dag_id": "DAG ID",
        "col.run_id": "Run ID",
        "col.window_start": "Window Start",
        "col.window_end": "Window End",
        "col.started_at": "Started At",
        "col.finished_at": "Finished At",
        "col.duration_sec": "Duration (Sec)",
        "col.status": "Status",
        "col.dq_id": "DQ Check ID",
        "col.check_name": "Check Name",
        "col.table_name": "Table Name",
        "col.severity": "Severity",
        "col.failed_rows": "Failed Rows",
        "col.passed": "Passed",
        "col.checked_at": "Checked At",
        # Living UI additions (B3, B4, B5, B6, B7, B8, A4, A5)
        "sidebar.preferences": "Display Preferences",
        "greeting.morning": "Good morning, {user}",
        "greeting.afternoon": "Good afternoon, {user}",
        "greeting.evening": "Good evening, {user}",
        "greeting.night": "Good evening, {user}",
        "freshness.updated": "Data through {date}",
        "freshness.updated_age": "Data through {date} ({days} days ago)",
        "freshness.delayed": "Data through {date} · Delayed {days} days",
        "freshness.refreshed_sub": "updated {ts}",
        "freshness.page_data_until": "This page's data through {date}",
        "common.ongoing": "ongoing",
        "kpi.vs_period": "vs {period}",
        "common.quick_range": "Quick Range",
        "chip.1M": "1M",
        "chip.6M": "6M",
        "chip.1Y": "1Y",
        "chip.ALL": "All",
        "tab.detail_table": "Detail Table",
        "tab.downloads": "Downloads",
        "tab.about_data": "About Data",
        "table.prev_page": "Previous",
        "table.next_page": "Next",
        "table.page_indicator": "Page {page} of {pages}",
        "table.page_range": "(Page {page}/{pages}, rows {start}–{end})",
        "common.kpi_info_short": "Definition",
        "common.data_source_label": "Mart source",
        "common.filter_chip": "Filter: {val} ✕",
        "common.chart_click_hint": "Click a bar or point on the chart to filter the detail table.",
        "delta.none_in": "none in {period}",
        "delta.new_in": "new in {period}",
        "common.chart_filter_not_applicable": "The chart filter does not apply to this table source.",
        "market.sector_filter_cube_only": "The sector filter applies only to the Trade Cube table source.",
        "toast.csv_downloaded": "Full CSV export is ready.",
        "toast.filter_applied": "Filter applied: {label}",
        "toast.filter_cleared": "Chart filter cleared.",
        "toast.lang_changed": "Language switched to {label}.",
        "toast.theme_changed": "Theme switched to {label}.",
        "about.title": "About Data Sources & KPI Definitions",
        "about.marts_label": "Mart / Audit Objects",
        "about.window_label": "Active Data Window",
        "about.access_label": "Role Access Policy",
        "about.notes_label": "Data Notes",
        "about.kpi_defs_label": "KPI Definitions",
        "about.access_standard": "Read-only PostgreSQL session scoped strictly to role-permitted aggregate marts.",
        "about.access_compliance": "Full compliance visibility including AML alerts and customer-level performance (no PII).",
        "about.access_risk": "Row Level Security active: AML alerts are hidden per anti-tipping-off policy.",
        "about.access_ops_audit": "Operations role only: reads Airflow ETL batch logs and data quality check results.",
        "downloads.title": "Full Dataset Export (CSV)",
        "downloads.rows_label": "Export Scope",
        "downloads.rows_value": "{count} active result rows (out of {total} matching rows in DW, all pages included).",
        "downloads.cta": "Download All Results (CSV)",
        "market.axis_gross_short": "Gross Value (IDR)",
        "kpi.action_highlight_on": "Clear highlight",
        "kpi.action_focus_orders": "Highlight orders",
        "kpi.action_focus_fee": "Highlight fees",
        "kpi.action_focus_panic": "Filter Panic Sell",
        "kpi.action_focus_alerts": "Highlight alerts",
        "kpi.action_focus_critical": "Filter CRITICAL",
        "kpi.action_focus_promo": "Highlight promos",
        "kpi.action_focus_conc": "Highlight >50%",
        # KPI Definitions for Popover (ⓘ) & About Data
        "kpi_def.ov_aum": "Total AUM: market value of ALL customer positions (every stock + mutual fund) at the latest month end in the period (mart.executive_monthly). Cash balances are excluded. Unlike the Portfolio KPI, which sums only the top 10 instruments.",
        "kpi_def.ov_active": "Unique customers with active trading or holdings in the latest month.",
        "kpi_def.ov_fee": "Cumulative actual brokerage fee revenue collected across the selected period.",
        "kpi_def.ov_net_cash": "Total net cash flow (deposits minus withdrawals) across the selected period.",
        "kpi_def.ov_orders": "Total brokerage orders submitted across all channels in the selected period.",
        "kpi_def.ov_fill_rate": "Percentage of submitted orders that reached filled status.",
        "kpi_def.ov_filled_val": "Total executed value in IDR from filled brokerage orders.",
        "kpi_def.ov_settle_lag": "Average business days elapsed between trade execution and settlement.",
        "kpi_def.pf_customers": "Number of evaluated customer portfolios as of the latest month end.",
        "kpi_def.pf_med_ret": "Median monthly portfolio return across customers in the selected period.",
        "kpi_def.pf_sharpe": "Median 12-month Sharpe ratio measuring risk-adjusted return.",
        "kpi_def.pf_pos_share": "Average share of customer portfolios posting positive monthly returns.",
        "kpi_def.pf_total_aum": "Combined market value of the 10 largest instruments in the latest month of the period, per the asset-class filter (mart.risk_concentration). This is only PART of total AUM; total AUM (all stocks + mutual funds) is the Overview KPI.",
        "kpi_def.pf_top_share": "AUM share held by the single largest instrument in the latest month.",
        "kpi_def.pf_over50": "Percentage of customers with >50% portfolio concentration in a single instrument.",
        "kpi_def.pf_avg_vol": "Average annualized volatility across the top instruments in the latest month.",
        "kpi_def.comp_alerts": "Total compliance alerts visible under active RLS policy and selected rules.",
        "kpi_def.comp_customers": "Unique customers (ID only) triggering at least one alert in the period.",
        "kpi_def.comp_amount": "Cumulative transaction amount associated with detected alerts.",
        "kpi_def.comp_mismatch": "Total buy orders for instruments exceeding the customer risk profile.",
        "kpi_def.fee_actual": "Total actual brokerage fee revenue collected after promotional discounts.",
        "kpi_def.fee_waived": "Total brokerage fee amount waived due to promotional campaigns.",
        "kpi_def.fee_variance": "Difference between actual and scheduled brokerage fees excluding promotions.",
        "kpi_def.fee_var_trades": "Number of executed trades exhibiting fee schedule variance.",
        "kpi_def.mkt_new_cust": "Total newly registered customers during the selected period.",
        "kpi_def.mkt_ord_active": "Average monthly order count per active customer.",
        "kpi_def.mkt_promo_months": "Count of months with active promotional campaigns in the period.",
        "kpi_def.mkt_ret_m3": "Average cohort retention rate at month 3 after customer signup.",
        "kpi_def.market_ihsg": "Latest trading-day closing level of the IHSG index within the period.",
        "kpi_def.market_panic": "Number of trading days with daily IHSG drop <= -3% (Panic Sell).",
        "kpi_def.market_sell_ratio": "Average daily share of sell orders relative to total customer orders.",
        "kpi_def.market_net_cash": "Cumulative net customer cash flow across the selected market window.",
        "kpi_def.dq_batches": "Total Airflow ETL batch runs recorded within the selected execution window.",
        "kpi_def.dq_batch_rate": "Percentage of ETL batches completing with SUCCESS status.",
        "kpi_def.dq_pass_rate": "Percentage of data quality checks passing without failed rows.",
        "kpi_def.dq_crit_fail": "Count of failed CRITICAL data quality checks that halted ETL execution.",
    },
}


# =========================================================================
# Perbaikan 12: akun demo, penjelasan halaman, target KPI, Pipeline & ETL, Sumber Data & Alur
# =========================================================================
_FIX12_TRANSLATIONS: dict[str, dict[str, str]] = {
    "id": {
        "role.unknown": "Peran aplikasi",
        "auth.demo_title": "Akun demo",
        "auth.demo_note": "Sandi demo publik untuk presentasi lokal; di produksi identitas berasal dari SSO perusahaan.",
        "auth.demo_col_user": "Nama pengguna",
        "auth.demo_col_password": "Sandi",
        "auth.demo_col_role": "Peran",
        "overview.kpi_rejected_share": "Porsi Order Ditolak (REJECTED)",
        "kpi_def.ov_rejected_share": "Jumlah order berstatus REJECTED dibagi seluruh order pada periode terpilih.",
        "overview.table_monthly": "Ringkasan Bulanan (terbaru di atas)",
        "overview.chart_daily_orders": "Nilai dan Jumlah Order Harian",
        "overview.table_order_status": "Status Order pada Periode Terpilih",
        "overview.status_other": "Lainnya (terbuka/parsial)",
        "overview.status_total": "Total order",
        "overview.col_status": "Status",
        "overview.col_count": "Jumlah order",
        "overview.col_share": "Persen dari total",
        "portfolio.table_quartiles": "Sebaran Imbal Hasil Bulanan per Profil Risiko (P25 / Median / P75)",
        "portfolio.table_quartiles_note": "Rata-rata nilai bulanan selama periode terpilih; pembanding utama adalah IHSG.",
        "portfolio.table_cust_conc": "Konsentrasi Nasabah per Profil Risiko (bulan terakhir)",
        "portfolio.table_cust_conc_note": "Nasabah terkonsentrasi = lebih dari 50% portofolionya pada satu instrumen. Diurutkan dari porsi tertinggi.",
        "fee.chart_actual_vs_expected": "Fee Aktual vs Fee Jadwal per Bulan",
        "fee.table_channel_asset": "Fee per Kanal dan Kelas Aset",
        "fee.table_promo": "Efek Promo per Bulan (terbaru di atas)",
        "fee.table_cohort": "Retensi Kohort per Bulan Sejak Daftar",
        "fee.table_cohort_note": "M+0 = bulan pendaftaran; nilai = rata-rata retensi kohort pada periode terpilih.",
        "market.chart_ihsg_sell_orders": "IHSG dan Order Jual Nasabah Harian",
        "market.series_sell_orders": "Order jual nasabah",
        "market.axis_sell_orders": "Jumlah order jual",
        "market.col_buy_value": "Nilai beli (IDR)",
        "market.col_sell_value": "Nilai jual (IDR)",
        "market.col_day_type": "Jenis hari",
        "market.col_days": "Jumlah hari",
        "market.col_avg_orders": "Rata-rata order/hari",
        "market.col_avg_net_cash": "Rata-rata arus kas bersih/hari",
        "purpose.label_for": "Untuk",
        "purpose.label_decision": "Keputusan yang dibantu",
        "purpose.label_source": "Sumber data",
        "purpose.overview_exec.for": "Direksi, Direktur Keuangan",
        "purpose.overview_exec.decision": "Arah bisnis bulanan: produk/kanal yang didorong, perlu tidaknya kampanye",
        "purpose.overview_exec.source": "mart.executive_monthly, mart.brokerage_daily",
        "purpose.overview_ops.for": "Kepala Brokerage Operations",
        "purpose.overview_ops.decision": "Penanganan order ditolak/gagal dan kesiapan kapasitas harian",
        "purpose.overview_ops.source": "mart.brokerage_daily",
        "purpose.portfolio_perf.for": "Direksi, Kepala Pemasaran",
        "purpose.portfolio_perf.decision": "Segmen nasabah yang perlu edukasi atau penawaran produk berbeda",
        "purpose.portfolio_perf.source": "mart.portfolio_performance",
        "purpose.portfolio_conc.for": "Chief Risk Officer, Chief Compliance Officer",
        "purpose.portfolio_conc.decision": "Nasabah/instrumen dengan konsentrasi berlebih yang perlu ditinjau",
        "purpose.portfolio_conc.source": "mart.risk_concentration, mart.customer_concentration",
        "purpose.compliance_comp.for": "Chief Compliance Officer, Analis APU-PPT",
        "purpose.compliance_comp.decision": "Alert mana diperiksa hari ini dan apakah dilaporkan ke PPATK",
        "purpose.compliance_comp.source": "mart.compliance_alerts (RLS)",
        "purpose.compliance_risk.for": "Chief Risk Officer",
        "purpose.compliance_risk.decision": "Tindak lanjut pembelian di atas profil risiko (tanpa alert AML)",
        "purpose.compliance_risk.source": "mart.compliance_alerts (RLS, tanpa AML), mart.suitability_mismatch",
        "purpose.fee_finance.for": "CFO, Billing Team",
        "purpose.fee_finance.decision": "Koreksi tarif yang salah dan evaluasi biaya promo",
        "purpose.fee_finance.source": "mart.fee_revenue",
        "purpose.fee_marketing.for": "Kepala Pemasaran, CRM Analyst",
        "purpose.fee_marketing.decision": "Lanjut/hentikan promo dan program retensi",
        "purpose.fee_marketing.source": "mart.promo_uplift, mart.churn_cohort",
        "purpose.market.for": "Brokerage Ops, Direksi, Pemasaran",
        "purpose.market.decision": "Antisipasi lonjakan order saat pasar turun tajam",
        "purpose.market.source": "mart.market_daily, mart.trade_cube_daily",
        "purpose.pipeline.for": "Data Engineer, Head of IT",
        "purpose.pipeline.decision": "Apakah data hari ini layak dipakai; perlu run ulang atau eskalasi",
        "purpose.pipeline.source": "audit.etl_batch, audit.dq_result, mart.pipeline_volume",
        "purpose.sources.for": "Semua peran, reviewer",
        "purpose.sources.decision": "Memahami asal data dan tahap pengolahannya",
        "purpose.sources.source": "Katalog sumber (metadata aplikasi), mart.app_freshness",
        "kpi_target.line": "Target: {value} (asumsi)",
        "kpi_target.fee_var.value": "Rp0",
        "kpi_target.fee_var.reason": "Fee tercatat harus sama dengan fee seharusnya setelah promo",
        "kpi_target.fee_vt.value": "0",
        "kpi_target.fee_vt.reason": "Fee tercatat harus sama dengan fee seharusnya setelah promo",
        "kpi_target.ov_rejected.value": "≤ 2,8%",
        "kpi_target.ov_rejected.reason": "Baseline data riwayat",
        "kpi_target.pl_crit_fail.value": "0",
        "kpi_target.pl_crit_fail.reason": "Run berhenti bila ada CRITICAL gagal",
        "kpi_target.pl_success_rate.value": "100%",
        "kpi_target.pl_success_rate.reason": "ETL harian wajib selesai",
        "kpi_target.pl_lag_days.value": "≤ 1 hari",
        "kpi_target.pl_lag_days.reason": "Data H-1 tersedia untuk keputusan pagi",
        "page.pipeline": "Pipeline & ETL",
        "page.sources": "Sumber Data & Alur",
        "pipeline.subtitle": "Status run harian Airflow, alur task, volume data per batch, dan hasil cek kualitas data per dimensi.",
        "pipeline.status_title": "Status run terakhir",
        "pipeline.lbl_batch": "Batch",
        "pipeline.lbl_status": "Status",
        "pipeline.lbl_time": "Mulai – selesai",
        "pipeline.lbl_duration": "Durasi",
        "pipeline.lbl_data_until": "Data s.d.",
        "pipeline.lbl_dq_last": "Cek DQ gagal di batch ini",
        "pipeline.dq_last_value": "{crit} CRITICAL, {warn} WARN",
        "pipeline.still_running": "masih berjalan",
        "pipeline.stuck": "Perlu dicek (kemungkinan macet): berjalan lebih dari {hours} jam.",
        "pipeline.data_until_note": "\"Data s.d.\" = akhir jendela run sukses terakhir dikurangi 1 hari (jendela berakhir pukul 00.00 WIB hari berikutnya).",
        "pipeline.kpi_success": "Run sukses (30 hari)",
        "pipeline.kpi_crit": "CRITICAL gagal (30 hari)",
        "pipeline.kpi_lag": "Keterlambatan data",
        "pipeline.kpi_quarantine": "Baris dikarantina (30 hari)",
        "pipeline.kpi_runs_sub": "dari {n} run",
        "pipeline.lag_value": "{n} hari",
        "kpi_def.pl_success": "Persentase run selesai berstatus SUCCESS dalam 30 hari terakhir, dihitung mundur dari run terakhir. Run yang masih berjalan tidak dihitung.",
        "kpi_def.pl_crit": "Jumlah cek berkeparahan CRITICAL yang gagal dalam 30 hari terakhir. Satu CRITICAL gagal menghentikan run.",
        "kpi_def.pl_lag": "Selisih hari antara tanggal data dan tanggal run sukses terakhir selesai (WIB). Run normal: data H-1 siap pagi harinya.",
        "kpi_def.pl_quarantine": "Total baris yang ditolak ETL ke audit.dq_quarantine dalam 30 hari terakhir (dari audit.etl_batch.row_counts kunci quarantine.*).",
        "pipeline.dag_title": "Alur task DAG qb_daily",
        "pipeline.dag_caption": "Disalin dari dags/qb_daily.py (dijaga tes). Kotak putus-putus = task group; garis tebal = cek kualitas data.",
        "pipeline.tasks_title": "Daftar task",
        "pipeline.col_task": "Task",
        "pipeline.col_function": "Fungsi",
        "pipeline.col_input": "Input",
        "pipeline.col_output": "Output",
        "pipeline.schedule_title": "Jadwal dan aturan run",
        "pipeline.schedule_cron": "Jadwal `{cron}` {tz}: setiap hari pukul 19.00 WIB.",
        "pipeline.schedule_catchup": "`catchup=False`: run yang terlewat tidak dikejar otomatis.",
        "pipeline.schedule_active": "`max_active_runs={n}`: hanya satu run berjalan pada satu waktu.",
        "pipeline.schedule_retry": "Retry {n} kali dengan jeda {m} menit per task.",
        "pipeline.schedule_crit": "Cek CRITICAL gagal menghentikan run; batch ditandai FAILED.",
        "pipeline.history_title": "Riwayat run (30 batch terakhir)",
        "pipeline.history_caption": "Baris fakta dari mart.pipeline_volume (order, trade, mutasi dana, portofolio bulanan). Karantina dari audit.etl_batch.row_counts; 0 berarti tidak ada baris yang ditolak.",
        "pipeline.volume_error": "Volume baris fakta belum bisa dimuat.",
        "pipeline.col_batch": "Batch",
        "pipeline.col_run_id": "Run ID",
        "pipeline.col_window": "Jendela data",
        "pipeline.col_status": "Status",
        "pipeline.col_started": "Mulai",
        "pipeline.col_duration": "Durasi",
        "pipeline.col_fact_rows": "Baris fakta",
        "pipeline.col_quarantine": "Karantina",
        "pipeline.dq_title_last": "Kualitas data per dimensi: batch {batch_id}",
        "pipeline.dq_title_30d": "Kualitas data per dimensi: ringkasan 30 hari",
        "pipeline.dq_caption": "Dimensi mengikuti DAMA; pemetaan ada di qb/app/pipeline_meta.py (termasuk tiga check versi lama di riwayat). \"Lainnya\" = check yang belum dikenali pemetaan.",
        "pipeline.col_dimension": "Dimensi",
        "pipeline.col_check": "Check",
        "pipeline.col_table": "Tabel",
        "pipeline.col_severity": "Keparahan",
        "pipeline.col_failed_rows": "Baris gagal",
        "pipeline.col_result": "Hasil",
        "pipeline.col_failed_runs": "Run gagal",
        "pipeline.result_pass": "Lulus",
        "pipeline.result_fail": "Gagal",
        "pipeline.result_logged": "Dicatat di karantina",
        "pipeline.uniqueness_check": "Duplikat dikarantina (DUPLICATE_ROW, DUPLICATE_POSTING)",
        "dq_dim.completeness": "Kelengkapan",
        "dq_dim.consistency": "Konsistensi",
        "dq_dim.validity": "Validitas",
        "dq_dim.timeliness": "Ketepatan waktu",
        "dq_dim.accuracy": "Akurasi",
        "dq_dim.uniqueness": "Keunikan",
        "dq_dim.other": "Lainnya",
        "sources.subtitle": "Dari mana data berasal, lapisan apa yang dilaluinya, dan seberapa segar data saat ini.",
        "sources.fresh_title": "Kesegaran data",
        "sources.fresh_data_until": "Data s.d.",
        "sources.fresh_last_success": "Run sukses terakhir",
        "sources.fresh_unavailable": "Informasi kesegaran belum tersedia (mart.app_freshness tidak terbaca).",
        "sources.arch_title": "Arsitektur data warehouse",
        "sources.arch_caption": "Airflow (DAG qb_daily) menjadwalkan seluruh alur setiap hari. Garis putus-putus ke audit = jejak run dan hasil cek kualitas.",
        "sources.layers_title": "Fungsi tiap lapisan",
        "sources.catalog_title": "Katalog sumber data",
        "sources.catalog_caption": "Dikutip dari laporan (Tabel 18 dan 25); kolom \"Masuk ke\" dicocokkan dengan kode ETL (qb/extract, sql/etl).",
        "sources.col_source": "Sumber",
        "sources.col_kind": "Jenis",
        "sources.col_origin": "Asli/Simulasi",
        "sources.col_owner": "Pemilik (PIC)",
        "sources.col_format": "Format",
        "sources.col_frequency": "Frekuensi",
        "sources.col_method": "Cara ambil",
        "sources.col_target": "Masuk ke",
        "sources.flow_title": "Contoh alur satu data: satu mutasi kas",
        "sources.flow_caption": "Langkah diambil dari sql/etl/10_stg_to_int.sql, 30_facts.sql, dan 50_refresh_marts.sql. Contoh ini tidak memakai data nasabah asli.",
        "sources.access_note": "Terbuka untuk semua peran. Halaman ini hanya membaca metadata aplikasi dan mart.app_freshness, tanpa data nasabah.",
        #FIX12_ID_END
    },
    "en": {
        "role.unknown": "App role",
        "auth.demo_title": "Demo accounts",
        "auth.demo_note": "Public demo passwords for local presentation; in production identity comes from the corporate SSO.",
        "auth.demo_col_user": "Username",
        "auth.demo_col_password": "Password",
        "auth.demo_col_role": "Role",
        "overview.kpi_rejected_share": "Rejected Order Share (REJECTED)",
        "kpi_def.ov_rejected_share": "Orders with REJECTED status divided by all orders in the selected period.",
        "overview.table_monthly": "Monthly Summary (latest first)",
        "overview.chart_daily_orders": "Daily Order Value and Count",
        "overview.table_order_status": "Order Status in the Selected Period",
        "overview.status_other": "Other (open/partial)",
        "overview.status_total": "Total orders",
        "overview.col_status": "Status",
        "overview.col_count": "Orders",
        "overview.col_share": "Share of total",
        "portfolio.table_quartiles": "Monthly Return Distribution by Risk Profile (P25 / Median / P75)",
        "portfolio.table_quartiles_note": "Average of monthly values in the selected period; the main benchmark is the IHSG.",
        "portfolio.table_cust_conc": "Customer Concentration by Risk Profile (latest month)",
        "portfolio.table_cust_conc_note": "Concentrated customer = more than 50% of the portfolio in a single instrument. Sorted by highest share.",
        "fee.chart_actual_vs_expected": "Actual vs Scheduled Fee per Month",
        "fee.table_channel_asset": "Fee by Channel and Asset Class",
        "fee.table_promo": "Promotion Effect per Month (latest first)",
        "fee.table_cohort": "Cohort Retention by Months Since Signup",
        "fee.table_cohort_note": "M+0 = signup month; values = average cohort retention in the selected period.",
        "market.chart_ihsg_sell_orders": "IHSG and Daily Customer Sell Orders",
        "market.series_sell_orders": "Customer sell orders",
        "market.axis_sell_orders": "Sell orders",
        "market.col_buy_value": "Buy value (IDR)",
        "market.col_sell_value": "Sell value (IDR)",
        "market.col_day_type": "Day type",
        "market.col_days": "Days",
        "market.col_avg_orders": "Avg orders/day",
        "market.col_avg_net_cash": "Avg net cash flow/day",
        "purpose.label_for": "For",
        "purpose.label_decision": "Decision supported",
        "purpose.label_source": "Data source",
        "purpose.overview_exec.for": "Board of Directors, Finance Director",
        "purpose.overview_exec.decision": "Monthly business direction: which products/channels to push, whether a campaign is needed",
        "purpose.overview_exec.source": "mart.executive_monthly, mart.brokerage_daily",
        "purpose.overview_ops.for": "Head of Brokerage Operations",
        "purpose.overview_ops.decision": "Handling rejected/failed orders and daily capacity readiness",
        "purpose.overview_ops.source": "mart.brokerage_daily",
        "purpose.portfolio_perf.for": "Board of Directors, Head of Marketing",
        "purpose.portfolio_perf.decision": "Customer segments that need education or a different product offer",
        "purpose.portfolio_perf.source": "mart.portfolio_performance",
        "purpose.portfolio_conc.for": "Chief Risk Officer, Chief Compliance Officer",
        "purpose.portfolio_conc.decision": "Customers/instruments with excessive concentration that need review",
        "purpose.portfolio_conc.source": "mart.risk_concentration, mart.customer_concentration",
        "purpose.compliance_comp.for": "Chief Compliance Officer, AML/CFT Analyst",
        "purpose.compliance_comp.decision": "Which alerts to review today and whether to report them to PPATK",
        "purpose.compliance_comp.source": "mart.compliance_alerts (RLS)",
        "purpose.compliance_risk.for": "Chief Risk Officer",
        "purpose.compliance_risk.decision": "Follow-up on purchases above the risk profile (without AML alerts)",
        "purpose.compliance_risk.source": "mart.compliance_alerts (RLS, without AML), mart.suitability_mismatch",
        "purpose.fee_finance.for": "CFO, Billing Team",
        "purpose.fee_finance.decision": "Correcting wrong fee rates and evaluating promotion cost",
        "purpose.fee_finance.source": "mart.fee_revenue",
        "purpose.fee_marketing.for": "Head of Marketing, CRM Analyst",
        "purpose.fee_marketing.decision": "Continue/stop promotions and retention programs",
        "purpose.fee_marketing.source": "mart.promo_uplift, mart.churn_cohort",
        "purpose.market.for": "Brokerage Ops, Board of Directors, Marketing",
        "purpose.market.decision": "Anticipating order surges when the market drops sharply",
        "purpose.market.source": "mart.market_daily, mart.trade_cube_daily",
        "purpose.pipeline.for": "Data Engineer, Head of IT",
        "purpose.pipeline.decision": "Whether today's data is fit for use; whether to re-run or escalate",
        "purpose.pipeline.source": "audit.etl_batch, audit.dq_result, mart.pipeline_volume",
        "purpose.sources.for": "All roles, reviewers",
        "purpose.sources.decision": "Understanding where the data comes from and how it is processed",
        "purpose.sources.source": "Source catalog (application metadata), mart.app_freshness",
        "kpi_target.line": "Target: {value} (assumption)",
        "kpi_target.fee_var.value": "Rp0",
        "kpi_target.fee_var.reason": "Recorded fee must equal the expected fee after promotions",
        "kpi_target.fee_vt.value": "0",
        "kpi_target.fee_vt.reason": "Recorded fee must equal the expected fee after promotions",
        "kpi_target.ov_rejected.value": "≤ 2.8%",
        "kpi_target.ov_rejected.reason": "Historical data baseline",
        "kpi_target.pl_crit_fail.value": "0",
        "kpi_target.pl_crit_fail.reason": "A run stops when any CRITICAL check fails",
        "kpi_target.pl_success_rate.value": "100%",
        "kpi_target.pl_success_rate.reason": "The daily ETL must complete",
        "kpi_target.pl_lag_days.value": "≤ 1 day",
        "kpi_target.pl_lag_days.reason": "D-1 data is available for morning decisions",
        "page.pipeline": "Pipeline & ETL",
        "page.sources": "Data Sources & Flow",
        "pipeline.subtitle": "Daily Airflow run status, task flow, data volume per batch, and data quality results by dimension.",
        "pipeline.status_title": "Latest run status",
        "pipeline.lbl_batch": "Batch",
        "pipeline.lbl_status": "Status",
        "pipeline.lbl_time": "Start – end",
        "pipeline.lbl_duration": "Duration",
        "pipeline.lbl_data_until": "Data up to",
        "pipeline.lbl_dq_last": "Failed DQ checks in this batch",
        "pipeline.dq_last_value": "{crit} CRITICAL, {warn} WARN",
        "pipeline.still_running": "still running",
        "pipeline.stuck": "Needs checking (likely stuck): running for more than {hours} hours.",
        "pipeline.data_until_note": "\"Data up to\" = end of the last successful run window minus 1 day (the window ends at 00:00 WIB the next day).",
        "pipeline.kpi_success": "Successful runs (30 days)",
        "pipeline.kpi_crit": "Failed CRITICAL checks (30 days)",
        "pipeline.kpi_lag": "Data delay",
        "pipeline.kpi_quarantine": "Quarantined rows (30 days)",
        "pipeline.kpi_runs_sub": "of {n} runs",
        "pipeline.lag_value": "{n} day(s)",
        "kpi_def.pl_success": "Share of finished runs with SUCCESS status in the last 30 days, counted back from the latest run. Runs still in progress are excluded.",
        "kpi_def.pl_crit": "Number of failed CRITICAL checks in the last 30 days. One failed CRITICAL check stops the run.",
        "kpi_def.pl_lag": "Days between the data date and the date the last successful run finished (WIB). A normal run makes D-1 data ready the next morning.",
        "kpi_def.pl_quarantine": "Total rows rejected by ETL into audit.dq_quarantine in the last 30 days (from audit.etl_batch.row_counts keys quarantine.*).",
        "pipeline.dag_title": "qb_daily DAG task flow",
        "pipeline.dag_caption": "Copied from dags/qb_daily.py (guarded by a test). Dashed boxes = task groups; bold outline = data quality check.",
        "pipeline.tasks_title": "Task list",
        "pipeline.col_task": "Task",
        "pipeline.col_function": "Function",
        "pipeline.col_input": "Input",
        "pipeline.col_output": "Output",
        "pipeline.schedule_title": "Schedule and run rules",
        "pipeline.schedule_cron": "Schedule `{cron}` {tz}: every day at 19:00 WIB.",
        "pipeline.schedule_catchup": "`catchup=False`: missed runs are not caught up automatically.",
        "pipeline.schedule_active": "`max_active_runs={n}`: only one run at a time.",
        "pipeline.schedule_retry": "{n} retries per task with a {m}-minute delay.",
        "pipeline.schedule_crit": "A failed CRITICAL check stops the run; the batch is marked FAILED.",
        "pipeline.history_title": "Run history (last 30 batches)",
        "pipeline.history_caption": "Fact rows from mart.pipeline_volume (orders, trades, cash movements, monthly portfolio). Quarantine from audit.etl_batch.row_counts; 0 means no rows were rejected.",
        "pipeline.volume_error": "Fact row volume could not be loaded.",
        "pipeline.col_batch": "Batch",
        "pipeline.col_run_id": "Run ID",
        "pipeline.col_window": "Data window",
        "pipeline.col_status": "Status",
        "pipeline.col_started": "Started",
        "pipeline.col_duration": "Duration",
        "pipeline.col_fact_rows": "Fact rows",
        "pipeline.col_quarantine": "Quarantine",
        "pipeline.dq_title_last": "Data quality by dimension: batch {batch_id}",
        "pipeline.dq_title_30d": "Data quality by dimension: 30-day summary",
        "pipeline.dq_caption": "Dimensions follow DAMA; the mapping is in qb/app/pipeline_meta.py (including three legacy checks kept in history). \"Other\" = checks the mapping does not recognise.",
        "pipeline.col_dimension": "Dimension",
        "pipeline.col_check": "Check",
        "pipeline.col_table": "Table",
        "pipeline.col_severity": "Severity",
        "pipeline.col_failed_rows": "Failed rows",
        "pipeline.col_result": "Result",
        "pipeline.col_failed_runs": "Failed runs",
        "pipeline.result_pass": "Pass",
        "pipeline.result_fail": "Fail",
        "pipeline.result_logged": "Logged in quarantine",
        "pipeline.uniqueness_check": "Quarantined duplicates (DUPLICATE_ROW, DUPLICATE_POSTING)",
        "dq_dim.completeness": "Completeness",
        "dq_dim.consistency": "Consistency",
        "dq_dim.validity": "Validity",
        "dq_dim.timeliness": "Timeliness",
        "dq_dim.accuracy": "Accuracy",
        "dq_dim.uniqueness": "Uniqueness",
        "dq_dim.other": "Other",
        "sources.subtitle": "Where the data comes from, which layers it passes through, and how fresh it is now.",
        "sources.fresh_title": "Data freshness",
        "sources.fresh_data_until": "Data up to",
        "sources.fresh_last_success": "Last successful run",
        "sources.fresh_unavailable": "Freshness information is not available yet (mart.app_freshness could not be read).",
        "sources.arch_title": "Data warehouse architecture",
        "sources.arch_caption": "Airflow (qb_daily DAG) schedules the whole flow every day. Dashed lines to audit = run trail and quality check results.",
        "sources.layers_title": "What each layer does",
        "sources.catalog_title": "Data source catalog",
        "sources.catalog_caption": "Quoted from the report (Tables 18 and 25); the \"Goes to\" column is checked against the ETL code (qb/extract, sql/etl).",
        "sources.col_source": "Source",
        "sources.col_kind": "Type",
        "sources.col_origin": "Real/Simulated",
        "sources.col_owner": "Owner (PIC)",
        "sources.col_format": "Format",
        "sources.col_frequency": "Frequency",
        "sources.col_method": "Extraction method",
        "sources.col_target": "Goes to",
        "sources.flow_title": "One record's journey: a single cash movement",
        "sources.flow_caption": "Steps are taken from sql/etl/10_stg_to_int.sql, 30_facts.sql, and 50_refresh_marts.sql. This example uses no real customer data.",
        "sources.access_note": "Open to all roles. This page only reads application metadata and mart.app_freshness, with no customer data.",
        #FIX12_EN_END
    },
}
for _fx_lang, _fx_entries in _FIX12_TRANSLATIONS.items():
    TRANSLATIONS[_fx_lang].update(_fx_entries)

# Perbaikan 12b: mode demo beku (butir 3) dan keterangan KPI snapshot (butir 5)
_FIX12B_TRANSLATIONS: dict[str, dict[str, str]] = {
    "id": {
        "freshness.frozen_demo": "Data s.d. {date} · dibekukan untuk demo (ETL harian dinonaktifkan)",
        "pipeline.lag_demo_sub": "mode demo",
        "common.kpi_snapshot_note": "KPI = posisi akhir periode (snapshot bulan {month})",
        "common.search_scope_capped": "Teks tampil (tanggal, label) dicocokkan pada {scanned} baris terbaru; kode/ID dicari di seluruh periode. Persempit periode untuk hasil lengkap.",
    },
    "en": {
        "freshness.frozen_demo": "Data through {date} · frozen for demo (daily ETL paused)",
        "pipeline.lag_demo_sub": "demo mode",
        "common.kpi_snapshot_note": "KPIs = end-of-period position (snapshot {month})",
        "common.search_scope_capped": "Displayed text (dates, labels) is matched within the latest {scanned} rows; codes/IDs are searched across the whole period. Narrow the period for complete results.",
    },
}
for _fx_lang, _fx_entries in _FIX12B_TRANSLATIONS.items():
    TRANSLATIONS[_fx_lang].update(_fx_entries)


def get_lang() -> str:
    try:
        import streamlit as st

        lang = st.session_state.get("lang", DEFAULT_LANG)
        return lang if lang in SUPPORTED_LANGS else DEFAULT_LANG
    except Exception:
        return DEFAULT_LANG


def t(key: str, lang: str | None = None, **kwargs: Any) -> str:
    active = lang if lang in SUPPORTED_LANGS else get_lang()
    catalog = TRANSLATIONS[active]
    if key not in catalog:
        raise KeyError(f"Missing translation key '{key}' for language '{active}'")
    text = catalog[key]
    return text.format(**kwargs) if kwargs else text


def role_label(role: str, lang: str | None = None) -> str:
    """Label peran untuk UI (Eksekutif, Operasional, ...); kode r_* mentah tidak pernah ditampilkan."""
    key = f"role.{role}"
    active = lang if lang in SUPPORTED_LANGS else get_lang()
    if key in TRANSLATIONS[active]:
        return TRANSLATIONS[active][key]
    return t("role.unknown", lang=active)


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    try:
        if pd.isna(value):
            return True
    except Exception:
        pass
    return False


def fmt_number(value: Any, decimals: int = 0, lang: str | None = None) -> str:
    if _is_missing(value):
        return "-"
    active = lang if lang in SUPPORTED_LANGS else get_lang()
    num = float(Decimal(str(value)) if isinstance(value, Decimal) else value)
    sign = "-" if num < 0 else ""
    formatted = f"{abs(num):,.{decimals}f}"
    if active == "id":
        formatted = formatted.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{sign}{formatted}"


def fmt_compact(
    value: Any,
    lang: str | None = None,
    decimals: int | None = None,
) -> str:
    """Format angka singkat per bahasa (ID: rb/jt/M/T, EN: K/M/B/T) tanpa notasi SI Plotly."""
    if _is_missing(value):
        return "-"
    active = lang if lang in SUPPORTED_LANGS else get_lang()
    num = float(Decimal(str(value)) if isinstance(value, Decimal) else value)
    if num == 0:
        return "0"
    sign = "-" if num < 0 else ""
    abs_num = abs(num)

    tiers: tuple[tuple[float, str, str], ...] = (
        (1_000_000_000_000.0, " T", "T"),
        (1_000_000_000.0, " M", "B"),
        (1_000_000.0, " jt", "M"),
        (1_000.0, " rb", "K"),
    )
    for threshold, id_unit, en_unit in tiers:
        if abs_num >= threshold:
            scaled = abs_num / threshold
            unit = id_unit if active == "id" else en_unit
            if decimals is None:
                if abs(scaled - round(scaled)) < 0.05:
                    dec = 0
                else:
                    dec = 1
            else:
                dec = decimals
            num_s = fmt_number(scaled, dec, active)
            if decimals is None and dec > 0:
                sep = "," if active == "id" else "."
                if num_s.endswith(f"{sep}0"):
                    num_s = num_s[:-2]
            return f"{sign}{num_s}{unit}"

    if decimals is None:
        dec = 0 if abs(abs_num - round(abs_num)) < 0.05 else 1
    else:
        dec = decimals
    return f"{sign}{fmt_number(abs_num, dec, active)}"


def _fmt_currency(
    prefix: str,
    value: Any,
    decimals: int = 2,
    compact: bool = False,
    lang: str | None = None,
) -> str:
    if _is_missing(value):
        return "-"
    active = lang if lang in SUPPORTED_LANGS else get_lang()
    num = float(Decimal(str(value)) if isinstance(value, Decimal) else value)
    sign = "-" if num < 0 else ""
    abs_num = abs(num)
    if compact:
        if abs_num >= 1_000_000_000_000:
            unit = " T" if active == "id" else "T"
            return f"{sign}{prefix} {fmt_number(abs_num / 1_000_000_000_000, 2, active)}{unit}"
        if abs_num >= 1_000_000_000:
            unit = " M" if active == "id" else "B"
            return f"{sign}{prefix} {fmt_number(abs_num / 1_000_000_000, 2, active)}{unit}"
        if abs_num >= 1_000_000:
            unit = " jt" if active == "id" else "M"
            return f"{sign}{prefix} {fmt_number(abs_num / 1_000_000, 2, active)}{unit}"
        if abs_num >= 1_000:
            unit = " rb" if active == "id" else "K"
            return f"{sign}{prefix} {fmt_number(abs_num / 1_000, 2, active)}{unit}"
    return f"{sign}{prefix} {fmt_number(abs_num, decimals, active)}"


def fmt_idr(
    value: Any,
    decimals: int = 2,
    compact: bool = False,
    lang: str | None = None,
) -> str:
    return _fmt_currency("Rp", value, decimals=decimals, compact=compact, lang=lang)


def fmt_usd(
    value: Any,
    decimals: int = 2,
    compact: bool = False,
    lang: str | None = None,
) -> str:
    return _fmt_currency("US$", value, decimals=decimals, compact=compact, lang=lang)


def fmt_pct(
    value: Any,
    decimals: int = 2,
    is_ratio: bool = True,
    lang: str | None = None,
) -> str:
    if _is_missing(value):
        return "-"
    active = lang if lang in SUPPORTED_LANGS else get_lang()
    num = float(Decimal(str(value)) if isinstance(value, Decimal) else value)
    pct_val = num * 100.0 if is_ratio else num
    return f"{fmt_number(pct_val, decimals, active)}%"


def _parse_date_like(value: Any) -> tuple[date | None, bool]:
    """Kembalikan (objek date, is_year_month_only)."""
    if _is_missing(value):
        return None, False
    if isinstance(value, datetime):
        return value.date(), False
    if isinstance(value, date):
        return value, False
    if isinstance(value, int) or (isinstance(value, str) and len(value) == 8 and value.isdigit()):
        s = str(value)
        return date(int(s[0:4]), int(s[4:6]), int(s[6:8])), False
    if isinstance(value, str):
        s = value.strip()
        if len(s) == 7 and s[4] == "-":
            return date(int(s[0:4]), int(s[5:7]), 1), True
        if len(s) >= 10 and s[4] == "-" and s[7] == "-":
            return date(int(s[0:4]), int(s[5:7]), int(s[8:10])), False
    return None, False


def month_last_day(year: int, month: int) -> date:
    """Hari kalender terakhir pada bulan (year, month)."""
    if month == 12:
        return date(year, 12, 31)
    return date.fromordinal(date(year, month + 1, 1).toordinal() - 1)


def is_partial_month(value: Any, data_until: date | None) -> bool:
    """True bila periode bulanan `value` adalah bulan berjalan yang belum penuh terhadap `data_until`."""
    if data_until is None:
        return False
    if isinstance(data_until, datetime):
        data_until = data_until.date()
    parsed, _ = _parse_date_like(value)
    if parsed is None:
        return False
    last_day = month_last_day(parsed.year, parsed.month)
    return (parsed.year, parsed.month) == (data_until.year, data_until.month) and data_until < last_day


def fmt_month_label(value: Any, data_until: date | None = None, lang: str | None = None) -> str:
    """Format label bulan ('Okt 2026' / 'Oct 2026'), menambahkan '(berjalan)' / '(ongoing)' bila parsial."""
    if _is_missing(value):
        return "-"
    active = lang if lang in SUPPORTED_LANGS else get_lang()
    parsed, _ = _parse_date_like(value)
    if parsed is None:
        return str(value)
    base = f"{MONTH_ABBR[active][parsed.month - 1]} {parsed.year}"
    if is_partial_month(parsed, data_until):
        return f"{base} ({t('common.ongoing', lang=active)})"
    return base


def fmt_date(value: Any, lang: str | None = None) -> str:
    if _is_missing(value):
        return "-"
    active = lang if lang in SUPPORTED_LANGS else get_lang()
    parsed, ym_only = _parse_date_like(value)
    if parsed is None:
        return str(value)
    m_name = MONTH_ABBR[active][parsed.month - 1]
    if ym_only:
        return f"{m_name} {parsed.year}"
    if active == "id":
        return f"{parsed.day:02d} {m_name} {parsed.year}"
    return f"{m_name} {parsed.day:02d}, {parsed.year}"


VALUE_LABELS: dict[str, dict[str, dict[str, str]]] = {
    "id": {
        "channel": {
            "MOBILE": "Mobile",
            "WEB": "Web",
            "SYSTEM": "Sistem (otomatis)",
            "UNKNOWN": "Tidak diketahui",
        },
        "risk_profile": {
            "konservatif": "Konservatif",
            "moderat": "Moderat",
            "agresif": "Agresif",
        },
        "asset_class": {
            "SAHAM": "Saham",
            "REKSA_DANA": "Reksa Dana",
        },
        "side": {
            "BUY": "Beli",
            "SELL": "Jual",
        },
        "sector": {
            # Jenis reksa dana (kode mentah pada mart)
            "CAMPURAN": "RD Campuran",
            "PASAR_UANG": "RD Pasar Uang",
            "PENDAPATAN_TETAP": "RD Pendapatan Tetap",
            "SAHAM": "RD Saham",
            # Sektor saham
            "Bahan Dasar": "Bahan Dasar",
            "Barang Konsumsi": "Barang Konsumsi",
            "Energi": "Energi",
            "Industri": "Industri",
            "Infrastruktur": "Infrastruktur",
            "Kesehatan": "Kesehatan",
            "Keuangan": "Keuangan",
            "Pertambangan": "Pertambangan",
            "Ritel": "Ritel",
            "Telekomunikasi": "Telekomunikasi",
        },
        "batch_status": {
            "SUCCESS": "Sukses",
            "FAILED": "Gagal",
            "RUNNING": "Sedang Berjalan",
        },
        "dq_check": {
            "fact_vs_int_orders": "Kelengkapan Fakta vs Int Order",
            "harga_trade_positif": "Harga Transaksi Positif",
            "ihsg_missing_weekday": "IHSG Kosong di Hari Kerja",
            "invalid_email": "Email Nasabah Tidak Valid",
            "negative_units": "Unit Portofolio Negatif",
            "order_punya_nasabah": "Referensi Nasabah pada Order",
            "price_estimated_today": "Harga Estimasi Hari Ini",
            "price_stale_3d": "Harga Basi ≥3 Hari Bursa",
            "quarantine_by_reason": "Karantina Data",
            "recon_cash": "Rekonsiliasi Arus Kas",
            "recon_orders": "Rekonsiliasi Order",
            "recon_trades": "Rekonsiliasi Transaksi",
            "trade_punya_order": "Referensi Order pada Transaksi",
            "unknown_cash_profile_share": "Porsi Profil Kas Tak Dikenal",
            "unknown_channel_share": "Porsi Kanal Tak Dikenal",
            "unknown_customer_share": "Porsi Nasabah Tak Dikenal",
        },
        "alert_rule": {
            "STRUCTURING": "Pemecahan transaksi di bawah ambang pelaporan",
            "PASS_THROUGH": "Dana masuk segera ditarik kembali",
            "REPEATED_MISMATCH": "Pembelian berulang melebihi profil risiko",
        },
        "alert_rule_short": {
            "STRUCTURING": "Structuring",
            "PASS_THROUGH": "Pass-through",
            "REPEATED_MISMATCH": "Repeated mismatch",
        },
        "severity": {
            "CRITICAL": "Kritis (menghentikan batch ETL)",
            "WARN": "Peringatan (dicatat tanpa menghentikan batch)",
        },
        "severity_short": {
            "CRITICAL": "Kritis",
            "WARN": "Peringatan",
        },
        "reject_reason": {
            "-": "-",
            "ARA_ARB": "Batas ARA/ARB",
            "DI_LUAR_JAM": "Di Luar Jam Bursa",
            "MINIMUM_PEMBELIAN": "Di Bawah Minimum Beli",
            "SALDO_KURANG": "Saldo Tidak Cukup",
            "UNIT_TIDAK_CUKUP": "Unit Tidak Cukup",
        },
    },
    "en": {
        "channel": {
            "MOBILE": "Mobile",
            "WEB": "Web",
            "SYSTEM": "System (automated)",
            "UNKNOWN": "Unknown",
        },
        "risk_profile": {
            "konservatif": "Conservative",
            "moderat": "Moderate",
            "agresif": "Aggressive",
        },
        "asset_class": {
            "SAHAM": "Equities",
            "REKSA_DANA": "Mutual Funds",
        },
        "side": {
            "BUY": "Buy",
            "SELL": "Sell",
        },
        "sector": {
            # Mutual fund types (raw codes in mart)
            "CAMPURAN": "MF Balanced",
            "PASAR_UANG": "MF Money Market",
            "PENDAPATAN_TETAP": "MF Fixed Income",
            "SAHAM": "MF Equity",
            # Equity sectors
            "Bahan Dasar": "Basic Materials",
            "Barang Konsumsi": "Consumer Goods",
            "Energi": "Energy",
            "Industri": "Industrials",
            "Infrastruktur": "Infrastructure",
            "Kesehatan": "Healthcare",
            "Keuangan": "Financials",
            "Pertambangan": "Mining",
            "Ritel": "Retail",
            "Telekomunikasi": "Telecommunications",
        },
        "batch_status": {
            "SUCCESS": "Success",
            "FAILED": "Failed",
            "RUNNING": "Running",
        },
        "dq_check": {
            "fact_vs_int_orders": "Fact vs Int Orders Completeness",
            "harga_trade_positif": "Positive Trade Price",
            "ihsg_missing_weekday": "Missing Weekday IHSG",
            "invalid_email": "Invalid Customer Email",
            "negative_units": "Negative Portfolio Units",
            "order_punya_nasabah": "Order Customer Reference",
            "price_estimated_today": "Estimated Price Today",
            "price_stale_3d": "Stale Price (≥3 Trading Days)",
            "quarantine_by_reason": "Data Quarantine",
            "recon_cash": "Cash Movement Reconciliation",
            "recon_orders": "Orders Reconciliation",
            "recon_trades": "Trades Reconciliation",
            "trade_punya_order": "Trade Order Reference",
            "unknown_cash_profile_share": "Unknown Cash Profile Share",
            "unknown_channel_share": "Unknown Channel Share",
            "unknown_customer_share": "Unknown Customer Share",
        },
        "alert_rule": {
            "STRUCTURING": "Split transactions below reporting threshold",
            "PASS_THROUGH": "Rapid deposit and immediate withdrawal",
            "REPEATED_MISMATCH": "Repeated purchases exceeding risk profile",
        },
        "alert_rule_short": {
            "STRUCTURING": "Structuring",
            "PASS_THROUGH": "Pass-through",
            "REPEATED_MISMATCH": "Repeated mismatch",
        },
        "severity": {
            "CRITICAL": "Critical (halts ETL batch)",
            "WARN": "Warning (logged without halting batch)",
        },
        "severity_short": {
            "CRITICAL": "Critical",
            "WARN": "Warning",
        },
        "reject_reason": {
            "-": "-",
            "ARA_ARB": "Price Limit (ARA/ARB)",
            "DI_LUAR_JAM": "Outside Trading Hours",
            "MINIMUM_PEMBELIAN": "Below Minimum Purchase",
            "SALDO_KURANG": "Insufficient Cash Balance",
            "UNIT_TIDAK_CUKUP": "Insufficient Units",
        },
    },
}


def fmt_duration(seconds: Any, lang: str | None = None) -> str:
    """Durasi mudah dibaca: '42 dtk', '7 mnt 24 dtk', '3 jam 27 mnt', '21 hari 0 jam' / '21 d 0 h'."""
    if _is_missing(seconds):
        return "-"
    active = lang if lang in SUPPORTED_LANGS else get_lang()
    total = int(round(float(Decimal(str(seconds)) if isinstance(seconds, Decimal) else seconds)))
    total = max(total, 0)
    u = {k: TRANSLATIONS[active][f"dur.{k}"] for k in ("d", "h", "m", "s")}
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days:
        return f"{days} {u['d']} {hours} {u['h']}"
    if hours:
        return f"{hours} {u['h']} {minutes} {u['m']}"
    if minutes:
        return f"{minutes} {u['m']} {secs} {u['s']}"
    return f"{secs} {u['s']}"


def value_label(domain: str, code: Any, lang: str | None = None) -> str:
    """Terjemahan nilai kategori dua bahasa per domain; kode tak dikenal dikembalikan apa adanya."""
    if _is_missing(code):
        return "-"
    raw = str(code).strip()
    if not raw:
        return "-"
    active = lang if lang in SUPPORTED_LANGS else get_lang()
    domain_map = VALUE_LABELS.get(active, {}).get(domain, {})
    if raw in domain_map:
        return domain_map[raw]
    # Pencocokan toleran huruf besar/kecil untuk kode ASCII
    low = raw.lower()
    for k, v in domain_map.items():
        if k.lower() == low:
            return v
    # Khusus dq_check berawalan quarantine_by_reason.<REASON>
    if domain == "dq_check" and raw.startswith("quarantine_by_reason."):
        suffix = raw.split(".", 1)[1]
        base = domain_map.get("quarantine_by_reason", "quarantine_by_reason")
        return f"{base}: {suffix}"
    return raw


def channel_label(code: Any, lang: str | None = None) -> str:
    """Label kanal terjemahan; kode tak dikenal dikembalikan apa adanya."""
    return value_label("channel", code, lang=lang)


def format_row_count_note(shown: int, total: int, lang: str | None = None, order: str = "recent") -> str:
    """Keterangan jumlah baris tabel detail (mis. 'Menampilkan 1.000 dari 2.169 baris (terbaru).')."""
    active = lang if lang in SUPPORTED_LANGS else get_lang()
    shown_s = fmt_number(shown, 0, lang=active)
    total_s = fmt_number(max(shown, total), 0, lang=active)
    if total > shown:
        key = "common.row_count_capped_top" if order == "top" else "common.row_count_capped"
        return t(key, lang=active, shown=shown_s, total=total_s)
    return t("common.row_count_summary", lang=active, shown=shown_s, total=total_s)


def translate_columns(df: pd.DataFrame, lang: str | None = None) -> pd.DataFrame:
    active = lang if lang in SUPPORTED_LANGS else get_lang()
    catalog = TRANSLATIONS[active]
    mapping = {col: catalog.get(f"col.{col}", col) for col in df.columns}
    return df.rename(columns=mapping)


def to_plot_dates(series: pd.Series) -> pd.Series:
    """Konversi kolom tanggal/bulan (YYYYMMDD int/str, YYYY-MM, atau date) ke datetime untuk sumbu X Plotly."""
    if series.empty:
        return pd.to_datetime(series)
    sample = series.dropna()
    if sample.empty:
        return pd.to_datetime(series)
    first = str(sample.iloc[0]).strip()
    if len(first) == 8 and first.isdigit():
        return pd.to_datetime(series.astype(str), format="%Y%m%d", errors="coerce")
    if len(first) == 7 and first[4] == "-":
        return pd.to_datetime(series.astype(str), format="%Y-%m", errors="coerce")
    return pd.to_datetime(series, errors="coerce")
