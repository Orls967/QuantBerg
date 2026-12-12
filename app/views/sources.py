"""Halaman Sumber Data & Model / Data Sources & Model (Perbaikan 12 butir 6, Perbaikan 13 butir D1).

Untuk semua peran. Hanya membaca metadata aplikasi (source_catalog, table_catalog, model_meta) dan
mart.app_freshness; tidak membaca data nasabah. Tanpa grafik Plotly; diagram memakai st.graphviz_chart.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from qb.app.auth import AuthSession
from qb.app.data import fetch_app_freshness
from qb.app.i18n import fmt_date, get_lang, role_label, t
from qb.app.model_meta import EDW_DIMS, EDW_FACTS, build_galaxy_dot, build_oltp_dot
from qb.app.source_catalog import (
    CASH_FLOW_STEPS,
    CATALOG_COLUMNS,
    LAYERS,
    SOURCE_CATALOG,
    build_architecture_dot,
    pick,
)
from qb.app.table_catalog import get_table_info, reader_roles, tables_in_schema
from qb.app.theme import ThemePalette, render_chart_title
from qb.app.ui import (
    render_glossary_tab,
    render_link_table,
    render_page_header,
    render_section_table,
    render_table_links,
)


def _fmt_ts(value, lang: str) -> str:
    if value is None:
        return "-"
    try:
        ts = pd.Timestamp(value)
        if pd.isna(ts):
            return "-"
        if ts.tzinfo is not None:
            ts = ts.tz_convert("Asia/Jakarta")
        return f"{fmt_date(ts.date(), lang=lang)} {ts.strftime('%H.%M' if lang == 'id' else '%H:%M')} WIB"
    except (TypeError, ValueError):
        return "-"


def build_catalog_table(lang: str) -> pd.DataFrame:
    return pd.DataFrame(
        [{t(key, lang=lang): pick(getattr(entry, attr), lang) for attr, key in CATALOG_COLUMNS} for entry in SOURCE_CATALOG]
    )


def _render_oltp_section(colors: dict[str, str], lang: str) -> None:
    render_chart_title(t("sources.oltp_title", lang=lang))
    st.graphviz_chart(build_oltp_dot(**colors), width="content")
    st.caption(t("sources.oltp_caption", lang=lang))
    render_table_links([i.name for i in tables_in_schema("ops")], "oltp")


def _render_edw_section(colors: dict[str, str], lang: str) -> None:
    render_chart_title(t("sources.edw_title", lang=lang))
    st.graphviz_chart(build_galaxy_dot(**colors, lang=lang), width="content")
    st.caption(t("sources.edw_caption", lang=lang))

    render_chart_title(t("sources.facts_title", lang=lang))
    render_link_table(
        [t(f"sources.col_{c}", lang=lang) for c in ("fact", "fact_type", "grain", "measures", "dims")],
        [
            (
                (f"edw.{f.name}",),
                f.kind,
                pick(get_table_info(f"edw.{f.name}").grain, lang),
                ", ".join(f.measures),
                tuple(dict.fromkeys(f"edw.{d}" for _, d in f.fks)),
            )
            for f in EDW_FACTS
        ],
        [1.45, 1.2, 1.2, 1.45, 1.5],
        "facts",
    )
    render_chart_title(t("sources.dims_title", lang=lang))
    render_link_table(
        [t(f"sources.col_{c}", lang=lang) for c in ("dim", "dim_grain", "scd")],
        [((f"edw.{d.name}",), pick(get_table_info(f"edw.{d.name}").grain, lang), pick(d.change, lang)) for d in EDW_DIMS],
        [1.1, 1.7, 2.0],
        "dims",
    )


def _render_mart_catalog(lang: str) -> None:
    render_chart_title(t("sources.marts_title", lang=lang))
    st.caption(t("sources.marts_caption", lang=lang))
    render_link_table(
        [t(f"sources.col_{c}", lang=lang) for c in ("mart", "grain", "readers")],
        [
            ((i.name,), pick(i.grain, lang), ", ".join(role_label(r, lang=lang) for r in reader_roles(i.name)))
            for i in tables_in_schema("mart")
        ],
        [1.5, 1.9, 1.4],
        "marts",
    )


def render(session: AuthSession, palette: ThemePalette) -> None:
    lang = get_lang()
    fresh = fetch_app_freshness(session.conn) if getattr(session, "conn", None) is not None else None
    colors = dict(
        fg=palette.text_primary,
        muted=palette.text_muted,
        border=palette.border_color,
        accent=palette.accent_primary,
        bg_node=palette.bg_card,
    )

    render_page_header(
        "sources",
        session,
        palette,
        latest_date=(fresh or {}).get("data_until"),
        subtitle_key="sources.subtitle",
        purpose_key="sources",
    )

    # 1. Kesegaran data
    render_chart_title(t("sources.fresh_title", lang=lang))
    if fresh:
        st.info(
            f"{t('sources.fresh_data_until', lang=lang)}: **{fmt_date(fresh.get('data_until'), lang=lang)}**  \n"
            f"{t('sources.fresh_last_success', lang=lang)}: **{_fmt_ts(fresh.get('last_success_at'), lang)}**"
        )
    else:
        st.info(t("sources.fresh_unavailable", lang=lang))

    # 2. Diagram arsitektur + satu kalimat per lapisan
    render_chart_title(t("sources.arch_title", lang=lang))
    # 12b F-06: ukuran alami, mengecil hanya bila lebih lebar dari wadah
    st.graphviz_chart(build_architecture_dot(**colors, lang=lang), width="content")
    st.caption(t("sources.arch_caption", lang=lang))
    render_chart_title(t("sources.layers_title", lang=lang))
    st.markdown("\n".join(f"- **{name}**: {pick(text, lang)}" for name, text in LAYERS))

    # 3. Katalog sumber data
    render_section_table(
        t("sources.catalog_title", lang=lang),
        build_catalog_table(lang),
        palette,
        caption=t("sources.catalog_caption", lang=lang),
        max_height=480,
        lang=lang,
        wrap=True,
    )

    # 4-6. Desain OLTP, model dimensional, katalog mart
    _render_oltp_section(colors, lang)
    _render_edw_section(colors, lang)
    _render_mart_catalog(lang)

    with st.expander(t("glossary.title", lang=lang), expanded=False):
        render_glossary_tab("sources", (), None, lang=lang)

    # 7. Contoh alur satu mutasi kas, tertutup di bagian paling bawah
    with st.expander(t("sources.flow_title", lang=lang), expanded=False):
        st.markdown("\n".join(f"{i}. **`{name}`**: {pick(text, lang)}" for i, (name, text) in enumerate(CASH_FLOW_STEPS, 1)))
        render_table_links([name for name, _ in CASH_FLOW_STEPS] + ["edw.dim_cash_profile", "int.accounts"], "flow")
        st.caption(t("sources.flow_caption", lang=lang))
