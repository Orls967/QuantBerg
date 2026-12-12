"""Glosarium istilah aplikasi (Perbaikan 13 butir C): satu definisi per istilah, ID dan EN.

Kunci GLOSSARY = kunci i18n label yang tampil di halaman (judul kolom, label KPI, istilah grafik), sehingga
label di glosarium selalu sama dengan label di tabel atau kartu. Bila satu label dihitung berbeda di
halaman lain, dipakai kunci "label#varian". Definisi ditulis dari SQL mart (sql/dw/60_marts.sql), SQL ETL
(sql/etl/*.sql), dan agregasi di qb/app/data.py serta app/views/*.py.

PAGE_GLOSSARY memilih istilah per varian halaman. Tes tests/test_app_fix13.py membandingkannya dengan judul
kolom dan label KPI yang benar-benar dirender. Modul ini tidak mengimpor streamlit.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from qb.app.i18n import t

Text = tuple[str, str]

GLOSSARY: dict[str, Text] = {
    # =====================================================================
    # KPI
    # =====================================================================
    "overview.kpi_aum": (
        "Jumlah nilai pasar semua posisi saham dan reksa dana nasabah pada akhir bulan terakhir periode. Saldo kas tidak termasuk.",
        "Sum of the market value of all customer stock and fund positions at the last month end of the period. Cash balances are not included.",
    ),
    "overview.kpi_active_customers": (
        "Jumlah nasabah unik dengan minimal satu order pada bulan terakhir periode, apa pun status ordernya.",
        "Number of unique customers with at least one order in the last month of the period, whatever the order status.",
    ),
    "overview.kpi_fee_revenue": (
        "Jumlah fee broker yang ditagih pada semua transaksi di periode terpilih. Pajak tidak termasuk.",
        "Sum of broker fees charged on all trades in the selected period. Tax is not included.",
    ),
    "overview.kpi_net_cash": (
        "Jumlah top-up dikurangi penarikan yang berhasil di periode terpilih. Mutasi gagal dihitung nol.",
        "Successful top-ups minus successful withdrawals in the selected period. Failed movements count as zero.",
    ),
    "overview.kpi_total_orders": (
        "Jumlah semua order yang dibuat di periode terpilih, apa pun statusnya.",
        "Number of all orders created in the selected period, whatever their status.",
    ),
    "overview.kpi_rejected_share": (
        "Jumlah order berstatus REJECTED dibagi jumlah semua order di periode terpilih.",
        "Orders with REJECTED status divided by all orders in the selected period.",
    ),
    "overview.kpi_filled_value": (
        "Jumlah nilai transaksi dari order yang dibuat di periode terpilih, dalam rupiah.",
        "Sum of the traded value of orders created in the selected period, in rupiah.",
    ),
    "overview.kpi_settle_lag": (
        "Selisih hari kalender dari order dibuat sampai tanggal setelmen. KPI adalah rata-rata dari nilai bulanan, dan nilai bulanan ditimbang dengan jumlah order terpenuhi.",
        "Calendar days from order creation to the settlement date. The KPI is the mean of the monthly values, and each monthly value is weighted by filled orders.",
    ),
    "portfolio.kpi_customers": (
        "Jumlah nasabah yang imbal hasilnya dihitung pada bulan terakhir periode. Nasabah dengan nilai awal ditambah setengah arus bersih di bawah Rp100 ribu tidak dinilai.",
        "Number of customers with a computed return in the last month of the period. Customers whose beginning value plus half the net flow is below Rp100 thousand are not evaluated.",
    ),
    "portfolio.kpi_median_return": (
        "Median dari nilai median imbal hasil bulanan semua bulan dan profil risiko di periode terpilih.",
        "Median of the median monthly returns across all months and risk profiles in the selected period.",
    ),
    "portfolio.kpi_median_sharpe": (
        "Median dari nilai median rasio Sharpe 12 bulan semua bulan dan profil risiko di periode terpilih.",
        "Median of the median 12-month Sharpe ratios across all months and risk profiles in the selected period.",
    ),
    "portfolio.kpi_positive_share": (
        "Rata-rata porsi nasabah dengan imbal hasil bulanan di atas nol, dihitung dari semua bulan dan profil risiko di periode terpilih.",
        "Mean share of customers with a monthly return above zero, across all months and risk profiles in the selected period.",
    ),
    "portfolio.kpi_total_aum": (
        "Jumlah nilai pasar 10 instrumen dengan nilai terbesar pada bulan terakhir periode, sesuai filter kelas aset.",
        "Sum of the market value of the 10 largest instruments in the last month of the period, following the asset class filter.",
    ),
    "portfolio.kpi_top_share": (
        "Pangsa AUM instrumen terbesar pada bulan terakhir periode, sesuai filter kelas aset. Pembaginya adalah AUM semua instrumen.",
        "AUM share of the largest instrument in the last month of the period, following the asset class filter. The divisor is the AUM of all instruments.",
    ),
    "portfolio.kpi_over50_pct": (
        "Nasabah dengan satu instrumen lebih dari 50% nilai portofolionya, dibagi semua nasabah berposisi pada bulan terakhir periode.",
        "Customers with one instrument above 50% of their portfolio value, divided by all customers with positions in the last month of the period.",
    ),
    "portfolio.kpi_avg_vol": (
        "Rata-rata sederhana volatilitas tahunan 10 instrumen teratas pada bulan terakhir periode.",
        "Simple mean of the annualized volatility of the top 10 instruments in the last month of the period.",
    ),
    "compliance.kpi_total_alerts": (
        "Jumlah alert di periode terpilih sesuai filter aturan dan hak baca peran.",
        "Number of alerts in the selected period, following the rule filter and the role's read access.",
    ),
    "compliance.kpi_affected_customers": (
        "Jumlah nasabah unik yang punya minimal satu alert di periode terpilih.",
        "Number of unique customers with at least one alert in the selected period.",
    ),
    "compliance.kpi_alert_amount": (
        "Jumlah kolom nominal dari semua alert di periode terpilih. Transaksi yang sama bisa terhitung di lebih dari satu alert.",
        "Sum of the amount column of all alerts in the selected period. The same transaction can count in more than one alert.",
    ),
    "compliance.kpi_mismatch_orders": (
        "Jumlah order beli dengan tingkat risiko instrumen di atas batas profil risiko nasabah saat order dibuat.",
        "Number of buy orders whose instrument risk level is above the limit of the customer's risk profile when the order was created.",
    ),
    "fee.kpi_fee_actual": (
        "Jumlah fee broker yang ditagih pada transaksi di periode terpilih.",
        "Sum of broker fees charged on trades in the selected period.",
    ),
    "fee.kpi_fee_waived": (
        "Jumlah fee yang tidak ditagih karena promo: nilai bruto × tarif × persen potongan promo.",
        "Sum of fees not charged because of promotions: gross value × rate × promotion discount percent.",
    ),
    "fee.kpi_fee_variance": (
        "Jumlah fee aktual dikurangi jumlah fee jadwal di periode terpilih. Fee jadwal sudah memperhitungkan potongan promo.",
        "Sum of actual fees minus sum of scheduled fees in the selected period. Scheduled fees already include promotion discounts.",
    ),
    "fee.kpi_variance_trades": (
        "Jumlah transaksi dengan fee aktual yang tidak sama dengan fee jadwal.",
        "Number of trades whose actual fee is not equal to the scheduled fee.",
    ),
    "fee.kpi_new_customers": (
        "Jumlah nasabah yang mendaftar pada bulan-bulan di periode terpilih.",
        "Number of customers who registered in the months of the selected period.",
    ),
    "fee.kpi_orders_per_active": (
        "Rata-rata sederhana dari nilai bulanan order per nasabah aktif di periode terpilih.",
        "Simple mean of the monthly orders per active customer in the selected period.",
    ),
    "fee.kpi_promo_months": (
        "Jumlah bulan di periode terpilih yang beririsan dengan masa berlaku minimal satu promo.",
        "Number of months in the selected period that overlap the validity of at least one promotion.",
    ),
    "fee.kpi_retention_m3": (
        "Rata-rata sederhana tingkat retensi kohort pada bulan ketiga setelah bulan pendaftaran. Bila bulan ketiga tidak ada di periode, dipakai rata-rata semua bulan.",
        "Simple mean of cohort retention rates in the third month after the registration month. If month three is not in the period, the mean of all months is used.",
    ),
    "market.kpi_ihsg_close": (
        "Nilai penutupan IHSG pada hari bursa terakhir di periode terpilih.",
        "IHSG closing value on the last trading day of the selected period.",
    ),
    "market.kpi_panic_days": (
        "Jumlah hari dengan IHSG turun 3% atau lebih dibanding hari bursa sebelumnya.",
        "Number of days on which the IHSG fell by 3% or more from the previous trading day.",
    ),
    "market.kpi_avg_sell_ratio": (
        "Rata-rata sederhana rasio jual harian di periode terpilih.",
        "Simple mean of the daily sell ratio in the selected period.",
    ),
    "market.kpi_net_cash": (
        "Jumlah top-up dikurangi penarikan yang berhasil di periode terpilih. Mutasi gagal dihitung nol.",
        "Successful top-ups minus successful withdrawals in the selected period. Failed movements count as zero.",
    ),
    "pipeline.kpi_success": (
        "Run berstatus SUCCESS dibagi semua run yang tidak lagi berjalan, dalam 30 hari sampai run terakhir.",
        "Runs with SUCCESS status divided by all runs that are no longer running, in the 30 days up to the latest run.",
    ),
    "pipeline.kpi_crit": (
        "Jumlah hasil cek CRITICAL yang tidak lulus dalam 30 hari sampai run terakhir.",
        "Number of CRITICAL check results that did not pass in the 30 days up to the latest run.",
    ),
    "pipeline.kpi_lag": (
        "Tanggal selesai run sukses terakhir (WIB) dikurangi tanggal data terakhir, dalam hari.",
        "Finish date of the latest successful run (WIB) minus the latest data date, in days.",
    ),
    "pipeline.kpi_quarantine": (
        "Jumlah baris sumber yang dikarantina dalam 30 hari sampai run terakhir, dibaca dari kolom row_counts.",
        "Number of source rows quarantined in the 30 days up to the latest run, read from the row_counts column.",
    ),

    # =====================================================================
    # Kolom waktu
    # =====================================================================
    "col.month_end_date_key": ("Tanggal terakhir bulan kalender yang diringkas.", "Last date of the summarized calendar month."),
    "col.full_date#order": ("Tanggal order dibuat.", "Date the order was created."),
    "col.full_date#market": (
        "Tanggal kalender yang punya harga IHSG, order, atau mutasi kas.",
        "Calendar date that has an IHSG price, orders, or cash movements.",
    ),
    "col.year_month": ("Bulan kalender yang diringkas.", "Summarized calendar month."),
    "col.cohort_month": ("Bulan nasabah mendaftar.", "Month in which the customers registered."),
    "col.activity_month": ("Bulan nasabah kohort membuat order.", "Month in which cohort customers placed orders."),
    "col.months_since_signup": (
        "Selisih bulan antara bulan aktivitas dan bulan pendaftaran.",
        "Number of months between the activity month and the registration month.",
    ),

    # =====================================================================
    # Ringkasan eksekutif dan order
    # =====================================================================
    "col.aum_idr": (
        "Jumlah nilai pasar semua posisi nasabah pada akhir bulan, dalam rupiah. Saldo kas tidak termasuk.",
        "Sum of the market value of all customer positions at month end, in rupiah. Cash balances are not included.",
    ),
    "col.aum_usd": ("AUM dalam rupiah dibagi kurs USD/IDR bulan itu.", "AUM in rupiah divided by the USD/IDR rate of the month."),
    "col.usd_idr": (
        "Rupiah per satu dolar AS pada tanggal kurs terakhir bulan itu.",
        "Rupiah per one US dollar on the last rate date of the month.",
    ),
    "col.investors": (
        "Jumlah nasabah unik yang punya posisi dengan nilai pasar di atas nol pada akhir bulan.",
        "Number of unique customers holding a position with a market value above zero at month end.",
    ),
    "col.active_customers": (
        "Jumlah nasabah unik dengan minimal satu order pada bulan itu, apa pun status ordernya.",
        "Number of unique customers with at least one order in the month, whatever the order status.",
    ),
    "col.active_customers#marketing": (
        "Jumlah nasabah unik dengan minimal satu order pada bulan itu. Di tabel retensi hanya nasabah dari kohort terkait yang dihitung.",
        "Number of unique customers with at least one order in the month. In the retention tables only customers of the related cohorts are counted.",
    ),
    "col.registered_customers": (
        "Jumlah kumulatif nasabah yang mendaftar sampai bulan itu.",
        "Cumulative number of customers registered up to the month.",
    ),
    "col.net_cash_flow_idr": (
        "Top-up dikurangi penarikan yang berhasil, dalam rupiah. Mutasi gagal dihitung nol.",
        "Successful top-ups minus successful withdrawals, in rupiah. Failed movements count as zero.",
    ),
    "col.fee_revenue_idr": (
        "Jumlah fee broker yang ditagih pada transaksi bulan itu, dalam rupiah.",
        "Sum of broker fees charged on trades in the month, in rupiah.",
    ),
    "col.orders": ("Jumlah order yang dibuat, apa pun statusnya.", "Number of orders created, whatever their status."),
    "col.filled_orders": (
        "Jumlah order berstatus FILLED (terpenuhi penuh) atau PARTIAL (terpenuhi sebagian).",
        "Number of orders with FILLED (fully filled) or PARTIAL (partly filled) status.",
    ),
    "col.rejected_orders": ("Jumlah order berstatus REJECTED.", "Number of orders with REJECTED status."),
    "col.canceled_orders": ("Jumlah order berstatus CANCELED.", "Number of orders with CANCELED status."),
    "col.filled_value_idr": (
        "Jumlah nilai transaksi dari order yang terpenuhi, dalam rupiah.",
        "Sum of the traded value of filled orders, in rupiah.",
    ),
    "col.avg_lag_settle_days": (
        "Rata-rata selisih hari kalender dari order dibuat sampai tanggal setelmen. Kosong bila tidak ada transaksi.",
        "Mean calendar days from order creation to the settlement date. Empty when there are no trades.",
    ),
    "col.asset_class": ("Jenis instrumen: saham atau reksa dana.", "Instrument type: equities or mutual funds."),
    "col.channel_group": (
        "Kelompok kanal order: Mobile (aplikasi Android dan iOS), Web, atau Sistem (otomatis). Tidak diketahui berarti kode kanal tidak ada di dimensi kanal.",
        "Order channel group: Mobile (Android and iOS apps), Web, or System (automated). Unknown means the channel code is not in the channel dimension.",
    ),
    "col.side": ("Arah order atau transaksi: beli atau jual.", "Direction of the order or trade: buy or sell."),
    "col.reject_reason": (
        "Alasan order ditolak menurut aplikasi sumber. Tanda '-' berarti tidak ada alasan tolak.",
        "Reason the order was rejected according to the source application. '-' means there is no reject reason.",
    ),
    "overview.col_status": (
        "Status akhir order. Lainnya berisi order yang masih terbuka atau kedaluwarsa.",
        "Final order status. Other contains orders that are still open or have expired.",
    ),
    "overview.col_count": ("Jumlah order pada status tersebut di periode terpilih.", "Number of orders with that status in the selected period."),
    "overview.col_share": ("Jumlah order status tersebut dibagi semua order di periode terpilih.", "Orders with that status divided by all orders in the selected period."),

    # =====================================================================
    # Portofolio
    # =====================================================================
    "col.risk_profile": (
        "Hasil penilaian toleransi risiko nasabah: konservatif, moderat, atau agresif. Dipakai versi yang berlaku pada waktu data.",
        "Assessed risk tolerance of the customer: conservative, moderate, or aggressive. The version valid at the time of the data is used.",
    ),
    "col.customers#performance": (
        "Jumlah nasabah yang imbal hasilnya dihitung pada bulan itu.",
        "Number of customers with a computed return in the month.",
    ),
    "col.customers#concentration": (
        "Jumlah nasabah dengan posisi bernilai di atas nol pada akhir bulan.",
        "Number of customers with a position value above zero at month end.",
    ),
    "col.customers#alerts": (
        "Jumlah nasabah unik yang punya alert menurut aturan itu pada bulan itu.",
        "Number of unique customers with an alert under the rule in the month.",
    ),
    "col.return_m_p25": (
        "Batas imbal hasil bulanan: 25% nasabah berada di nilai ini atau di bawahnya.",
        "Monthly return boundary: 25% of customers are at or below this value.",
    ),
    "col.return_m_median": (
        "Nilai tengah imbal hasil bulanan nasabah. Imbal hasil dihitung dengan Modified Dietz, sehingga setoran dan penjualan di bulan itu diperhitungkan.",
        "Middle value of customer monthly returns. Returns use Modified Dietz, so purchases and sales within the month are taken into account.",
    ),
    "col.return_m_p75": (
        "Batas imbal hasil bulanan: 75% nasabah berada di nilai ini atau di bawahnya.",
        "Monthly return boundary: 75% of customers are at or below this value.",
    ),
    "col.share_positive": (
        "Jumlah nasabah dengan imbal hasil bulanan di atas nol dibagi jumlah nasabah dinilai.",
        "Customers with a monthly return above zero divided by evaluated customers.",
    ),
    "col.sharpe_12m_median": (
        "Nilai tengah rasio Sharpe 12 bulan nasabah. Hanya nasabah dengan 12 bulan data yang punya nilai.",
        "Middle value of customer 12-month Sharpe ratios. Only customers with 12 months of data have a value.",
    ),
    "col.drawdown_median": (
        "Nilai tengah penurunan indeks portofolio nasabah dari titik tertingginya dalam 12 bulan terakhir.",
        "Middle value of the decline of customer portfolio indexes from their highest point in the last 12 months.",
    ),
    "col.ihsg_return_m": (
        "Perubahan nilai penutupan IHSG akhir bulan dibanding akhir bulan sebelumnya.",
        "Change of the month-end IHSG close from the previous month end.",
    ),
    "col.symbol": ("Kode saham atau reksa dana.", "Stock or mutual fund code."),
    "col.sector": (
        "Sektor usaha untuk saham, atau jenis dana untuk reksa dana (RD).",
        "Business sector for stocks, or fund type for mutual funds (MF).",
    ),
    "col.market_value_idr": (
        "Jumlah unit semua nasabah dikali harga penutupan terakhir bulan itu, dalam rupiah.",
        "Units of all customers times the last closing price of the month, in rupiah.",
    ),
    "col.share_of_aum": (
        "Nilai pasar instrumen dibagi nilai pasar semua instrumen pada bulan yang sama.",
        "Market value of the instrument divided by the market value of all instruments in the same month.",
    ),
    "col.holders": (
        "Jumlah nasabah unik yang memegang instrumen dengan nilai di atas nol pada akhir bulan.",
        "Number of unique customers holding the instrument with a value above zero at month end.",
    ),
    "col.rank_in_month": (
        "Urutan nilai pasar instrumen pada bulan itu; 1 adalah yang terbesar.",
        "Market value rank of the instrument in the month; 1 is the largest.",
    ),
    "col.vol_annualized": (
        "Simpangan baku imbal hasil harian instrumen pada bulan itu dikali akar 252. Harga estimasi tidak dihitung.",
        "Standard deviation of the instrument's daily returns in the month times the square root of 252. Estimated prices are excluded.",
    ),
    "col.customers_over_50pct": (
        "Jumlah nasabah dengan satu instrumen lebih dari 50% nilai portofolionya.",
        "Number of customers with one instrument above 50% of their portfolio value.",
    ),
    "col.share_over_50pct": (
        "Nasabah >50% dibagi jumlah nasabah pada profil risiko dan bulan yang sama.",
        "Customers >50% divided by the number of customers in the same risk profile and month.",
    ),
    "col.customer_id": ("Nomor identitas nasabah di sistem. Nama dan data pribadi tidak ditampilkan.", "Customer identifier in the system. Names and personal data are not shown."),
    "col.mv_begin": (
        "Nilai pasar portofolio pada akhir bulan sebelumnya. Nol bila tidak ada posisi bulan sebelumnya.",
        "Portfolio market value at the previous month end. Zero when there was no position in the previous month.",
    ),
    "col.mv_end": ("Nilai pasar portofolio pada akhir bulan.", "Portfolio market value at month end."),
    "col.net_flow_idr": ("Nilai pembelian dikurangi nilai penjualan instrumen pada bulan itu.", "Value of instrument purchases minus sales in the month."),
    "col.return_m": (
        "(Nilai akhir − nilai awal − arus bersih) dibagi (nilai awal + setengah arus bersih), metode Modified Dietz.",
        "(Ending value − beginning value − net flow) divided by (beginning value + half the net flow), the Modified Dietz method.",
    ),
    "col.return_12m": (
        "Imbal hasil majemuk dari 12 data bulanan terakhir. Kosong bila data belum 12 bulan.",
        "Compounded return of the last 12 monthly records. Empty when there are fewer than 12 months.",
    ),
    "col.sharpe_12m": (
        "Rata-rata imbal hasil bulanan di atas BI-Rate bulanan dibagi simpangan bakunya, dikali akar 12, dari 12 data bulanan terakhir.",
        "Mean monthly return above the monthly BI-Rate divided by its standard deviation, times the square root of 12, over the last 12 monthly records.",
    ),
    "col.vol_12m_annualized": (
        "Simpangan baku 12 imbal hasil bulanan terakhir dikali akar 12.",
        "Standard deviation of the last 12 monthly returns times the square root of 12.",
    ),
    "col.drawdown_from_12m_peak": (
        "Indeks imbal hasil majemuk dibagi nilai tertingginya dalam 12 data bulanan terakhir, dikurangi 1.",
        "Compounded return index divided by its highest value in the last 12 monthly records, minus 1.",
    ),

    # =====================================================================
    # Kepatuhan
    # =====================================================================
    "col.alert_id": ("Nomor urut alert. Nomor berubah saat tabel alert dibangun ulang setiap run.", "Alert sequence number. It changes when the alert table is rebuilt on every run."),
    "col.alert_date": (
        "Tanggal transaksi yang memenuhi aturan. Untuk Repeated mismatch: tanggal order tidak sesuai terakhir pada bulan itu.",
        "Date of the transaction that met the rule. For Repeated mismatch: date of the last mismatched order in the month.",
    ),
    "col.rule_code": ("Kode aturan yang menghasilkan alert.", "Code of the rule that produced the alert."),
    "col.sensitivity": (
        "Penanda akses alert. Alert bernilai NORMAL dapat dibaca peran Risiko dan Kepatuhan.",
        "Access marker of the alert. Alerts marked NORMAL can be read by the Risk and Compliance roles.",
    ),
    "col.sensitivity#compliance": (
        "Penanda akses alert: AML hanya dapat dibaca peran Kepatuhan, NORMAL dapat dibaca peran Risiko dan Kepatuhan.",
        "Access marker of the alert: AML can be read by the Compliance role only, NORMAL by the Risk and Compliance roles.",
    ),
    "col.amount_idr": (
        "Jumlah nilai terpenuhi dari order beli yang tidak sesuai pada bulan itu.",
        "Sum of the filled value of mismatched buy orders in the month.",
    ),
    "col.amount_idr#compliance": (
        "Nominal yang memicu alert. Structuring: total top-up 7 hari; Pass-through: nilai penarikan; Repeated mismatch: nilai terpenuhi order tidak sesuai bulan itu.",
        "Amount behind the alert. Structuring: 7-day top-up total; Pass-through: withdrawal value; Repeated mismatch: filled value of mismatched orders in the month.",
    ),
    "col.detail": ("Keterangan singkat yang disusun ETL dari data pemicu alert.", "Short description composed by the ETL from the data that triggered the alert."),
    "col.alerts": ("Jumlah alert menurut aturan itu pada bulan itu.", "Number of alerts under the rule in the month."),
    "col.instrument_risk_level": (
        "Tingkat risiko instrumen saat order dibuat; angka lebih besar berarti risiko lebih tinggi. Nilai -1 berarti tidak diketahui.",
        "Risk level of the instrument when the order was created; a larger number means higher risk. -1 means unknown.",
    ),
    "col.buy_orders": ("Jumlah order beli, apa pun statusnya.", "Number of buy orders, whatever their status."),
    "col.mismatch_orders": (
        "Jumlah order beli dengan tingkat risiko instrumen di atas batas profil risiko nasabah.",
        "Number of buy orders whose instrument risk level is above the customer's risk profile limit.",
    ),
    "col.mismatch_with_override": (
        "Order tidak sesuai yang disertai persetujuan override dari nasabah.",
        "Mismatched orders that carry an override consent from the customer.",
    ),
    "col.mismatch_value_idr": ("Jumlah nilai terpenuhi dari order tidak sesuai, dalam rupiah.", "Sum of the filled value of mismatched orders, in rupiah."),

    # =====================================================================
    # Fee, promo, kohort
    # =====================================================================
    "col.trades": ("Jumlah transaksi (eksekusi). Satu order dapat menghasilkan lebih dari satu transaksi.", "Number of trades (executions). One order can produce more than one trade."),
    "col.gross_value_idr": ("Jumlah nilai transaksi sebelum fee dan pajak, dalam rupiah.", "Sum of trade value before fees and tax, in rupiah."),
    "col.fee_actual_idr": ("Jumlah fee broker yang ditagih, dalam rupiah.", "Sum of broker fees charged, in rupiah."),
    "col.fee_expected_idr": (
        "Nilai bruto × tarif jadwal × (1 − potongan promo), dalam rupiah. Tarif diambil menurut kelas aset, sisi, dan tanggal transaksi.",
        "Gross value × scheduled rate × (1 − promotion discount), in rupiah. The rate follows asset class, side, and trade date.",
    ),
    "col.fee_waived_idr": (
        "Nilai bruto × tarif jadwal × potongan promo, dalam rupiah. Hanya berlaku untuk transaksi beli dengan promo bebas fee yang masih berlaku.",
        "Gross value × scheduled rate × promotion discount, in rupiah. It applies only to buy trades with a valid fee-free promotion.",
    ),
    "col.fee_variance_idr": ("Fee aktual dikurangi fee jadwal, dalam rupiah.", "Actual fee minus scheduled fee, in rupiah."),
    "col.trades_with_variance": ("Jumlah transaksi dengan varians fee tidak sama dengan nol.", "Number of trades with a fee variance other than zero."),
    "col.tax_idr": ("Jumlah pajak PPh yang dipungut atas transaksi, dalam rupiah.", "Sum of income tax withheld on trades, in rupiah."),
    "col.promo_code": ("Kode promo pada order. NONE berarti tanpa promo.", "Promotion code on the order. NONE means no promotion."),
    "col.promo_codes": ("Semua kode promo yang masa berlakunya beririsan dengan bulan itu.", "All promotion codes whose validity overlaps the month."),
    "col.is_promo_month": ("Ya bila minimal satu promo berlaku pada bulan itu.", "Yes when at least one promotion was valid in the month."),
    "col.new_customers": ("Jumlah nasabah yang mendaftar pada bulan itu.", "Number of customers who registered in the month."),
    "col.orders_per_active": ("Jumlah order bulan itu dibagi jumlah nasabah aktif bulan itu.", "Orders in the month divided by active customers in the month."),
    "col.cohort_size": ("Jumlah nasabah yang mendaftar pada bulan kohort.", "Number of customers who registered in the cohort month."),
    "col.retention_rate": (
        "Nasabah aktif dari kohort dibagi ukuran kohort. Tabel ringkas memakai rata-rata sederhana antar kohort.",
        "Active customers of the cohort divided by the cohort size. The summary table uses a simple mean across cohorts.",
    ),

    # =====================================================================
    # Pasar
    # =====================================================================
    "col.ihsg_close": ("Nilai penutupan IHSG pada tanggal itu.", "IHSG closing value on the date."),
    "col.ihsg_return": ("Perubahan IHSG dibanding hari bursa sebelumnya.", "Change of the IHSG from the previous trading day."),
    "col.sell_orders": ("Jumlah order jual yang dibuat, apa pun statusnya.", "Number of sell orders created, whatever their status."),
    "col.sell_ratio": ("Jumlah order jual dibagi semua order pada hari yang sama.", "Sell orders divided by all orders on the same day."),
    "col.sell_ratio#compare": (
        "Order jual dibagi semua order pada hari yang sama. Tabel perbandingan memakai rata-rata sederhana per jenis hari.",
        "Sell orders divided by all orders on the same day. The comparison table uses a simple mean per day type.",
    ),
    "col.is_panic_day": ("Ya bila IHSG turun 3% atau lebih dibanding hari bursa sebelumnya.", "Yes when the IHSG fell by 3% or more from the previous trading day."),
    "col.units": ("Jumlah lembar saham atau unit reksa dana yang ditransaksikan.", "Number of shares or fund units traded."),
    "col.fee_idr": ("Jumlah fee broker yang ditagih, dalam rupiah.", "Sum of broker fees charged, in rupiah."),
    "market.col_buy_value": ("Nilai bruto transaksi beli di sektor itu.", "Gross value of buy trades in the sector."),
    "market.col_sell_value": ("Nilai bruto transaksi jual di sektor itu.", "Gross value of sell trades in the sector."),
    "market.col_day_type": ("Hari panic sell atau hari normal menurut perubahan harian IHSG.", "Panic sell day or normal day based on the IHSG daily change."),
    "market.col_days": ("Jumlah hari pada jenis hari tersebut di periode terpilih.", "Number of days of that type in the selected period."),
    "market.col_avg_orders": ("Rata-rata jumlah order per hari pada jenis hari tersebut.", "Mean number of orders per day of that type."),
    "market.col_avg_net_cash": ("Rata-rata top-up dikurangi penarikan per hari pada jenis hari tersebut.", "Mean top-ups minus withdrawals per day of that type."),

    # =====================================================================
    # Pipeline dan audit
    # =====================================================================
    "col.batch_id": ("Nomor urut run ETL di audit.etl_batch.", "Sequence number of the ETL run in audit.etl_batch."),
    "col.dag_id": ("Nama DAG atau proses yang membuka batch.", "Name of the DAG or process that opened the batch."),
    "col.run_id": ("Identitas run dari Airflow.", "Run identifier from Airflow."),
    "col.window_start": ("Waktu awal data yang diproses, termasuk waktu itu sendiri.", "Start of the processed data, inclusive."),
    "col.window_end": ("Waktu akhir data yang diproses, tidak termasuk waktu itu sendiri.", "End of the processed data, exclusive."),
    "col.started_at": ("Waktu batch dibuka.", "Time the batch was opened."),
    "col.finished_at": ("Waktu batch ditutup. Kosong bila run belum ditutup.", "Time the batch was closed. Empty when the run is not closed yet."),
    "col.duration_sec": ("Waktu selesai dikurangi waktu mulai.", "Finish time minus start time."),
    "col.running_age_sec": ("Waktu sekarang dikurangi waktu mulai, hanya untuk batch yang belum ditutup.", "Current time minus start time, only for batches that are not closed yet."),
    "col.status": ("Keadaan batch: sedang berjalan, sukses, atau gagal.", "State of the batch: running, success, or failed."),
    "col.dq_id": ("Nomor urut hasil cek kualitas data.", "Sequence number of the data quality check result."),
    "col.check_name": ("Nama cek kualitas data; nama teknisnya ada di dalam kurung.", "Name of the data quality check; its technical name is in brackets."),
    "col.table_name": ("Tabel yang diperiksa.", "Table being checked."),
    "col.severity": ("CRITICAL menghentikan run bila gagal; WARN hanya dicatat.", "CRITICAL stops the run when it fails; WARN is only logged."),
    "col.failed_rows": ("Jumlah baris yang tidak memenuhi cek.", "Number of rows that did not meet the check."),
    "col.passed": ("Lulus bila baris gagal tidak melewati batas cek.", "Pass when failed rows do not exceed the limit of the check."),
    "col.checked_at": ("Waktu hasil cek dicatat.", "Time the check result was recorded."),
    "pipeline.col_task": ("Nama task di DAG qb_daily, didahului nama grupnya.", "Task name in the qb_daily DAG, preceded by its group name."),
    "pipeline.col_function": ("Pekerjaan yang dilakukan task.", "Work done by the task."),
    "pipeline.col_input": ("Data yang dibaca task.", "Data read by the task."),
    "pipeline.col_output": ("Data yang ditulis task.", "Data written by the task."),
    "pipeline.col_batch": ("Nomor urut run ETL di audit.etl_batch.", "Sequence number of the ETL run in audit.etl_batch."),
    "pipeline.col_run_id": ("Identitas run dari Airflow.", "Run identifier from Airflow."),
    "pipeline.col_window": ("Tanggal data pertama sampai terakhir yang diproses batch.", "First to last data date processed by the batch."),
    "pipeline.col_status": ("Keadaan batch: sedang berjalan, sukses, atau gagal.", "State of the batch: running, success, or failed."),
    "pipeline.col_started": ("Waktu batch dibuka (WIB).", "Time the batch was opened (WIB)."),
    "pipeline.col_duration": ("Waktu selesai dikurangi waktu mulai. Kosong bila batch belum ditutup.", "Finish time minus start time. Empty when the batch is not closed yet."),
    "pipeline.col_fact_rows": (
        "Jumlah baris empat tabel fakta yang terakhir ditulis oleh batch itu. Baris yang ditulis ulang batch berikutnya berpindah ke batch tersebut.",
        "Rows of four fact tables last written by the batch. Rows rewritten by a later batch move to that batch.",
    ),
    "pipeline.col_quarantine": ("Jumlah baris sumber yang dikarantina batch itu.", "Number of source rows quarantined by the batch."),
    "pipeline.col_dimension": ("Kelompok cek menurut dimensi kualitas data DAMA.", "Check group based on the DAMA data quality dimensions."),
    "pipeline.col_check": ("Nama cek kualitas data; nama teknisnya ada di dalam kurung.", "Name of the data quality check; its technical name is in brackets."),
    "pipeline.col_table": ("Tabel yang diperiksa.", "Table being checked."),
    "pipeline.col_severity": ("CRITICAL menghentikan run bila gagal; WARN hanya dicatat.", "CRITICAL stops the run when it fails; WARN is only logged."),
    "pipeline.col_failed_rows": ("Jumlah baris yang tidak memenuhi cek.", "Number of rows that did not meet the check."),
    "pipeline.col_failed_runs": ("Jumlah run dengan cek ini tidak lulus, dibagi jumlah run yang menjalankannya.", "Runs in which the check did not pass, out of the runs that executed it."),
    "pipeline.col_result": ("Lulus, gagal, atau dicatat di karantina.", "Pass, fail, or logged in quarantine."),

    # =====================================================================
    # Halaman Sumber Data & Model
    # =====================================================================
    "sources.col_source": ("Sistem, file, atau API asal data.", "System, file, or API the data comes from."),
    "sources.col_kind": ("Internal atau eksternal, dan bentuk sumbernya.", "Internal or external, and the form of the source."),
    "sources.col_origin": ("Asli berarti data publik; simulasi berarti dibangkitkan untuk proyek ini.", "Real means public data; simulated means generated for this project."),
    "sources.col_provider": ("Pihak yang menyediakan data sumber ke QuantBerg.", "The party that supplies the source data to QuantBerg."),
    "sources.col_format": ("Format data saat diterima.", "Data format when received."),
    "sources.col_frequency": ("Seberapa sering sumber berubah.", "How often the source changes."),
    "sources.col_method": ("Cara ETL mengambil data dari sumber.", "How the ETL takes data from the source."),
    "sources.col_target": ("Tabel DW yang menerima data dari sumber.", "DW tables that receive data from the source."),
    "sources.col_fact": ("Tabel yang menyimpan kejadian atau posisi beserta angkanya.", "Table that stores events or positions with their numbers."),
    "sources.col_fact_type": ("Jenis tabel fakta menurut cara barisnya ditulis.", "Type of fact table by how its rows are written."),
    "sources.col_grain": ("Arti satu baris tabel.", "Meaning of one table row."),
    "sources.col_measures": ("Kolom angka utama pada tabel fakta.", "Main numeric columns of the fact table."),
    "sources.col_dims": ("Dimensi yang dirujuk kolom kunci tabel fakta.", "Dimensions referenced by the key columns of the fact table."),
    "sources.col_dim": ("Tabel yang menyimpan konteks untuk fakta, seperti nasabah atau tanggal.", "Table that stores context for facts, such as customer or date."),
    "sources.col_scd": ("Cara perubahan atribut dimensi disimpan.", "How changes of dimension attributes are stored."),
    "sources.col_dim_grain": ("Hal yang diwakili satu baris tabel.", "What one table row stands for."),
    "sources.col_mart": ("Tabel ringkasan yang dibaca aplikasi.", "Summary table read by the application."),
    "sources.col_readers": ("Peran yang punya hak baca ke tabel.", "Roles with read access to the table."),

    # =====================================================================
    # Halaman Proses ETL
    # =====================================================================
    "etl.col_output": ("Tabel yang ditulis pada tahap itu.", "Table written in the stage."),
    "etl.col_rows": ("Jumlah baris tabel saat ini, hasil count(*).", "Current number of table rows, from count(*)."),
    "etl.col_content": ("Arti satu baris tabel.", "Meaning of one table row."),
    "etl.col_code": ("Kode alasan baris sumber ditolak.", "Reason code for rejecting a source row."),
    "etl.col_source_table": ("Tabel staging yang diperiksa.", "Staging table being checked."),
    "etl.col_meaning": ("Kondisi yang membuat baris dikarantina.", "Condition that sends a row to quarantine."),
    "etl.col_check": ("Nama cek kualitas data; nama teknisnya ada di dalam kurung.", "Name of the data quality check; its technical name is in brackets."),
    "etl.col_stage": ("Task yang menjalankan cek.", "Task that runs the check."),
    "etl.col_severity": ("CRITICAL menghentikan run bila gagal; WARN hanya dicatat.", "CRITICAL stops the run when it fails; WARN is only logged."),
    "etl.col_table": ("Tabel yang diperiksa.", "Table being checked."),
    "etl.col_limit": ("Jumlah atau porsi baris gagal yang masih dianggap lulus.", "Number or share of failed rows that still counts as a pass."),

    # =====================================================================
    # Istilah grafik dan istilah umum
    # =====================================================================
    "term.aum": ("Assets under management: nilai pasar semua posisi nasabah. Di DW ini saldo kas tidak termasuk.", "Assets under management: market value of all customer positions. In this DW cash balances are not included."),
    "term.ihsg": ("Indeks Harga Saham Gabungan, indeks harga semua saham di Bursa Efek Indonesia.", "Indonesia's composite stock index, covering all stocks on the Indonesia Stock Exchange."),
    "term.p25": ("Persentil ke-25: 25% data berada di nilai ini atau di bawahnya.", "25th percentile: 25% of the data is at or below this value."),
    "term.p75": ("Persentil ke-75: 75% data berada di nilai ini atau di bawahnya.", "75th percentile: 75% of the data is at or below this value."),
    "term.median": ("Nilai tengah setelah data diurutkan.", "Middle value after the data is sorted."),
    "term.pp": ("Percentage point (poin persentase): selisih antara dua angka persen.", "Percentage point: the difference between two percentages."),
    "term.12b": ("Dihitung dari 12 data bulanan terakhir.", "Computed from the last 12 monthly records."),
    "term.sharpe": ("Imbal hasil di atas suku bunga acuan (BI-Rate) dibagi volatilitasnya.", "Return above the reference rate (BI-Rate) divided by its volatility."),
    "term.drawdown": ("Penurunan nilai dari titik tertinggi sebelumnya.", "Decline in value from an earlier highest point."),
    "term.panic_sell": ("Penanda hari dengan IHSG turun 3% atau lebih. Penanda ini tidak melihat jumlah order jual.", "Marker for days on which the IHSG fell by 3% or more. The marker does not look at the number of sell orders."),
    "term.m_plus": ("Bulan ke-n setelah bulan pendaftaran; M+0 adalah bulan pendaftaran.", "Month n after the registration month; M+0 is the registration month."),
    "term.override": ("Persetujuan nasabah untuk tetap membeli instrumen di atas batas profil risikonya.", "Customer consent to buy an instrument above their risk profile limit."),
    "term.structuring": (
        "Minimal 3 top-up berhasil dalam 7 hari, masing-masing di bawah Rp500 juta, dengan total Rp500 juta atau lebih.",
        "At least 3 successful top-ups within 7 days, each below Rp500 million, with a total of Rp500 million or more.",
    ),
    "term.pass_through": (
        "Top-up Rp100 juta atau lebih yang ditarik minimal 90% paling lambat 3 hari kalender kemudian, tanpa transaksi di antaranya.",
        "A top-up of Rp100 million or more of which at least 90% is withdrawn within 3 calendar days, with no trades in between.",
    ),
    "term.repeated_mismatch": (
        "Minimal 3 order beli di atas batas profil risiko oleh satu nasabah dalam satu bulan.",
        "At least 3 buy orders above the risk profile limit by one customer in one month.",
    ),
    "term.rls": ("Row Level Security: aturan database yang menyaring baris menurut peran pembaca.", "Row Level Security: a database rule that filters rows by the reader's role."),
    "term.batch": ("Satu run ETL untuk satu jendela data.", "One ETL run for one data window."),
    "term.window": ("Rentang waktu data yang diproses satu run. Awalnya termasuk, akhirnya tidak termasuk.", "Time range of data processed by one run. The start is inclusive and the end is exclusive."),
    "term.quarantine": ("Tempat baris sumber yang ditolak beserta alasannya, yaitu audit.dq_quarantine.", "Place for rejected source rows and their reasons, which is audit.dq_quarantine."),
    "term.severity": ("Tingkat cek kualitas data. CRITICAL yang gagal menghentikan run; WARN hanya dicatat.", "Level of a data quality check. A failed CRITICAL check stops the run; WARN is only logged."),
    "term.dama": ("Pengelompokan kualitas data: kelengkapan, konsistensi, validitas, ketepatan waktu, akurasi, dan keunikan.", "Grouping of data quality: completeness, consistency, validity, timeliness, accuracy, and uniqueness."),
    "term.dag": ("Directed acyclic graph: susunan task Airflow dengan urutan tanpa putaran.", "Directed acyclic graph: a set of Airflow tasks in an order without cycles."),
    "term.scd1": ("Slowly changing dimension tipe 1: nilai lama ditimpa nilai baru.", "Slowly changing dimension type 1: the old value is overwritten by the new one."),
    "term.scd2": ("Slowly changing dimension tipe 2: perubahan disimpan sebagai baris versi baru dengan masa berlaku.", "Slowly changing dimension type 2: a change is stored as a new version row with a validity period."),
    "term.surrogate_key": ("Kunci angka buatan DW yang menggantikan kunci dari sistem sumber.", "Numeric key made by the DW that replaces the key from the source system."),
    "term.junk_dim": ("Dimensi yang menggabungkan beberapa kode atau penanda bernilai sedikit menjadi satu tabel.", "Dimension that combines several low-cardinality codes or flags into one table."),
    "term.transaction_fact": ("Fakta dengan satu baris untuk satu kejadian.", "Fact with one row per event."),
    "term.periodic_snapshot": ("Fakta dengan satu baris untuk satu keadaan pada setiap periode.", "Fact with one row per state in each period."),
    "term.accumulating_snapshot": ("Fakta dengan satu baris per proses yang diperbarui setiap kali proses mencapai tahap berikutnya.", "Fact with one row per process that is updated each time the process reaches the next step."),
    "term.galaxy": ("Model dengan beberapa tabel fakta yang memakai dimensi bersama.", "Model with several fact tables that share dimensions."),
    "term.pk_fk": ("PK (primary key) mengenali satu baris; FK (foreign key) merujuk ke PK tabel lain.", "PK (primary key) identifies one row; FK (foreign key) refers to the PK of another table."),
    "term.upsert": ("Menambah baris baru atau memperbarui baris yang kuncinya sudah ada (INSERT … ON CONFLICT DO UPDATE).", "Inserts a new row or updates the row whose key already exists (INSERT … ON CONFLICT DO UPDATE)."),
    "term.mview": ("Hasil query yang disimpan sebagai tabel dan dihitung ulang saat di-refresh.", "Query result stored like a table and recomputed when refreshed."),
    "term.unknown_row": ("Baris dimensi dengan kunci -1 untuk fakta yang konteksnya tidak ditemukan.", "Dimension row with key -1 for facts whose context was not found."),
    "term.carry_forward": ("Mengisi hari bursa tanpa harga atau kurs dengan nilai terakhir yang tersedia, lalu memberi penanda.", "Filling a trading day without a price or rate with the last available value and flagging it."),
}


# ---------------------------------------------------------------------------
# Kolom tabel detail (urutan = kolom hasil query di qb/app/data.py)
# ---------------------------------------------------------------------------

DETAIL_COLUMNS: dict[str, tuple[str, ...]] = {
    "mart.executive_monthly": (
        "month_end_date_key", "aum_idr", "aum_usd", "usd_idr", "investors", "active_customers",
        "registered_customers", "net_cash_flow_idr", "fee_revenue_idr",
    ),
    "mart.brokerage_daily": (
        "full_date", "asset_class", "channel_group", "side", "reject_reason", "orders", "filled_orders",
        "rejected_orders", "canceled_orders", "filled_value_idr", "avg_lag_settle_days",
    ),
    "mart.portfolio_performance": (
        "month_end_date_key", "risk_profile", "customers", "return_m_p25", "return_m_median", "return_m_p75",
        "share_positive", "sharpe_12m_median", "drawdown_median", "ihsg_return_m",
    ),
    "mart.risk_concentration": (
        "month_end_date_key", "symbol", "asset_class", "sector", "market_value_idr", "share_of_aum", "holders",
        "rank_in_month", "vol_annualized",
    ),
    "mart.customer_concentration": (
        "month_end_date_key", "risk_profile", "customers", "customers_over_50pct", "share_over_50pct",
    ),
    "mart.portfolio_performance_customer": (
        "month_end_date_key", "customer_id", "mv_begin", "mv_end", "net_flow_idr", "return_m", "return_12m",
        "sharpe_12m", "vol_12m_annualized", "drawdown_from_12m_peak",
    ),
    "mart.compliance_alerts": (
        "alert_id", "alert_date", "rule_code", "sensitivity", "customer_id", "amount_idr", "detail",
    ),
    "mart.compliance_alert_summary": ("year_month", "rule_code", "alerts", "customers"),
    "mart.suitability_mismatch": (
        "year_month", "risk_profile", "asset_class", "instrument_risk_level", "buy_orders", "mismatch_orders",
        "mismatch_with_override", "mismatch_value_idr",
    ),
    "mart.fee_revenue": (
        "year_month", "asset_class", "side", "channel_group", "promo_code", "trades", "gross_value_idr",
        "fee_actual_idr", "fee_expected_idr", "fee_waived_idr", "fee_variance_idr", "trades_with_variance", "tax_idr",
    ),
    "mart.promo_uplift": (
        "year_month", "promo_codes", "is_promo_month", "new_customers", "orders", "active_customers",
        "orders_per_active", "fee_waived_idr",
    ),
    "mart.churn_cohort": (
        "cohort_month", "activity_month", "months_since_signup", "active_customers", "cohort_size", "retention_rate",
    ),
    "mart.market_daily": (
        "full_date", "ihsg_close", "ihsg_return", "orders", "sell_orders", "sell_ratio", "net_cash_flow_idr",
        "is_panic_day",
    ),
    "mart.trade_cube_daily": (
        "symbol", "asset_class", "sector", "channel_group", "side", "trades", "units", "gross_value_idr", "fee_idr",
    ),
    "audit.dq_result": (
        "dq_id", "batch_id", "check_name", "table_name", "severity", "failed_rows", "passed", "checked_at",
    ),
    "audit.etl_batch": (
        "batch_id", "dag_id", "run_id", "window_start", "window_end", "started_at", "finished_at", "duration_sec",
        "running_age_sec", "status",
    ),
}

# Butir B4: kolom teks (dan tanggal) yang disebut di bawah kotak pencarian
SEARCH_COLUMNS: dict[str, tuple[str, ...]] = {
    "mart.brokerage_daily": ("full_date", "asset_class", "channel_group", "side", "reject_reason"),
    "mart.portfolio_performance": ("month_end_date_key", "risk_profile"),
    "mart.risk_concentration": ("month_end_date_key", "symbol", "asset_class", "sector"),
    "mart.customer_concentration": ("month_end_date_key", "risk_profile"),
    "mart.portfolio_performance_customer": ("month_end_date_key", "customer_id"),
    "mart.compliance_alerts": ("alert_date", "rule_code", "sensitivity", "customer_id", "detail"),
    "mart.compliance_alert_summary": ("year_month", "rule_code"),
    "mart.suitability_mismatch": ("year_month", "risk_profile", "asset_class"),
    "mart.fee_revenue": ("year_month", "asset_class", "side", "channel_group", "promo_code"),
    "mart.churn_cohort": ("cohort_month", "activity_month"),
    "mart.market_daily": ("full_date", "is_panic_day"),
    "mart.trade_cube_daily": ("symbol", "asset_class", "sector", "channel_group", "side"),
    "audit.dq_result": ("check_name", "table_name", "severity", "passed", "checked_at"),
    "audit.etl_batch": ("dag_id", "run_id", "status", "window_start", "window_end", "started_at", "finished_at"),
}


def search_column_labels(table: str, lang: str) -> list[str]:
    return [t(f"col.{c}", lang=lang) for c in SEARCH_COLUMNS[table]]


# ---------------------------------------------------------------------------
# Istilah per varian halaman
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PageGlossary:
    kpis: tuple[str, ...] = ()
    columns: tuple[str, ...] = ()       # kunci tambahan di luar tabel detail (mis. overview.col_status)
    details: tuple[str, ...] = ()       # tabel yang semua kolomnya tampil (badan halaman atau dropdown detail)
    terms: tuple[str, ...] = ()
    variants: tuple[str, ...] = ()      # "col.x#varian" yang menggantikan definisi umum "col.x"


_SOURCES_COLS = tuple(
    f"sources.col_{c}"
    for c in (
        "source", "kind", "origin", "provider", "format", "frequency", "method", "target", "fact", "fact_type", "grain",
        "measures", "dims", "dim", "dim_grain", "scd", "mart", "readers",
    )
)
_ETL_COLS = tuple(
    f"etl.col_{c}"
    for c in ("output", "content", "rows", "code", "source_table", "meaning", "check", "table", "severity", "stage", "limit")
)
_PIPELINE_COLS = tuple(
    f"pipeline.col_{c}"
    for c in (
        "task", "function", "input", "output", "batch", "run_id", "window", "status", "started", "duration",
        "fact_rows", "quarantine", "dimension", "check", "table", "severity", "failed_rows", "failed_runs", "result",
    )
)
_EXEC_KPIS = ("overview.kpi_aum", "overview.kpi_active_customers", "overview.kpi_fee_revenue", "overview.kpi_net_cash")
_PERF_TERMS = ("term.ihsg", "term.p25", "term.p75", "term.median", "term.pp", "term.12b", "term.sharpe", "term.drawdown")
_MARKET_KPIS = ("market.kpi_ihsg_close", "market.kpi_panic_days", "market.kpi_avg_sell_ratio", "market.kpi_net_cash")
_CONC_KPIS = ("portfolio.kpi_total_aum", "portfolio.kpi_top_share", "portfolio.kpi_over50_pct", "portfolio.kpi_avg_vol")
_COMP_KPIS = (
    "compliance.kpi_total_alerts", "compliance.kpi_affected_customers", "compliance.kpi_alert_amount",
    "compliance.kpi_mismatch_orders",
)

PAGE_GLOSSARY: dict[str, PageGlossary] = {
    "overview_exec": PageGlossary(
        kpis=_EXEC_KPIS,
        columns=("col.year_month",),
        details=("mart.executive_monthly", "mart.brokerage_daily"),
        terms=("term.aum", "term.pp"),
        variants=("col.full_date#order",),
    ),
    "overview_finance": PageGlossary(
        kpis=_EXEC_KPIS,
        columns=("col.year_month",),
        details=("mart.executive_monthly",),
        terms=("term.aum", "term.pp"),
    ),
    "overview_ops": PageGlossary(
        kpis=("overview.kpi_total_orders", "overview.kpi_rejected_share", "overview.kpi_filled_value", "overview.kpi_settle_lag"),
        columns=("overview.col_status", "overview.col_count", "overview.col_share"),
        details=("mart.brokerage_daily",),
        terms=("term.pp",),
        variants=("col.full_date#order",),
    ),
    "portfolio_perf": PageGlossary(
        kpis=("portfolio.kpi_customers", "portfolio.kpi_median_return", "portfolio.kpi_median_sharpe", "portfolio.kpi_positive_share"),
        details=("mart.portfolio_performance",),
        terms=_PERF_TERMS,
        variants=("col.customers#performance",),
    ),
    "portfolio_conc_risk": PageGlossary(
        kpis=_CONC_KPIS,
        details=("mart.risk_concentration", "mart.customer_concentration"),
        terms=("term.aum", "term.pp"),
        variants=("col.customers#concentration",),
    ),
    "portfolio_conc_comp": PageGlossary(
        kpis=_CONC_KPIS,
        details=("mart.risk_concentration", "mart.customer_concentration", "mart.portfolio_performance_customer"),
        terms=("term.aum", "term.pp", "term.12b", "term.sharpe", "term.drawdown"),
        variants=("col.customers#concentration",),
    ),
    "compliance_comp": PageGlossary(
        kpis=_COMP_KPIS,
        details=("mart.compliance_alerts", "mart.compliance_alert_summary", "mart.suitability_mismatch"),
        terms=("term.structuring", "term.pass_through", "term.repeated_mismatch", "term.override", "term.rls"),
        variants=("col.customers#alerts", "col.sensitivity#compliance", "col.amount_idr#compliance"),
    ),
    # Peran Risiko: tanpa definisi aturan AML (hanya aturan yang alert-nya terlihat)
    "compliance_risk": PageGlossary(
        kpis=_COMP_KPIS,
        details=("mart.compliance_alerts", "mart.compliance_alert_summary", "mart.suitability_mismatch"),
        terms=("term.repeated_mismatch", "term.override", "term.rls"),
        variants=("col.customers#alerts",),
    ),
    "fee_finance": PageGlossary(
        kpis=("fee.kpi_fee_actual", "fee.kpi_fee_waived", "fee.kpi_fee_variance", "fee.kpi_variance_trades"),
        details=("mart.fee_revenue",),
    ),
    "fee_marketing": PageGlossary(
        kpis=("fee.kpi_new_customers", "fee.kpi_orders_per_active", "fee.kpi_promo_months", "fee.kpi_retention_m3"),
        details=("mart.promo_uplift", "mart.churn_cohort"),
        terms=("term.m_plus",),
        variants=("col.active_customers#marketing",),
    ),
    "market_cube": PageGlossary(
        kpis=_MARKET_KPIS,
        columns=("market.col_buy_value", "market.col_sell_value"),
        details=("mart.market_daily", "mart.trade_cube_daily"),
        terms=("term.ihsg", "term.panic_sell", "term.pp"),
        variants=("col.full_date#market",),
    ),
    "market_panic": PageGlossary(
        kpis=_MARKET_KPIS,
        columns=("market.col_day_type", "market.col_days", "market.col_avg_orders", "market.col_avg_net_cash"),
        details=("mart.market_daily",),
        terms=("term.ihsg", "term.panic_sell", "term.pp"),
        variants=("col.full_date#market", "col.sell_ratio#compare"),
    ),
    "pipeline": PageGlossary(
        kpis=("pipeline.kpi_success", "pipeline.kpi_crit", "pipeline.kpi_lag", "pipeline.kpi_quarantine"),
        columns=_PIPELINE_COLS,
        details=("audit.dq_result", "audit.etl_batch"),
        terms=("term.batch", "term.window", "term.quarantine", "term.severity", "term.dama", "term.dag"),
    ),
    "sources": PageGlossary(
        columns=_SOURCES_COLS,
        terms=(
            "term.pk_fk", "term.galaxy", "term.transaction_fact", "term.periodic_snapshot",
            "term.accumulating_snapshot", "term.scd1", "term.scd2", "term.surrogate_key", "term.junk_dim",
            "term.mview", "term.rls",
        ),
    ),
    "etl_process": PageGlossary(
        columns=_ETL_COLS,
        terms=(
            "term.window", "term.batch", "term.dag", "term.quarantine", "term.severity", "term.upsert",
            "term.carry_forward", "term.scd1", "term.scd2", "term.surrogate_key", "term.unknown_row", "term.junk_dim",
            "term.transaction_fact", "term.periodic_snapshot", "term.accumulating_snapshot", "term.mview", "term.rls",
        ),
    ),
}


@dataclass(frozen=True)
class GlossaryEntry:
    key: str
    label: str
    definition: str


def _entries(keys: Iterable[str], variants: dict[str, str], lang: str, seen: set[tuple[str, str]]) -> list[GlossaryEntry]:
    out: list[GlossaryEntry] = []
    idx = 1 if lang == "en" else 0
    for key in keys:
        use = variants.get(key, key)
        label = t(key, lang=lang)
        definition = GLOSSARY[use][idx]
        if (label, definition) in seen:      # label dan definisi sama (mis. "Status") cukup sekali
            continue
        seen.add((label, definition))
        out.append(GlossaryEntry(key=use, label=label, definition=definition))
    return out


def glossary_sections(page: str, lang: str) -> list[tuple[str, list[GlossaryEntry]]]:
    """Istilah satu varian halaman, urut: KPI, kolom tabel, istilah grafik (butir C4). Nama tabel menyusul di UI."""
    spec = PAGE_GLOSSARY[page]
    variants = {v.split("#", 1)[0]: v for v in spec.variants}
    col_keys = [f"col.{c}" for tbl in spec.details for c in DETAIL_COLUMNS[tbl]]
    seen: set[tuple[str, str]] = set()
    sections = [
        ("glossary.group_kpi", _entries(spec.kpis, variants, lang, seen)),
        ("glossary.group_columns", _entries([*col_keys, *spec.columns], variants, lang, seen)),
        ("glossary.group_terms", _entries(spec.terms, variants, lang, seen)),
    ]
    return [(title, entries) for title, entries in sections if entries]
