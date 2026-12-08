"""Halaman Sumber Data & Alur / Data Sources & Flow (Perbaikan 12 butir 6).

Untuk semua peran. Hanya membaca metadata aplikasi (qb/app/source_catalog.py) dan mart.app_freshness;
tidak membaca data nasabah. Tanpa grafik Plotly; diagram memakai st.graphviz_chart.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from qb.app.auth import AuthSession
from qb.app.data import fetch_app_freshness
from qb.app.i18n import fmt_date, get_lang, t
from qb.app.source_catalog import (
    CASH_FLOW_STEPS,
    CATALOG_COLUMNS,
    LAYERS,
    SOURCE_CATALOG,
    build_architecture_dot,
    pick,
)
from qb.app.theme import ThemePalette, render_chart_title
from qb.app.ui import render_page_header, render_section_table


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


def render(session: AuthSession, palette: ThemePalette) -> None:
    lang = get_lang()
    fresh = fetch_app_freshness(session.conn) if getattr(session, "conn", None) is not None else None

    render_page_header(
        "sources",
        session,
        palette,
        latest_date=(fresh or {}).get("data_until"),
        subtitle_key="sources.subtitle",
        purpose_key="sources",
    )

    # 4. Kesegaran (ditaruh di atas agar langsung terbaca)
    render_chart_title(t("sources.fresh_title", lang=lang))
    if fresh:
        st.info(
            f"{t('sources.fresh_data_until', lang=lang)}: **{fmt_date(fresh.get('data_until'), lang=lang)}**  \n"
            f"{t('sources.fresh_last_success', lang=lang)}: **{_fmt_ts(fresh.get('last_success_at'), lang)}**"
        )
    else:
        st.info(t("sources.fresh_unavailable", lang=lang))

    # 1. Diagram arsitektur + satu kalimat per lapisan
    render_chart_title(t("sources.arch_title", lang=lang))
    st.graphviz_chart(
        build_architecture_dot(
            fg=palette.text_primary,
            muted=palette.text_muted,
            border=palette.border_color,
            accent=palette.accent_primary,
            bg_node=palette.bg_card,
            lang=lang,
        ),
        width="content",  # 12b F-06: ukuran alami, mengecil hanya bila lebih lebar dari wadah
    )
    st.caption(t("sources.arch_caption", lang=lang))
    render_chart_title(t("sources.layers_title", lang=lang))
    st.markdown("\n".join(f"- **{name}**: {pick(text, lang)}" for name, text in LAYERS))

    # 2. Katalog sumber data
    render_section_table(
        t("sources.catalog_title", lang=lang),
        build_catalog_table(lang),
        palette,
        caption=t("sources.catalog_caption", lang=lang),
        max_height=480,
        lang=lang,
        wrap=True,
    )

    # 3. Contoh alur satu mutasi kas (teks bertahap)
    render_chart_title(t("sources.flow_title", lang=lang))
    st.markdown("\n".join(f"{i}. **`{name}`**: {pick(text, lang)}" for i, (name, text) in enumerate(CASH_FLOW_STEPS, 1)))
    st.caption(t("sources.flow_caption", lang=lang))
    st.caption(t("sources.access_note", lang=lang))
