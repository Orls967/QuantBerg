"""Registri halaman, objek mart/audit, dan matriks hak akses per peran database.

Sumber kebenaran hak akses: sql/dw/70_grants_rls.sql, sql/dw/71_app_users.sql,
sql/dw/74_pipeline_views.sql (view mart.pipeline_volume khusus r_ops), dan
sql/dw/75_etl_overview.sql (view mart.etl_layer_counts untuk keenam peran).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

VALID_ROLES: tuple[str, ...] = (
    "r_exec",
    "r_ops",
    "r_finance",
    "r_marketing",
    "r_risk",
    "r_compliance",
)

ROLE_PRIORITY: tuple[str, ...] = (
    "r_compliance",
    "r_risk",
    "r_exec",
    "r_finance",
    "r_marketing",
    "r_ops",
)

ROLE_MARTS: dict[str, frozenset[str]] = {
    "r_exec": frozenset({
        "app_freshness",
        "etl_layer_counts",
        "brokerage_daily",
        "trade_cube_daily",
        "market_daily",
        "executive_monthly",
        "portfolio_performance",
        "fee_revenue",
    }),
    "r_ops": frozenset({
        "app_freshness",
        "etl_layer_counts",
        "brokerage_daily",
        "trade_cube_daily",
        "market_daily",
        "audit.etl_batch",
        "audit.dq_result",
        "pipeline_volume",
    }),
    "r_finance": frozenset({
        "app_freshness",
        "etl_layer_counts",
        "fee_revenue",
        "executive_monthly",
    }),
    "r_marketing": frozenset({
        "app_freshness",
        "etl_layer_counts",
        "churn_cohort",
        "promo_uplift",
        "portfolio_performance",
        "market_daily",
    }),
    # compliance_alert_summary sengaja TIDAK diberikan ke r_risk: MV agregat tanpa RLS
    # yang memuat jumlah alert AML (tipping-off). Dicabut di sql/dw/71_app_users.sql.
    "r_risk": frozenset({
        "app_freshness",
        "etl_layer_counts",
        "risk_concentration",
        "customer_concentration",
        "suitability_mismatch",
        "compliance_alerts",
    }),
    "r_compliance": frozenset({
        "app_freshness",
        "etl_layer_counts",
        "risk_concentration",
        "customer_concentration",
        "suitability_mismatch",
        "compliance_alert_summary",
        "compliance_alerts",
        "portfolio_performance_customer",
    }),
}


@dataclass(frozen=True)
class PageSpec:
    key: str
    number: int
    title_key: str
    marts: tuple[str, ...]
    roles: tuple[str, ...]
    icon: str


PAGES: tuple[PageSpec, ...] = (
    # Perbaikan 12 butir 6: halaman fungsi DW untuk semua peran, tampil paling atas.
    PageSpec(
        key="sources",
        number=1,
        title_key="page.sources",
        marts=("app_freshness",),
        roles=VALID_ROLES,
        icon=":material/hub:",
    ),
    # Perbaikan 13 butir D3: cara kerja ETL per tahap, untuk semua peran.
    PageSpec(
        key="etl_process",
        number=2,
        title_key="page.etl_process",
        marts=("etl_layer_counts",),
        roles=VALID_ROLES,
        icon=":material/schema:",
    ),
    PageSpec(
        key="overview",
        number=3,
        title_key="page.overview",
        marts=("executive_monthly", "brokerage_daily"),
        roles=("r_exec", "r_finance", "r_ops"),
        icon=":material/dashboard:",
    ),
    PageSpec(
        key="portfolio",
        number=4,
        title_key="page.portfolio",
        marts=(
            "portfolio_performance",
            "portfolio_performance_customer",
            "risk_concentration",
            "customer_concentration",
        ),
        roles=("r_marketing", "r_exec", "r_compliance", "r_risk"),
        icon=":material/pie_chart:",
    ),
    PageSpec(
        key="compliance",
        number=5,
        title_key="page.compliance",
        marts=("compliance_alerts", "compliance_alert_summary", "suitability_mismatch"),
        roles=("r_compliance", "r_risk"),
        icon=":material/gavel:",
    ),
    PageSpec(
        key="fee",
        number=6,
        title_key="page.fee",
        marts=("fee_revenue", "promo_uplift", "churn_cohort"),
        roles=("r_finance", "r_exec", "r_marketing"),
        icon=":material/payments:",
    ),
    PageSpec(
        key="market",
        number=7,
        title_key="page.market",
        marts=("market_daily", "trade_cube_daily"),
        roles=("r_ops", "r_exec", "r_marketing"),
        icon=":material/candlestick_chart:",
    ),
    # Perbaikan 12 butir 5: menggantikan halaman "Kualitas Data dan ETL"; tetap khusus r_ops.
    PageSpec(
        key="pipeline",
        number=8,
        title_key="page.pipeline",
        marts=("audit.etl_batch", "audit.dq_result", "pipeline_volume"),
        roles=("r_ops",),
        icon=":material/account_tree:",
    ),
)

PAGES_BY_KEY: dict[str, PageSpec] = {p.key: p for p in PAGES}

# Halaman penjelasan DW (bukan halaman bisnis): tidak menjadi halaman awal setelah login
EXPLAINER_PAGES: frozenset[str] = frozenset({"sources", "etl_process"})

# Perbaikan 13 butir A2: tabel di baris "Sumber data" kotak konteks, per varian halaman.
# purpose_tables() menyaringnya dengan hak baca peran, sehingga hanya tabel yang dipakai yang tampil.
PURPOSE_TABLES: dict[str, tuple[str, ...]] = {
    "overview_exec": ("mart.executive_monthly", "mart.brokerage_daily"),
    "overview_ops": ("mart.brokerage_daily",),
    "portfolio_perf": ("mart.portfolio_performance",),
    "portfolio_conc": (
        "mart.risk_concentration",
        "mart.customer_concentration",
        "mart.portfolio_performance_customer",
    ),
    "compliance_comp": (
        "mart.compliance_alerts",
        "mart.compliance_alert_summary",
        "mart.suitability_mismatch",
    ),
    "compliance_risk": ("mart.compliance_alerts", "mart.suitability_mismatch"),
    "fee_finance": ("mart.fee_revenue",),
    "fee_marketing": ("mart.promo_uplift", "mart.churn_cohort"),
    "market": ("mart.market_daily", "mart.trade_cube_daily"),
    "pipeline": ("audit.etl_batch", "audit.dq_result", "mart.pipeline_volume"),
    "sources": ("mart.app_freshness",),
    "etl_process": ("mart.etl_layer_counts",),
}


def normalize_roles(roles: Iterable[str]) -> tuple[str, ...]:
    role_set = {r for r in roles if r in ROLE_MARTS}
    return tuple(r for r in ROLE_PRIORITY if r in role_set)


def allowed_marts(roles: Iterable[str]) -> frozenset[str]:
    result: set[str] = set()
    for role in roles:
        result.update(ROLE_MARTS.get(role, frozenset()))
    return frozenset(result)


def can_access_mart(roles: Iterable[str], mart_name: str) -> bool:
    return mart_name in allowed_marts(roles)


def purpose_tables(purpose_key: str, roles: Iterable[str]) -> tuple[str, ...]:
    """Tabel sumber satu varian halaman yang boleh dibaca peran ini (nama lengkap schema.tabel)."""
    marts = allowed_marts(roles)
    return tuple(n for n in PURPOSE_TABLES[purpose_key] if n.removeprefix("mart.") in marts)


def page_marts_for_roles(page_key: str, roles: Iterable[str]) -> tuple[str, ...]:
    spec = PAGES_BY_KEY[page_key]
    marts = allowed_marts(roles)
    return tuple(m for m in spec.marts if m in marts)


def can_access_page(roles: Iterable[str], page_key: str) -> bool:
    if page_key not in PAGES_BY_KEY:
        return False
    spec = PAGES_BY_KEY[page_key]
    role_set = set(roles)
    if not role_set.intersection(spec.roles):
        return False
    return len(page_marts_for_roles(page_key, role_set)) > 0


def allowed_pages(roles: Iterable[str]) -> list[PageSpec]:
    role_set = set(roles)
    return [p for p in PAGES if can_access_page(role_set, p.key)]


def default_landing_page(roles: Iterable[str]) -> str | None:
    """Halaman awal setelah login: halaman bisnis pertama peran. Halaman penjelasan DW
    (EXPLAINER_PAGES) tetap paling atas di sidebar, tetapi pengguna bisnis langsung melihat halamannya."""
    pages = allowed_pages(roles)
    business = [p.key for p in pages if p.key not in EXPLAINER_PAGES]
    if business:
        return business[0]
    return pages[0].key if pages else None


def can_view_aml(roles: Iterable[str]) -> bool:
    """Hanya peran r_compliance yang boleh melihat alert bersensitivitas AML."""
    return "r_compliance" in set(roles)


def get_page(page_key: str) -> PageSpec:
    return PAGES_BY_KEY[page_key]
