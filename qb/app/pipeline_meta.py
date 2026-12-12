"""Metadata statis pipeline harian `qb_daily` untuk halaman "Pipeline & ETL" (Perbaikan 12 butir 5).

Urutan dan nama task diambil dari dags/qb_daily.py. Aplikasi tidak mengimpor Airflow; daftar ini
disalin statis dan dijaga oleh tes (tests/test_app_fix12.py) yang mem-parse DAG dan gagal bila nama
atau urutan task berbeda. Modul ini tidak mengimpor streamlit.
"""
from __future__ import annotations

from dataclasses import dataclass

DAG_ID = "qb_daily"
SCHEDULE_CRON = "0 19 * * *"
SCHEDULE_TZ = "WIB"
CATCHUP = False
MAX_ACTIVE_RUNS = 1
RETRIES = 2
RETRY_DELAY_MIN = 10
STUCK_AFTER_HOURS = 2  # batch RUNNING lebih dari 2 jam ditandai "perlu dicek"


@dataclass(frozen=True)
class PipelineTask:
    group: str                   # task_group Airflow ("" bila di luar grup)
    task_id: str                 # nama fungsi @task di DAG
    code: str                    # fungsi Python / file SQL yang dijalankan
    function: tuple[str, str]    # satu kalimat fungsi (ID, EN)
    input: tuple[str, str]       # masukan (ID, EN)
    output: tuple[str, str]      # keluaran (ID, EN)

    @property
    def full_id(self) -> str:
        return f"{self.group}.{self.task_id}" if self.group else self.task_id

    def text(self, field: str, lang: str) -> str:
        pair = getattr(self, field)
        return pair[1] if lang == "en" else pair[0]


PIPELINE_TASKS: tuple[PipelineTask, ...] = (
    PipelineTask(
        "", "resolve_window", "qb.etl.tasks.window_for",
        ("Menentukan jendela tanggal yang diproses (00.00 s.d. 00.00 WIB hari berikutnya).",
         "Determines the date window to process (00:00 to 00:00 WIB the next day)."),
        ("Tanggal jadwal atau param run_date", "Scheduled date or run_date param"),
        ("Jendela d, ws, we, price_from", "Window d, ws, we, price_from"),
    ),
    PipelineTask(
        "pasar", "fetch_prices", "qb.market.daily.fetch_prices_for",
        ("Mengunduh harga saham dan IHSG lima hari terakhir dari API.",
         "Downloads the last five days of stock and IHSG prices from the API."),
        ("API yfinance", "yfinance API"),
        ("data/raw/prices/daily/<d>.csv", "data/raw/prices/daily/<d>.csv"),
    ),
    PipelineTask(
        "pasar", "fetch_fx", "qb.market.daily.fetch_fx_for",
        ("Mengunduh kurs USD/IDR dari API.", "Downloads the USD/IDR rate from the API."),
        ("API Frankfurter v1", "Frankfurter v1 API"),
        ("data/raw/fx/daily/<d>.csv", "data/raw/fx/daily/<d>.csv"),
    ),
    PipelineTask(
        "simulasi_aplikasi", "append_nav", "qb.market.daily.append_nav",
        ("SIMULASI: menulis file NAB harian tiga manajer investasi.",
         "SIMULATION: writes the daily NAV files of three fund managers."),
        ("Harga hari d (IHSG)", "Day-d prices (IHSG)"),
        ("data/raw/nav/ (format ARK, BNT, LTR)", "data/raw/nav/ (ARK, BNT, LTR formats)"),
    ),
    PipelineTask(
        "simulasi_aplikasi", "simulate_oltp_day", "qb.generator.daily.run",
        ("SIMULASI: membangkitkan transaksi satu hari di database aplikasi.",
         "SIMULATION: generates one day of transactions in the application database."),
        ("Generator transaksi", "Transaction generator"),
        ("OLTP ops.*", "OLTP ops.*"),
    ),
    PipelineTask(
        "etl", "open_batch", "qb.etl.tasks.open_batch",
        ("Membuka batch baru berstatus RUNNING.", "Opens a new batch with RUNNING status."),
        ("Jendela run, run_id Airflow", "Run window, Airflow run_id"),
        ("audit.etl_batch", "audit.etl_batch"),
    ),
    PipelineTask(
        "etl", "extract_oltp", "qb.extract.oltp.extract_oltp",
        ("Menyalin baris OLTP yang berubah di jendela run, data pribadi disamarkan.",
         "Copies OLTP rows changed within the run window, with personal data masked."),
        ("OLTP ops.* (login baca-saja)", "OLTP ops.* (read-only login)"),
        ("stg.* (11 tabel)", "stg.* (11 tables)"),
    ),
    PipelineTask(
        "etl", "load_files", "qb.extract.files",
        ("Memuat file harga, NAB, kurs, dan master_reference.xlsx ke staging.",
         "Loads price, NAV, FX files and master_reference.xlsx into staging."),
        ("data/raw/*, data/reference/master_reference.xlsx", "data/raw/*, data/reference/master_reference.xlsx"),
        ("stg.prices, stg.nav, stg.fx, stg.ref_*", "stg.prices, stg.nav, stg.fx, stg.ref_*"),
    ),
    PipelineTask(
        "etl", "stg_to_int", "sql/etl/10_stg_to_int.sql",
        ("Membersihkan dan menstandarkan data; baris tidak valid dikarantina.",
         "Cleans and standardizes data; invalid rows are quarantined."),
        ("stg.*", "stg.*"),
        ("int.*, audit.dq_quarantine", "int.*, audit.dq_quarantine"),
    ),
    PipelineTask(
        "etl", "dq_checks", "qb.dq.checks (tahap post_int)",
        ("Menjalankan cek kualitas data; CRITICAL gagal menghentikan run.",
         "Runs data quality checks; a failed CRITICAL check stops the run."),
        ("int.*", "int.*"),
        ("audit.dq_result", "audit.dq_result"),
    ),
    PipelineTask(
        "etl", "dims", "sql/etl/20_dims.sql",
        ("Memperbarui dimensi, termasuk riwayat SCD2 nasabah dan instrumen.",
         "Updates dimensions, including SCD2 history for customers and instruments."),
        ("int.*", "int.*"),
        ("edw.dim_*", "edw.dim_*"),
    ),
    PipelineTask(
        "etl", "facts", "sql/etl/30_facts.sql",
        ("Memuat tabel fakta dengan surrogate key dimensi.", "Loads fact tables with dimension surrogate keys."),
        ("int.*, edw.dim_*", "int.*, edw.dim_*"),
        ("edw.fact_order, fact_trade, fact_cash_movement, fact_market_price_daily, fact_fx_daily",
         "edw.fact_order, fact_trade, fact_cash_movement, fact_market_price_daily, fact_fx_daily"),
    ),
    PipelineTask(
        "etl", "portfolio_snapshot", "sql/etl/40_portfolio_month.sql",
        ("Menghitung posisi portofolio akhir bulan per nasabah dan instrumen.",
         "Computes month-end portfolio positions per customer and instrument."),
        ("edw.fact_trade, harga", "edw.fact_trade, prices"),
        ("edw.fact_portfolio_monthly", "edw.fact_portfolio_monthly"),
    ),
    PipelineTask(
        "etl", "refresh_marts", "sql/etl/50_refresh_marts.sql",
        ("Membangun ulang mart per divisi, termasuk alert kepatuhan.",
         "Rebuilds the per-division marts, including compliance alerts."),
        ("edw.*", "edw.*"),
        ("mart.* (tabel dan materialized view)", "mart.* (tables and materialized views)"),
    ),
    PipelineTask(
        "etl", "export_csv", "qb.etl.tasks.export_csv",
        ("Mengekspor mart agregat ke CSV untuk Tableau, tanpa data level nasabah.",
         "Exports aggregate marts to CSV for Tableau, without customer-level data."),
        ("mart.*", "mart.*"),
        ("exports/tableau/*.csv", "exports/tableau/*.csv"),
    ),
    PipelineTask(
        "etl", "close_batch", "qb.etl.tasks.close_batch",
        ("Menjalankan cek tahap akhir, mencatat jumlah karantina, lalu menandai batch SUCCESS.",
         "Runs final-stage checks, records quarantine counts, then marks the batch SUCCESS."),
        ("edw.*, audit.dq_quarantine", "edw.*, audit.dq_quarantine"),
        ("audit.dq_result, audit.etl_batch (row_counts, SUCCESS)",
         "audit.dq_result, audit.etl_batch (row_counts, SUCCESS)"),
    ),
)

# Dependensi antartask sesuai wiring DAG:
#   w = resolve_window(); p >> s >> e; append_nav >> simulate_oltp_day;
#   open_batch -> [extract_oltp, load_files] >> stg_to_int >> dq_checks >> dims >> facts
#   >> portfolio_snapshot >> refresh_marts >> export_csv >> close_batch
PIPELINE_EDGES: tuple[tuple[str, str], ...] = (
    ("resolve_window", "pasar.fetch_prices"),
    ("resolve_window", "pasar.fetch_fx"),
    ("pasar.fetch_prices", "simulasi_aplikasi.append_nav"),
    ("pasar.fetch_fx", "simulasi_aplikasi.append_nav"),
    ("simulasi_aplikasi.append_nav", "simulasi_aplikasi.simulate_oltp_day"),
    ("simulasi_aplikasi.simulate_oltp_day", "etl.open_batch"),
    ("etl.open_batch", "etl.extract_oltp"),
    ("etl.open_batch", "etl.load_files"),
    ("etl.extract_oltp", "etl.stg_to_int"),
    ("etl.load_files", "etl.stg_to_int"),
    ("etl.stg_to_int", "etl.dq_checks"),
    ("etl.dq_checks", "etl.dims"),
    ("etl.dims", "etl.facts"),
    ("etl.facts", "etl.portfolio_snapshot"),
    ("etl.portfolio_snapshot", "etl.refresh_marts"),
    ("etl.refresh_marts", "etl.export_csv"),
    ("etl.export_csv", "etl.close_batch"),
)

GROUP_LABELS: dict[str, str] = {
    "pasar": "pasar (API)",
    "simulasi_aplikasi": "simulasi_aplikasi (SIMULASI)",
    "etl": "etl",
}


def _dot_id(full_id: str) -> str:
    return full_id.replace(".", "__")


# Perbaikan 12b F-06: tata letak diagram saja (urutan task & edge DAG tidak berubah).
# Klaster ditumpuk atas -> bawah; task berurutan di dalam klaster dibuat satu baris (rank=same)
# agar diagram sempit dan label tetap terbaca (>= 11 px) di lebar 1024 px.
DOT_SAME_RANK_ROWS: tuple[tuple[str, ...], ...] = (
    ("simulasi_aplikasi.append_nav", "simulasi_aplikasi.simulate_oltp_day"),
    ("etl.stg_to_int", "etl.dq_checks", "etl.dims", "etl.facts"),
    ("etl.portfolio_snapshot", "etl.refresh_marts", "etl.export_csv", "etl.close_batch"),
)


def build_pipeline_dot(fg: str, muted: str, border: str, accent: str, bg_node: str) -> str:
    """DOT diagram task DAG, dikelompokkan per task_group dan ditumpuk vertikal. Warna dari palet tema."""
    lines = [
        "digraph qb_daily {",
        '  graph [rankdir=TB, newrank=true, bgcolor="transparent", nodesep=0.22, ranksep=0.28, '
        'fontname="Helvetica"];',
        f'  node [shape=box, style="rounded,filled", fillcolor="{bg_node}", color="{border}", '
        f'fontcolor="{fg}", fontname="Helvetica", fontsize=11, height=0.3, margin="0.10,0.04"];',
        f'  edge [color="{muted}", arrowsize=0.6];',
    ]
    groups: dict[str, list[PipelineTask]] = {}
    for task in PIPELINE_TASKS:
        groups.setdefault(task.group, []).append(task)
    for group, tasks in groups.items():
        if group:
            lines.append(f"  subgraph cluster_{group} {{")
            lines.append(
                f'    label="{GROUP_LABELS.get(group, group)}"; labeljust=l; fontcolor="{muted}"; fontsize=11; '
                f'style="rounded,dashed"; color="{border}";'
            )
            indent = "    "
        else:
            indent = "  "
        for task in tasks:
            extra = f', color="{accent}", penwidth=1.6' if task.task_id == "dq_checks" else ""
            lines.append(f'{indent}{_dot_id(task.full_id)} [label="{task.task_id}"{extra}];')
        ids = {task.full_id for task in tasks}
        for row in DOT_SAME_RANK_ROWS:
            if set(row) <= ids:
                lines.append(f"{indent}{{ rank=same; {'; '.join(_dot_id(r) for r in row)}; }}")
        if group:
            lines.append("  }")
    for src, dst in PIPELINE_EDGES:
        lines.append(f"  {_dot_id(src)} -> {_dot_id(dst)};")
    lines.append("}")
    return "\n".join(lines)


# =========================================================================
# Dimensi kualitas data (DAMA) untuk check di qb/dq/checks.py
# =========================================================================

DQ_DIMENSIONS: tuple[str, ...] = (
    "completeness",
    "consistency",
    "validity",
    "timeliness",
    "accuracy",
    "uniqueness",
    "other",
)

DQ_CHECK_DIMENSION: dict[str, str] = {
    "recon_orders": "completeness",
    "recon_trades": "completeness",
    "recon_cash": "completeness",
    "ihsg_missing_weekday": "completeness",
    "fact_vs_int_orders": "consistency",
    "unknown_customer_share": "consistency",
    "unknown_channel_share": "consistency",
    "unknown_cash_profile_share": "consistency",
    "invalid_email": "validity",
    "negative_units": "validity",
    "quarantine_by_reason": "validity",
    "price_stale_3d": "timeliness",
    "price_estimated_today": "accuracy",
    # Perbaikan 12b butir 4: tiga cek versi LAMA yang sudah tidak ada di qb/dq/checks.py tetapi
    # masih tercatat di riwayat audit.dq_result. Dipetakan agar tidak jatuh ke "Lainnya".
    "order_punya_nasabah": "consistency",
    "trade_punya_order": "consistency",
    "harga_trade_positif": "validity",
}

# Kode alasan karantina yang menandai duplikat (Uniqueness). Ditulis close_batch ke
# audit.etl_batch.row_counts sebagai "quarantine.<KODE>".
DUPLICATE_QUARANTINE_CODES: tuple[str, ...] = ("DUPLICATE_ROW", "DUPLICATE_POSTING")


def dq_dimension_for(check_name: str) -> str:
    """Dimensi DAMA untuk nama check; check tak dikenal (mis. check lama) -> 'other'."""
    name = str(check_name or "").strip()
    if name in DQ_CHECK_DIMENSION:
        return DQ_CHECK_DIMENSION[name]
    base, _, reason = name.partition(".")
    if base == "quarantine_by_reason":
        return "uniqueness" if reason in DUPLICATE_QUARANTINE_CODES else "validity"
    return "other"
