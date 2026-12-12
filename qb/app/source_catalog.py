"""Katalog sumber data dan alur lapisan DW untuk halaman "Sumber Data & Model" (Perbaikan 12 butir 6).

Isi statis dikutip dari laporan (Tabel 24 dan 25), lalu kolom "Masuk ke" dicocokkan dengan kode ETL
(qb/extract/, sql/etl/). Perbedaan terhadap laporan ditandai komentar "# kode:". Nama sheet Excel
diambil dari data/reference/master_reference.xlsx. Modul ini tidak membaca data nasabah dan tidak
mengimpor streamlit. Setiap teks berupa pasangan (ID, EN).
"""
from __future__ import annotations

from dataclasses import dataclass

Text = tuple[str, str]


def pick(text: Text, lang: str) -> str:
    return text[1] if lang == "en" else text[0]


@dataclass(frozen=True)
class SourceEntry:
    source: Text
    kind: Text
    origin: Text      # Asli / Simulasi
    provider: Text    # Penyedia, sama dengan laporan Tabel 24
    fmt: Text
    frequency: Text
    method: Text      # Cara ambil
    target: Text      # Masuk ke


SOURCE_CATALOG: tuple[SourceEntry, ...] = (
    SourceEntry(
        source=("qb_oltp (12 tabel operasional)", "qb_oltp (12 operational tables)"),
        kind=("Internal, OLTP", "Internal, OLTP"),
        origin=("Simulasi (generator)", "Simulated (generator)"),
        provider=("Tim TI (DBA)", "IT team (DBA)"),
        fmt=("PostgreSQL 16", "PostgreSQL 16"),
        frequency=("Harian", "Daily"),
        method=(
            "SELECT per jendela updated_at, role baca-saja, data pribadi disamarkan",
            "SELECT per updated_at window, read-only role, personal data masked",
        ),
        # kode: sql/etl/20_dims.sql juga memuat dim_instrument, dim_channel, dim_promotion dari OLTP
        target=(
            "stg → int → fact_order, fact_trade, fact_cash_movement, dim_customer "
            "(juga dim_instrument, dim_channel, dim_promotion)",
            "stg → int → fact_order, fact_trade, fact_cash_movement, dim_customer "
            "(also dim_instrument, dim_channel, dim_promotion)",
        ),
    ),
    SourceEntry(
        source=(
            "master_reference.xlsx (tarif fee, matriks risiko, BI-Rate)",
            "master_reference.xlsx (fee schedule, risk matrix, BI-Rate)",
        ),
        kind=("Internal, Excel", "Internal, Excel"),
        origin=(
            "Asli (tarif dan BI-Rate publik), asumsi untuk matriks risiko",
            "Real (public fee schedule and BI-Rate), assumed risk matrix",
        ),
        provider=("CFO (fee), CRO (matriks risiko)", "CFO (fees), CRO (risk matrix)"),
        fmt=(
            "XLSX, 3 sheet: bi_rate, fee_schedule, risk_profile_matrix",
            "XLSX, 3 sheets: bi_rate, fee_schedule, risk_profile_matrix",
        ),
        frequency=("Saat ada perubahan", "When changed"),
        method=("pandas read_excel", "pandas read_excel"),
        target=(
            "int.ref_fee_schedule, int.ref_risk_matrix, int.ref_bi_rate",
            "int.ref_fee_schedule, int.ref_risk_matrix, int.ref_bi_rate",
        ),
    ),
    SourceEntry(
        source=("File NAB reksa dana (ARK, BNT, LTR)", "Mutual fund NAV files (ARK, BNT, LTR)"),
        kind=("Eksternal mitra, CSV", "External partner, CSV"),
        origin=("Simulasi", "Simulated"),
        provider=("Manajer investasi (ARK, BNT, LTR)", "Investment managers (ARK, BNT, LTR)"),
        fmt=("CSV, 3 format berbeda", "CSV, 3 different formats"),
        frequency=("Harian", "Daily"),
        method=("Parser per manajer investasi", "Parser per fund manager"),
        target=("fact_market_price_daily", "fact_market_price_daily"),
    ),
    SourceEntry(
        source=("Harga saham dan IHSG", "Stock prices and IHSG"),
        kind=("Eksternal, API → CSV", "External, API → CSV"),
        origin=("Asli", "Real"),
        provider=("Yahoo Finance (lewat yfinance)", "Yahoo Finance (via yfinance)"),
        fmt=("CSV dari yfinance", "CSV from yfinance"),
        frequency=("Harian (hari bursa)", "Daily (trading days)"),
        method=("yfinance, simpan ke data/raw/prices", "yfinance, saved to data/raw/prices"),
        target=("fact_market_price_daily", "fact_market_price_daily"),
    ),
    SourceEntry(
        source=("Kurs USD/IDR", "USD/IDR exchange rate"),
        kind=("Eksternal, REST API", "External, REST API"),
        origin=("Asli", "Real"),
        provider=("Frankfurter (kurs acuan ECB)", "Frankfurter (ECB reference rates)"),
        fmt=("JSON → CSV", "JSON → CSV"),
        frequency=("Hari kerja", "Working days"),
        method=("Frankfurter v1", "Frankfurter v1"),
        target=("fact_fx_daily", "fact_fx_daily"),
    ),
)

# Kolom tabel katalog: (atribut SourceEntry, kunci i18n judul kolom)
CATALOG_COLUMNS: tuple[tuple[str, str], ...] = (
    ("source", "sources.col_source"),
    ("kind", "sources.col_kind"),
    ("origin", "sources.col_origin"),
    ("provider", "sources.col_provider"),
    ("fmt", "sources.col_format"),
    ("frequency", "sources.col_frequency"),
    ("method", "sources.col_method"),
    ("target", "sources.col_target"),
)

# Satu kalimat fungsi per lapisan (di bawah diagram arsitektur)
LAYERS: tuple[tuple[str, Text], ...] = (
    ("stg", ("salinan mentah.", "raw copy.")),
    ("int", ("pembersihan dan standardisasi.", "cleansing and standardization.")),
    ("edw", ("fakta dan dimensi, SCD2.", "facts and dimensions, SCD2.")),
    ("mart", ("ringkasan siap pakai per divisi.", "ready-to-use summaries per division.")),
    ("audit", ("jejak run dan kualitas.", "run and quality trail.")),
)


def build_architecture_dot(fg: str, muted: str, border: str, accent: str, bg_node: str, lang: str = "id") -> str:
    """Diagram arsitektur atas ke bawah: sumber (2x2) → stg → int → edw → mart → aplikasi & CSV.

    Perbaikan 12b F-06: dibuat sempit (atas → bawah) agar label tetap terbaca (>= 11 px) di lebar 1024 px.
    """
    en = lang == "en"
    src_label = "Sources" if en else "Sumber"
    lbl = {
        "oltp": "OLTP\\nqb_oltp",
        "excel": "Excel\\nmaster_reference.xlsx",
        "csv": "CSV\\nNAV (ARK, BNT, LTR)",
        "api": "API\\nyfinance, Frankfurter",
        "stg": "stg",
        "int": "int",
        "edw": "edw\\n(Kimball, galaxy schema)",
        "mart": "mart",
        "app": "Aplikasi Streamlit" if not en else "Streamlit app",
        "csvout": "Ekspor CSV" if not en else "CSV export",
        "audit": "audit",
        "airflow": "Airflow qb_daily\\n" + ("jadwal 19.00 WIB" if not en else "schedule 19:00 WIB"),
    }
    sched = "menjadwalkan" if not en else "schedules"
    lines = [
        "digraph arsitektur {",
        '  graph [rankdir=TB, newrank=true, bgcolor="transparent", nodesep=0.25, ranksep=0.35, '
        'fontname="Helvetica", compound=true];',
        f'  node [shape=box, style="rounded,filled", fillcolor="{bg_node}", color="{border}", '
        f'fontcolor="{fg}", fontname="Helvetica", fontsize=11, margin="0.10,0.05"];',
        f'  edge [color="{muted}", arrowsize=0.6, fontcolor="{muted}", fontsize=10];',
        "  subgraph cluster_src {",
        f'    label="{src_label}"; labeljust=l; fontcolor="{muted}"; fontsize=11; style="rounded,dashed"; color="{border}";',
        f'    oltp [label="{lbl["oltp"]}"]; excel [label="{lbl["excel"]}"];',
        f'    csv [label="{lbl["csv"]}"]; api [label="{lbl["api"]}"];',
        "    { rank=same; oltp; excel; } { rank=same; csv; api; }",
        "    oltp -> csv [style=invis]; excel -> api [style=invis];",
        "  }",
        f'  airflow [label="{lbl["airflow"]}", shape=box, style="rounded,filled,bold", color="{accent}"];',
        f'  stg [label="{lbl["stg"]}"]; int [label="{lbl["int"]}"];',
        f'  edw [label="{lbl["edw"]}", color="{accent}", penwidth=1.6];',
        f'  mart [label="{lbl["mart"]}"]; audit [label="{lbl["audit"]}", style="rounded,dashed"];',
        f'  app [label="{lbl["app"]}"]; csvout [label="{lbl["csvout"]}"];',
        "  oltp -> stg; excel -> stg; csv -> stg; api -> stg;",
        "  stg -> int -> edw -> mart;",
        "  mart -> app; mart -> csvout;",
        '  int -> audit [style=dashed, arrowhead=none, constraint=false];',
        '  edw -> audit [style=dashed, arrowhead=none, constraint=false];',
        f'  airflow -> stg [style=dotted, label="{sched}", constraint=false];',
        "  airflow -> int [style=dotted, constraint=false]; airflow -> edw [style=dotted, constraint=false];",
        "  airflow -> mart [style=dotted, constraint=false];",
        "  { rank=same; airflow; int; } { rank=same; edw; audit; }",
        "}",
    ]
    return "\n".join(lines)


# Contoh alur satu mutasi kas (teks bertahap). Langkah diambil dari sql/etl/10_stg_to_int.sql,
# sql/etl/30_facts.sql, dan sql/etl/50_refresh_marts.sql. Tidak memuat data nasabah asli.
CASH_FLOW_STEPS: tuple[tuple[str, Text], ...] = (
    (
        "ops.cash_movements",
        (
            "Aplikasi mencatat satu top-up: movement_id, account_id, movement_type = TOPUP, amount, "
            "bank_code (mis. ' bca'), channel_code, status, created_at, updated_at.",
            "The application records one top-up: movement_id, account_id, movement_type = TOPUP, amount, "
            "bank_code (e.g. ' bca'), channel_code, status, created_at, updated_at.",
        ),
    ),
    (
        "stg.cash_movements",
        (
            "extract_oltp menyalin baris yang updated_at-nya di jendela run, apa adanya (semua kolom teks).",
            "extract_oltp copies rows whose updated_at falls in the run window, as-is (all text columns).",
        ),
    ),
    (
        "int.cash_movements",
        (
            "10_stg_to_int: nominal ≤ 0 dikarantina (NON_POSITIVE_AMOUNT); kode bank distandarkan "
            "upper(btrim(bank_code)) → 'BCA'; customer_id dicari lewat int.accounts; tipe data dikonversi.",
            "10_stg_to_int: amounts ≤ 0 are quarantined (NON_POSITIVE_AMOUNT); the bank code is standardized "
            "with upper(btrim(bank_code)) → 'BCA'; customer_id is looked up via int.accounts; types are cast.",
        ),
    ),
    (
        "edw.fact_cash_movement",
        (
            "30_facts: surrogate key customer_sk (versi SCD2 yang berlaku saat created_at) dan channel_sk; "
            "kombinasi movement_type + bank_code + status dipetakan ke junk dimension dim_cash_profile "
            "(cash_profile_sk); tidak cocok → -1 (UNKNOWN); signed_amount_idr negatif untuk WITHDRAW.",
            "30_facts: surrogate keys customer_sk (the SCD2 version valid at created_at) and channel_sk; "
            "the movement_type + bank_code + status combination maps to the junk dimension dim_cash_profile "
            "(cash_profile_sk); no match → -1 (UNKNOWN); signed_amount_idr is negative for WITHDRAW.",
        ),
    ),
    (
        "mart.compliance_alerts",
        (
            "50_refresh_marts, aturan PASS_THROUGH: top-up ≥ Rp100 juta yang ditarik ≥ 90% paling lambat "
            "3 hari kemudian tanpa transaksi di antaranya menjadi alert AML. Alert ini dilindungi RLS: "
            "hanya peran Kepatuhan yang melihatnya.",
            "50_refresh_marts, PASS_THROUGH rule: a top-up ≥ Rp100 million withdrawn ≥ 90% within 3 days "
            "with no trades in between becomes an AML alert. The alert is protected by RLS: only the "
            "Compliance role can see it.",
        ),
    ),
)
