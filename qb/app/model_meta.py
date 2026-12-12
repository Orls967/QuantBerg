"""Metadata diagram halaman "Sumber Data & Model" (Perbaikan 13 butir D1, D2).

OLTP: tabel, PK, dan FK dari sql/oltp/01_tables.sql. edw: dimensi dan fakta dari sql/dw/40_dims.sql dan
50_facts.sql. Kolom kunci lain diambil dari qb/app/table_catalog.py. tests/test_app_fix13.py mem-parse DDL dan
gagal bila tabel, PK, atau FK di sini berbeda dari DDL, ke dua arah.

DDL edw tidak memasang constraint REFERENCES. Kolom FK fakta dikenali dari namanya (*_sk, *date_key) dan
dipasangkan ETL di sql/etl/30_facts.sql dan 40_portfolio_month.sql.
"""
from __future__ import annotations

import html
from dataclasses import dataclass

from qb.app.table_catalog import TABLE_CATALOG

Text = tuple[str, str]

# ---------------------------------------------------------------------------
# OLTP qb_oltp
# ---------------------------------------------------------------------------
OLTP_PK: dict[str, str] = {
    "channels": "channel_code",
    "promotions": "promo_code",
    "customers": "customer_id",
    "customer_profile_history": "hist_id",
    "accounts": "account_id",
    "instruments": "instrument_id",
    "instrument_history": "hist_id",
    "orders": "order_id",
    "trades": "trade_id",
    "fee_charges": "fee_id",
    "cash_movements": "movement_id",
    "sim_log": "sim_date",
}

# (tabel anak, kolom FK, tabel induk)
OLTP_FKS: tuple[tuple[str, str, str], ...] = (
    ("customer_profile_history", "customer_id", "customers"),
    ("accounts", "customer_id", "customers"),
    ("instrument_history", "instrument_id", "instruments"),
    ("orders", "account_id", "accounts"),
    ("orders", "instrument_id", "instruments"),
    ("orders", "channel_code", "channels"),
    ("orders", "promo_code", "promotions"),
    ("trades", "order_id", "orders"),
    ("fee_charges", "trade_id", "trades"),
    ("cash_movements", "account_id", "accounts"),
)


# ---------------------------------------------------------------------------
# edw: galaxy schema
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class DimMeta:
    name: str
    pk: str
    tag: Text     # label singkat di diagram
    change: Text  # penanganan perubahan atribut


@dataclass(frozen=True)
class FactMeta:
    name: str
    kind: str                           # transaction | periodic snapshot | accumulating snapshot
    grain: Text                         # versi singkat untuk diagram
    pk: tuple[str, ...]
    measures: tuple[str, ...]
    fks: tuple[tuple[str, str], ...]    # (kolom fakta, dimensi)


_JUNK: Text = ("junk dimension", "junk dimension")
_STATIC: Text = ("Isi tetap, dibuat bersama tabel.", "Fixed content, created with the table.")

EDW_DIMS: tuple[DimMeta, ...] = (
    DimMeta("dim_date", "date_key", ("isi tetap", "fixed content"), (
        "Isi tetap; hanya is_trading_day yang diperbarui dari tanggal harga IHSG.",
        "Fixed content; only is_trading_day is updated, from the IHSG price dates.",
    )),
    DimMeta("dim_customer", "customer_sk", ("SCD2 + SCD1", "SCD2 + SCD1"), (
        "SCD2: risk_profile, income_band, kyc_status. SCD1: city, province, email_domain, is_email_valid, occupation.",
        "SCD2: risk_profile, income_band, kyc_status. SCD1: city, province, email_domain, is_email_valid, occupation.",
    )),
    DimMeta("dim_instrument", "instrument_sk", ("SCD2 + SCD1", "SCD2 + SCD1"), (
        "SCD2: risk_level, is_lq45, board. SCD1: symbol, name, sector, fund_type, mi_code, lot_size, is_tradable.",
        "SCD2: risk_level, is_lq45, board. SCD1: symbol, name, sector, fund_type, mi_code, lot_size, is_tradable.",
    )),
    DimMeta("dim_channel", "channel_sk", ("SCD1", "SCD1"), ("SCD1: nilai lama ditimpa.", "SCD1: the old value is overwritten.")),
    DimMeta("dim_promotion", "promo_sk", ("SCD1", "SCD1"), ("SCD1: nilai lama ditimpa.", "SCD1: the old value is overwritten.")),
    DimMeta("dim_order_profile", "order_profile_sk", _JUNK, _STATIC),
    DimMeta("dim_cash_profile", "cash_profile_sk", _JUNK, _STATIC),
    DimMeta("dim_currency", "currency_sk", ("isi tetap", "fixed content"), _STATIC),
)

EDW_FACTS: tuple[FactMeta, ...] = (
    FactMeta(
        "fact_order", "accumulating snapshot", ("1 baris = 1 order", "1 row = 1 order"),
        ("order_id", "created_date_key"),
        ("order_units", "order_amount_idr", "filled_units", "filled_amount_idr", "lag_fill_days", "lag_settle_days"),
        (
            ("created_date_key", "dim_date"), ("filled_date_key", "dim_date"), ("settled_date_key", "dim_date"),
            ("customer_sk", "dim_customer"), ("instrument_sk", "dim_instrument"), ("channel_sk", "dim_channel"),
            ("promo_sk", "dim_promotion"), ("order_profile_sk", "dim_order_profile"),
        ),
    ),
    FactMeta(
        "fact_trade", "transaction", ("1 baris = 1 transaksi", "1 row = 1 trade"),
        ("trade_id", "trade_date_key"),
        ("units", "gross_amount_idr", "fee_broker_idr", "tax_idr", "fee_expected_idr", "fee_waived_idr", "fee_variance_idr"),
        (
            ("trade_date_key", "dim_date"), ("settlement_date_key", "dim_date"), ("customer_sk", "dim_customer"),
            ("instrument_sk", "dim_instrument"), ("channel_sk", "dim_channel"), ("promo_sk", "dim_promotion"),
            ("order_profile_sk", "dim_order_profile"),
        ),
    ),
    FactMeta(
        "fact_cash_movement", "transaction", ("1 baris = 1 mutasi dana", "1 row = 1 cash movement"),
        ("movement_id",),
        ("amount_idr", "signed_amount_idr"),
        (
            ("date_key", "dim_date"), ("customer_sk", "dim_customer"), ("channel_sk", "dim_channel"),
            ("cash_profile_sk", "dim_cash_profile"),
        ),
    ),
    FactMeta(
        "fact_portfolio_monthly", "periodic snapshot",
        ("1 baris = nasabah × instrumen\n× akhir bulan", "1 row = customer × instrument\n× month end"),
        ("month_end_date_key", "customer_id", "instrument_id"),
        ("units_end", "avg_cost", "market_value_idr", "unrealized_pnl_idr", "net_flow_idr"),
        (("month_end_date_key", "dim_date"), ("customer_sk", "dim_customer"), ("instrument_sk", "dim_instrument")),
    ),
    FactMeta(
        "fact_market_price_daily", "periodic snapshot",
        ("1 baris = instrumen × tanggal", "1 row = instrument × date"),
        ("date_key", "instrument_id"),
        ("close", "adj_close", "volume", "return_1d"),
        (("date_key", "dim_date"), ("instrument_sk", "dim_instrument")),
    ),
    FactMeta(
        "fact_fx_daily", "periodic snapshot",
        ("1 baris = mata uang × tanggal", "1 row = currency × date"),
        ("date_key", "currency_sk"),
        ("idr_per_unit",),
        (("date_key", "dim_date"), ("currency_sk", "dim_currency")),
    ),
)

# Baris tata letak galaxy schema: dimensi bersama di tengah supaya garis pendek dan diagram sempit
_GALAXY_ROWS: tuple[tuple[str, ...], ...] = (
    ("dim_promotion", "dim_order_profile", "dim_channel", "dim_cash_profile"),
    ("fact_order", "fact_trade", "fact_cash_movement"),
    ("dim_instrument", "dim_customer", "dim_date"),
    ("fact_market_price_daily", "fact_portfolio_monthly", "fact_fx_daily"),
    ("dim_currency",),
)


# ---------------------------------------------------------------------------
# DOT
# ---------------------------------------------------------------------------
def _node(name: str, title: str, lines: list[str], fg: str, muted: str, border: str, bg: str, pen: int) -> str:
    """Satu tabel: judul tebal, garis, lalu baris kolom rata kiri."""
    rows = "".join(
        f'<TR><TD ALIGN="LEFT"><FONT COLOR="{muted if i else fg}">{html.escape(ln)}</FONT></TD></TR>'
        for i, ln in enumerate(lines)
    )
    return (
        f'  {name} [label=<<TABLE BORDER="{pen}" COLOR="{border}" BGCOLOR="{bg}" CELLBORDER="0" CELLSPACING="0" '
        f'CELLPADDING="2"><TR><TD ALIGN="LEFT"><FONT COLOR="{fg}"><B>{html.escape(title)}</B></FONT></TD></TR><HR/>{rows}'
        "</TABLE>>];"
    )


def _head(name: str, muted: str, ranksep: float) -> list[str]:
    return [
        f"digraph {name} {{",
        f'  graph [rankdir=TB, newrank=true, bgcolor="transparent", nodesep=0.18, ranksep={ranksep}, fontname="Helvetica"];',
        '  node [shape=plain, fontname="Helvetica", fontsize=11];',
        f'  edge [color="{muted}", arrowsize=0.6];',
    ]


def build_oltp_dot(fg: str, muted: str, border: str, accent: str, bg_node: str) -> str:
    """ERD qb_oltp: panah dari tabel induk (PK) ke tabel anak (FK)."""
    lines = _head("oltp", muted, 0.4)
    for table, pk in OLTP_PK.items():
        fks = [col for child, col, _ in OLTP_FKS if child == table]
        others = [c.name for c in TABLE_CATALOG[f"ops.{table}"].columns if c.name != pk and c.name not in fks]
        body = [f"PK {pk}", *(f"FK {c}" for c in fks), *others[:3]]
        lines.append(_node(table, table, body, fg, muted, accent if table == "orders" else border, bg_node, 1))
    for child, _, parent in OLTP_FKS:
        lines.append(f"  {parent} -> {child} [dir=both, arrowtail=none, arrowhead=crow];")
    lines += [
        "  { rank=same; customers; channels; promotions; instruments; }",
        "  { rank=same; customer_profile_history; accounts; instrument_history; }",
        "  { rank=same; cash_movements; orders; }",
        "  { rank=same; trades; sim_log; }",
        "  cash_movements -> sim_log [style=invis];",
        "}",
    ]
    return "\n".join(lines)


def build_galaxy_dot(fg: str, muted: str, border: str, accent: str, bg_node: str, lang: str = "id") -> str:
    """Galaxy schema edw: fakta (garis tepi tebal) dan dimensi bersama, satu garis per pasangan fakta-dimensi."""
    idx = 1 if lang == "en" else 0
    lines = _head("galaxy", muted, 0.45)
    for d in EDW_DIMS:
        lines.append(_node(d.name, d.name, [f"PK {d.pk}", d.tag[idx]], fg, muted, border, bg_node, 1))
    for f in EDW_FACTS:
        body = [f.kind, *f.grain[idx].split("\n"), "PK " + ", ".join(f.pk[:1]) + ("," if len(f.pk) > 1 else "")]
        body += [f"      {c}" + ("," if i < len(f.pk) - 2 else "") for i, c in enumerate(f.pk[1:])]
        body += [f"FK {c}" for c, _ in f.fks]
        lines.append(_node(f.name, f.name, body, fg, muted, accent, bg_node, 2))
    rank = {name: i for i, row in enumerate(_GALAXY_ROWS) for name in row}
    for f in EDW_FACTS:
        for dim in dict.fromkeys(d for _, d in f.fks):
            # Arah DOT mengikuti urutan baris agar tata letak tetap; tanpa kepala panah
            a, b = (dim, f.name) if rank[dim] < rank[f.name] else (f.name, dim)
            lines.append(f"  {a} -> {b} [arrowhead=none];")
    for row in _GALAXY_ROWS:
        lines.append(f"  {{ rank=same; {'; '.join(row)}; }}")
    lines.append("}")
    return "\n".join(lines)
