"""Halaman Proses ETL / ETL Process (Perbaikan 13 butir D3), untuk semua peran.

Menjelaskan cara kerja DAG qb_daily per tahap dengan tabel di DW ini. Isi dari qb/app/etl_process.py; jumlah
baris dari view agregat mart.etl_layer_counts. Status run ada di halaman Pipeline & ETL.
"""
from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from qb.app.auth import AuthSession
from qb.app.data import DataAccessError, fetch_etl_layer_counts
from qb.app.etl_process import CHECK_STAGE_TASK, ETL_STAGES, QUARANTINE_CODES, UNCOUNTED_TABLES, EtlStage
from qb.app.i18n import fmt_number, fmt_pct, get_lang, t, value_label
from qb.app.source_catalog import pick
from qb.app.table_catalog import find_table_names, get_table_info
from qb.app.theme import ThemePalette, render_chart_title
from qb.app.ui import render_glossary_tab, render_link_table, render_page_header, render_section_table, render_table_links
from qb.dq.checks import CHECKS


@st.cache_data(ttl=600, show_spinner=False)
def _cached_counts(_conn: Any, roles: tuple[str, ...]) -> pd.DataFrame:
    """View mart.etl_layer_counts butuh 2,6-2,9 detik (EXPLAIN ANALYZE), jadi di-cache 10 menit."""
    return fetch_etl_layer_counts(_conn, roles)


def _load_counts(session: AuthSession) -> dict[str, int] | None:
    try:
        df = _cached_counts(session.conn, tuple(session.roles))
    except (DataAccessError, PermissionError):
        return None
    return {f"{r.layer}.{r.table_name}": int(r.row_count) for r in df.itertuples(index=False)}


def _rows_label(name: str, counts: dict[str, int] | None, lang: str) -> str:
    if name in UNCOUNTED_TABLES:
        return t("etl.rows_hidden", lang=lang)
    if counts is None or name not in counts:
        return "-"
    return fmt_number(counts[name], 0, lang=lang)


def build_checks_table(lang: str) -> pd.DataFrame:
    """Semua cek di qb/dq/checks.py beserta severity dan batas lulusnya."""

    def limit_label(limit: float | None) -> str:
        if limit is None:
            return t("etl.limit_none", lang=lang)
        if limit == 0:
            return t("etl.limit_zero", lang=lang)
        return t("etl.limit_share", lang=lang, pct=fmt_pct(limit, 1, lang=lang))

    return pd.DataFrame(
        [
            {
                t("etl.col_check", lang=lang): f"{value_label('dq_check', c.name, lang)} ({c.name})",
                t("etl.col_table", lang=lang): c.table,
                t("etl.col_severity", lang=lang): c.severity,
                t("etl.col_stage", lang=lang): CHECK_STAGE_TASK[c.stage],
                t("etl.col_limit", lang=lang): limit_label(c.limit),
            }
            for c in CHECKS
        ]
    )


def build_quarantine_table(lang: str) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                t("etl.col_code", lang=lang): code,
                t("etl.col_source_table", lang=lang): ", ".join(tables),
                t("etl.col_meaning", lang=lang): pick(meaning, lang),
            }
            for code, (tables, meaning) in QUARANTINE_CODES.items()
        ]
    )


def _render_stage(n: int, stage: EtlStage, counts: dict[str, int] | None, palette: ThemePalette, lang: str) -> None:
    render_chart_title(t("etl.stage_label", lang=lang, n=n, title=pick(stage.title, lang)))
    st.markdown(f"**{t('etl.tasks_label', lang=lang)}:** " + " → ".join(f"`{task}`" for task in stage.tasks))
    inputs = t("etl.inputs_label", lang=lang)
    if stage.input_other:
        st.markdown(f"**{t('etl.inputs_other_label', lang=lang)}:** {pick(stage.input_other, lang)}")
    render_table_links(stage.input_tables, f"etl_in_{stage.key}", label=inputs)

    rules = [pick(rule, lang) for rule in stage.rules]
    st.markdown(f"**{t('etl.rules_label', lang=lang)}:**\n\n" + "\n".join(f"- {_md_safe(rule)}" for rule in rules))
    known = {*stage.input_tables, *stage.output_tables}
    render_table_links([x for x in find_table_names(*rules) if x not in known], f"etl_more_{stage.key}")

    if stage.key == "clean":
        render_section_table(t("etl.quarantine_title", lang=lang), build_quarantine_table(lang), palette, max_height=640, lang=lang, wrap=True)
    if stage.key == "quality":
        render_section_table(t("etl.checks_title", lang=lang), build_checks_table(lang), palette, max_height=560, lang=lang, wrap=True)

    if stage.output_other:
        st.markdown(f"**{t('etl.outputs_other_label', lang=lang)}:** {_md_safe(pick(stage.output_other, lang))}")
    render_link_table(
        [t(f"etl.col_{c}", lang=lang) for c in ("output", "content", "rows")],
        [((x,), pick(get_table_info(x).grain, lang), _rows_label(x, counts, lang)) for x in stage.output_tables],
        [1.5, 2.4, 0.8],
        f"etl_out_{stage.key}",
    )
    if UNCOUNTED_TABLES & set(stage.output_tables):
        st.caption(t("etl.rows_hidden_note", lang=lang))


def _md_safe(text: str) -> str:
    """Nama kolom dan cron berisi * atau _ yang tidak boleh dibaca sebagai Markdown."""
    return text.replace("*", "\\*").replace("_", "\\_")


def render(session: AuthSession, palette: ThemePalette) -> None:
    lang = get_lang()
    render_page_header(
        "etl_process", session, palette, latest_date=None, subtitle_key="etl.subtitle", purpose_key="etl_process"
    )
    with st.spinner(t("etl.counts_loading", lang=lang)):
        counts = _load_counts(session)
    if counts is None:
        st.warning(t("etl.counts_error", lang=lang))
    else:
        st.caption(t("etl.counts_note", lang=lang))

    for n, stage in enumerate(ETL_STAGES, 1):
        _render_stage(n, stage, counts, palette, lang)

    with st.expander(t("glossary.title", lang=lang), expanded=False):
        render_glossary_tab("etl_process", (), None, lang=lang)
