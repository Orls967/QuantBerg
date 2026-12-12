"""Halaman 3: Kepatuhan / Compliance.

Mart: compliance_alerts (RLS), compliance_alert_summary (khusus r_compliance), suitability_mismatch.
Peran: r_compliance (termasuk AML), r_risk (tanpa AML; ringkasan dihitung dari compliance_alerts ber-RLS).
Identitas nasabah hanya ditampilkan sebagai customer_id.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Sequence

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from qb.app.alert_detail import format_alert_detail
from qb.app.auth import AuthSession
from qb.app.charts import apply_compact_numeric_axis, apply_monthly_axis_labels, build_tooltip
from qb.app.data import (
    MAX_DETAIL_ROWS,
    DataAccessError,
    detail_total_rows,
    fetch_compliance_alerts_detail,
    fetch_compliance_kpis,
    fetch_compliance_monthly_summary,
    fetch_compliance_rule_options,
    fetch_suitability_mismatch_detail,
    fetch_suitability_mismatch_monthly,
    get_date_bounds_for_compliance,
)
from qb.app.i18n import (
    MONTH_ABBR,
    fmt_date,
    fmt_idr,
    fmt_month_label,
    fmt_number,
    fmt_pct,
    get_lang,
    t,
    to_plot_dates,
    translate_columns,
    value_label,
)
from qb.app.pages_registry import can_view_aml, purpose_tables
from qb.app.theme import PLOTLY_CONFIG, ThemePalette, render_chart_title, style_figure
from qb.app.ui import (
    KpiSpec,
    SeriesDelta,
    compute_period_delta,
    PLOTLY_CLICK_SELECTION,
    chart_widget_key,
    sync_chart_filter,
    render_active_filter_chip,
    render_detail_controls,
    render_downloads_tab_content,
    render_glossary_tab,
    render_kpi_row,
    render_loading_skeleton,
    render_page_header,
    render_paginated_table_with_csv,
    run_detail_search,
    render_period_filter_bar,
    render_section_table,
)


def format_alert_rules_help(codes: list[str] | tuple[str, ...], lang: str, fallback: str = "") -> str:
    """Perbaikan 10 butir 8b: keterangan aturan memakai label berbahasa (alert_rule_short), bukan kode mentah."""
    if not codes:
        return fallback
    parts: list[str] = []
    for code in codes:
        short_lbl = value_label("alert_rule_short", code, lang)
        desc = value_label("alert_rule", code, lang)
        desc_lower = desc[0].lower() + desc[1:] if desc else ""
        parts.append(f"{short_lbl}: {desc_lower}")
    return "; ".join(parts) + "."


def _parse_ym_tuple(ym: Any) -> tuple[int, int] | None:
    s = str(ym or "").strip()
    if len(s) >= 7 and s[4] == "-" and s[0:4].isdigit() and s[5:7].isdigit():
        m = int(s[5:7])
        if 1 <= m <= 12:
            return int(s[0:4]), m
    return None


def _next_ym(y: int, m: int) -> tuple[int, int]:
    return (y + 1, 1) if m == 12 else (y, m + 1)


def _ym_month_end(y: int, m: int) -> date:
    if m == 12:
        return date(y, 12, 31)
    return date.fromordinal(date(y, m + 1, 1).toordinal() - 1)


def pad_monthly_series_to_date(
    periods: Sequence[str],
    values: Sequence[float | int],
    up_to_date: date | None,
) -> tuple[list[str], list[float]]:
    """Perbaikan 10 butir 9b: lengkapi deret bulanan alert dengan 0 sampai bulan up_to_date."""
    if not periods:
        return [], []
    by_ym: dict[tuple[int, int], float] = {}
    for p, v in zip(periods, values):
        tup = _parse_ym_tuple(p)
        if tup is not None:
            by_ym[tup] = float(v)
    if not by_ym:
        return list(periods), [float(v) for v in values]
    ordered = sorted(by_ym.keys())
    if up_to_date is not None:
        eff_end = up_to_date.date() if isinstance(up_to_date, datetime) else up_to_date
        target = (eff_end.year, eff_end.month)
        cur = _next_ym(*ordered[-1])
        while cur <= target:
            by_ym[cur] = 0.0
            ordered.append(cur)
            cur = _next_ym(*cur)
    out_periods = [f"{y:04d}-{m:02d}" for y, m in ordered]
    out_values = [by_ym[(y, m)] for y, m in ordered]
    return out_periods, out_values


def build_no_recent_alerts_caption(
    last_alert_date: date | datetime | None,
    last_summary_ym: str | None,
    up_to_date: date | datetime | None,
    lang: str = "id",
) -> str | None:
    """Perbaikan 10 butir 9c: caption bila bulan terakhir hingga up_to_date tanpa alert (tanggal dari data)."""
    if up_to_date is None:
        return None
    target_d = up_to_date.date() if isinstance(up_to_date, datetime) else up_to_date
    target_ym = (target_d.year, target_d.month)

    eff_last_d: date | None = None
    if isinstance(last_alert_date, datetime):
        eff_last_d = last_alert_date.date()
    elif isinstance(last_alert_date, date):
        eff_last_d = last_alert_date
    elif last_summary_ym:
        parsed = _parse_ym_tuple(last_summary_ym)
        if parsed is not None:
            eff_last_d = _ym_month_end(*parsed)

    if eff_last_d is None:
        return None
    last_ym = (eff_last_d.year, eff_last_d.month)
    if last_ym >= target_ym:
        return None

    first_empty = _next_ym(*last_ym)
    abbr = MONTH_ABBR[lang if lang in MONTH_ABBR else "id"]
    if first_empty == target_ym:
        empty_period = f"{abbr[target_ym[1] - 1]} {target_ym[0]}"
    elif first_empty[0] == target_ym[0]:
        empty_period = f"{abbr[first_empty[1] - 1]}–{abbr[target_ym[1] - 1]} {target_ym[0]}"
    else:
        empty_period = f"{abbr[first_empty[1] - 1]} {first_empty[0]}–{abbr[target_ym[1] - 1]} {target_ym[0]}"

    return t(
        "compliance.no_recent_alerts_caption",
        lang=lang,
        last_date=fmt_date(eff_last_d, lang=lang),
        empty_period=empty_period,
    )


def _format_detail_df(df: pd.DataFrame, source_key: str, data_until=None) -> pd.DataFrame:
    if df.empty:
        return translate_columns(df)
    lang = get_lang()
    out = df.copy()
    if source_key == "alerts":
        out["alert_date"] = out["alert_date"].map(fmt_date)
        out["amount_idr"] = out["amount_idr"].map(lambda v: fmt_idr(v, decimals=0))
        # Perbaikan 12b butir 2: teks detail dari SQL disusun ulang per bahasa (CSV tetap teks asli DB)
        if "detail" in out.columns:
            out["detail"] = [
                format_alert_detail(d, r, lang) for d, r in zip(out["detail"], out["rule_code"])
            ]
    elif source_key == "summary":
        out["year_month"] = out["year_month"].map(lambda v: fmt_month_label(v, data_until=data_until, lang=lang))
        out["alerts"] = out["alerts"].map(lambda v: fmt_number(v, 0))
        out["customers"] = out["customers"].map(lambda v: fmt_number(v, 0))
    elif source_key == "mismatch":
        out["year_month"] = out["year_month"].map(lambda v: fmt_month_label(v, data_until=data_until, lang=lang))
        out["risk_profile"] = out["risk_profile"].map(lambda v: value_label("risk_profile", v, lang))
        out["asset_class"] = out["asset_class"].map(lambda v: value_label("asset_class", v, lang))
        for c in ("buy_orders", "mismatch_orders", "mismatch_with_override"):
            out[c] = out[c].map(lambda v: fmt_number(v, 0))
        out["mismatch_value_idr"] = out["mismatch_value_idr"].map(lambda v: fmt_idr(v, decimals=0))
    return translate_columns(out)


def build_mismatch_table(mismatch_df: pd.DataFrame, lang: str, data_until=None) -> pd.DataFrame:
    """Tabel bulanan pembelian di atas profil risiko (pengganti grafik ketidaksesuaian), terbaru di atas."""
    if mismatch_df.empty:
        return pd.DataFrame()
    out = mismatch_df.sort_values("year_month", ascending=False)[
        ["year_month", "buy_orders", "mismatch_orders", "mismatch_with_override", "mismatch_value_idr"]
    ].copy()
    out["year_month"] = out["year_month"].map(lambda v: fmt_month_label(v, data_until=data_until, lang=lang))
    for col in ("buy_orders", "mismatch_orders", "mismatch_with_override"):
        out[col] = out[col].map(lambda v: fmt_number(v, 0, lang=lang))
    out["mismatch_value_idr"] = out["mismatch_value_idr"].map(lambda v: fmt_idr(v, compact=True, lang=lang))
    return translate_columns(out, lang=lang)


def render(session: AuthSession, palette: ThemePalette) -> None:
    lang = get_lang()
    is_compliance = can_view_aml(session.roles)

    try:
        min_d, max_d = get_date_bounds_for_compliance(session.conn, session.roles)
        # Opsi filter diambil dari data yang boleh dilihat peran ini (RLS), bukan konstanta.
        rule_options = fetch_compliance_rule_options(session.conn, session.roles)
    except DataAccessError:
        st.error(t("common.db_error", lang=lang))
        return

    data_until = render_page_header(
        "compliance",
        session,
        palette,
        latest_date=max_d,
        subtitle_key="compliance.subtitle",
        purpose_key="compliance_comp" if is_compliance else "compliance_risk",
    )
    st.info(t("compliance.rls_notice_compliance" if is_compliance else "compliance.rls_notice_risk", lang=lang))
    if not is_compliance:
        # Perbaikan 14 B: teks tetap menurut peran login, tanpa angka dan tanpa membaca data alert
        st.caption(t("compliance.aml_hidden_note", lang=lang))

    rules_help = format_alert_rules_help(
        rule_options,
        lang,
        fallback=t("compliance.rules_help" if is_compliance else "compliance.rules_help_risk", lang=lang),
    )
    start_date, end_date, extra_cols = render_period_filter_bar(
        prefix="comp",
        min_d=min_d,
        max_d=max_d,
        start_key="comp_start_date",
        end_key="comp_end_date",
        lang=lang,
        extra_cols_spec=[1.8],
    )
    with extra_cols[0]:
        selected_rules = st.multiselect(
            t("compliance.filter_rules", lang=lang),
            options=rule_options,
            default=rule_options,
            # Perbaikan 9 butir 4: tag berlabel bahasa, nilai tetap kode aturan
            format_func=lambda code, _l=lang: value_label("alert_rule_short", code, _l),
            help=rules_help,
            key="comp_rules",
        )

    active_rules = [r for r in selected_rules if r in rule_options] or list(rule_options)

    skel_kpi = st.empty()
    skel_chart = st.empty()
    render_loading_skeleton(skel_kpi, "kpi")
    render_loading_skeleton(skel_chart, "chart")

    try:
        kpis = fetch_compliance_kpis(session.conn, session.roles, start_date, end_date, active_rules)
        summary_df = fetch_compliance_monthly_summary(session.conn, session.roles, start_date, end_date, active_rules)
        mismatch_df = fetch_suitability_mismatch_monthly(session.conn, session.roles, start_date, end_date)
    except DataAccessError:
        skel_kpi.empty()
        skel_chart.empty()
        st.error(t("common.db_error", lang=lang))
        return

    skel_kpi.empty()
    skel_chart.empty()

    pad_end_date = min(end_date, data_until) if data_until is not None else end_date
    alert_spark: list[float] = []
    cust_spark: list[float] = []
    mm_spark: list[float] = []
    al_delta = SeriesDelta(None)
    cu_delta = SeriesDelta(None)
    mm_delta = SeriesDelta(None)
    last_summary_ym: str | None = None
    if not summary_df.empty:
        by_ym = summary_df.groupby("year_month", as_index=False)[["alerts", "customers"]].sum().sort_values("year_month")
        raw_yms = by_ym["year_month"].astype(str).tolist()
        last_summary_ym = raw_yms[-1] if raw_yms else None
        pad_yms, alert_spark = pad_monthly_series_to_date(raw_yms, by_ym["alerts"].astype(float).tolist(), pad_end_date)
        _, cust_spark = pad_monthly_series_to_date(raw_yms, by_ym["customers"].astype(float).tolist(), pad_end_date)
        al_delta = compute_period_delta(pad_yms, alert_spark, data_until=data_until, lang=lang, invert_good=True)
        cu_delta = compute_period_delta(pad_yms, cust_spark, data_until=data_until, lang=lang, invert_good=True)
    if not mismatch_df.empty:
        ord_mm = mismatch_df.sort_values("year_month")
        mm_spark = ord_mm["mismatch_orders"].astype(float).tolist()
        mm_delta = compute_period_delta(ord_mm["year_month"].tolist(), mm_spark, data_until=data_until, lang=lang, invert_good=True)

    no_recent_alerts_caption = build_no_recent_alerts_caption(
        kpis.get("latest_alert_date"),
        last_summary_ym,
        pad_end_date,
        lang=lang,
    )

    kpi_specs = [
        KpiSpec(
            key="comp_alerts",
            label=t("compliance.kpi_total_alerts", lang=lang),
            value=fmt_number(kpis.get("total_alerts", 0), 0, lang=lang),
            icon="shield",
            delta_text=al_delta.text,
            delta_direction=al_delta.direction,
            delta_tone=al_delta.tone,
            delta_period=al_delta.period_label,
            sparkline=alert_spark,
            info_body=t("kpi_def.comp_alerts", lang=lang),
            info_source="mart.compliance_alerts",
        ),
        KpiSpec(
            key="comp_customers",
            label=t("compliance.kpi_affected_customers", lang=lang),
            value=fmt_number(kpis.get("affected_customers", 0), 0, lang=lang),
            icon="users",
            delta_text=cu_delta.text,
            delta_direction=cu_delta.direction,
            delta_tone=cu_delta.tone,
            delta_period=cu_delta.period_label,
            sparkline=cust_spark,
            info_body=t("kpi_def.comp_customers", lang=lang),
            info_source="mart.compliance_alerts",
        ),
        KpiSpec(
            key="comp_amount",
            label=t("compliance.kpi_alert_amount", lang=lang),
            value=fmt_idr(kpis.get("total_amount_idr", 0), compact=True, lang=lang),
            icon="coins",
            info_body=t("kpi_def.comp_amount", lang=lang),
            info_source="mart.compliance_alerts",
        ),
        KpiSpec(
            key="comp_mismatch",
            label=t("compliance.kpi_mismatch_orders", lang=lang),
            value=fmt_number(kpis.get("mismatch_orders", 0), 0, lang=lang),
            icon="alert",
            subtitle_text=t("compliance.kpi_override_sub", lang=lang, val=fmt_number(kpis.get("override_orders", 0), 0, lang=lang)),
            delta_text=mm_delta.text,
            delta_direction=mm_delta.direction,
            delta_tone=mm_delta.tone,
            delta_period=mm_delta.period_label,
            sparkline=mm_spark,
            info_body=t("kpi_def.comp_mismatch", lang=lang),
            info_source="mart.suitability_mismatch",
        ),
    ]
    render_kpi_row(kpi_specs, palette, lang=lang)

    # Perbaikan 12 butir 3: satu grafik (alert per bulan per aturan); grafik ketidaksesuaian diganti tabel
    render_chart_title(t("compliance.chart_monthly_alerts", lang=lang))
    if no_recent_alerts_caption:
        st.caption(no_recent_alerts_caption)
    if summary_df.empty:
        st.info(t("common.no_data", lang=lang))
    else:
        fig1 = go.Figure()
        month_totals = summary_df.groupby("year_month")["alerts"].sum().astype(float)
        for idx, rule in enumerate(sorted(summary_df["rule_code"].unique())):
            sub = summary_df[summary_df["rule_code"] == rule]
            # Label legenda dan tooltip dalam bahasa manusia; kode aturan hanya di customdata[0] untuk klik
            rule_lbl = value_label("alert_rule", rule, lang)
            fig1.add_trace(
                go.Bar(
                    name=rule_lbl,
                    x=to_plot_dates(sub["year_month"]),
                    y=sub["alerts"],
                    **build_tooltip(
                        [
                            ("tip.month", [fmt_month_label(v, data_until=data_until, lang=lang) for v in sub["year_month"]]),
                            ("tip.rule", [rule_lbl] * len(sub)),
                            ("tip.alerts", [fmt_number(v, 0, lang=lang) for v in sub["alerts"]]),
                            ("tip.alert_share", [
                                fmt_pct(float(n) / month_totals[ym] if month_totals[ym] else 0.0, 1, lang=lang)
                                for n, ym in zip(sub["alerts"], sub["year_month"])
                            ]),
                        ],
                        lang,
                        lead=[str(rule)] * len(sub),
                    ),
                    marker_color=palette.chart_sequence[idx % len(palette.chart_sequence)],
                )
            )
        fig1.update_layout(barmode="stack")
        style_figure(
            fig1,
            palette,
            xaxis_title=t("col.year_month", lang=lang),
            yaxis_title=t("compliance.axis_alerts", lang=lang),
            xaxis_type="date",
            legend_position="top",
        )
        apply_compact_numeric_axis(fig1, month_totals.tolist(), axis="y", lang=lang, nticks=5, include_zero=True)
        apply_monthly_axis_labels(fig1, summary_df["year_month"], data_until=data_until, lang=lang, max_ticks=6, palette=palette)
        ev1 = st.plotly_chart(
            fig1,
            width="stretch",
            theme=None,
            config=PLOTLY_CONFIG,
            key=chart_widget_key("comp_chart_main", "comp_chart_filter"),
            **PLOTLY_CLICK_SELECTION,
        )
        # Perbaikan 9 butir 1 + Perbaikan 10 butir 5: klik segmen aturan memfilter tabel alert + toast sekali
        if sync_chart_filter(
            ev1,
            "comp_chart_filter",
            allowed=list(rule_options),
            label_fn=lambda code, _l=lang: value_label("alert_rule_short", code, _l),
            lang=lang,
            notify=True,
        ):
            if st.session_state.get("comp_chart_filter"):
                st.session_state["comp_table_source"] = "alerts"
        st.caption(t("common.chart_click_hint", lang=lang) + " " + rules_help)

    render_section_table(
        t("compliance.chart_mismatch", lang=lang),
        build_mismatch_table(mismatch_df, lang, data_until=data_until),
        palette,
        lang=lang,
    )

    tab_detail, tab_dl, tab_about = st.tabs(
        [t("tab.detail_table", lang=lang), t("tab.downloads", lang=lang), t("tab.about_data", lang=lang)]
    )
    # Ringkasan peran Risiko dihitung dari compliance_alerts ber-RLS, bukan dari compliance_alert_summary
    summary_table = "mart.compliance_alert_summary" if is_compliance else "mart.compliance_alerts"
    sources = {
        "alerts": ("compliance.source_alerts", "mart.compliance_alerts"),
        "summary": ("compliance.source_summary", summary_table, "mart.compliance_alert_summary"),
        "mismatch": ("compliance.source_mismatch", "mart.suitability_mismatch"),
    }
    raw_detail = pd.DataFrame()
    csv_bytes: bytes | None = None
    source_choice = "alerts"
    chart_rule = st.session_state.get("comp_chart_filter")
    if chart_rule and chart_rule not in rule_options:
        chart_rule = None
        st.session_state["comp_chart_filter"] = None

    with tab_detail:
        if chart_rule:
            render_active_filter_chip(
                value_label("alert_rule_short", chart_rule, lang),
                state_key="comp_chart_filter",
                chip_key="comp_clear_chip",
                lang=lang,
            )
        source_choice, search_q = render_detail_controls(sources, "comp_table_source", "comp_search", lang)

        if chart_rule and source_choice == "mismatch":
            st.caption(t("common.chart_filter_not_applicable", lang=lang))
        eff_rules = [chart_rule] if chart_rule else active_rules
        try:
            if source_choice == "alerts":
                fetch_fn = lambda q: fetch_compliance_alerts_detail(  # noqa: E731
                    session.conn, session.roles, start_date, end_date, eff_rules, search=q
                )
            elif source_choice == "summary":
                def fetch_fn(_q: str | None) -> pd.DataFrame:
                    # Ringkasan sudah dimuat penuh di memori; pencarian dilakukan oleh run_detail_search.
                    out = summary_df[summary_df["rule_code"].isin(eff_rules)].sort_values(
                        ["year_month", "rule_code"], ascending=[False, True]
                    ).reset_index(drop=True)
                    total_summary = len(out)
                    out = out.head(MAX_DETAIL_ROWS).copy()
                    out.attrs["total_rows"] = total_summary
                    return out
            else:
                fetch_fn = lambda q: fetch_suitability_mismatch_detail(  # noqa: E731
                    session.conn, session.roles, start_date, end_date, search=q
                )
            raw_detail, display_df = run_detail_search(
                fetch_fn,
                lambda df: _format_detail_df(df, source_choice, data_until=data_until),
                search_q,
            )
        except DataAccessError:
            st.error(t("common.db_error", lang=lang))
            return

        if raw_detail.empty:
            st.info(t("common.no_data", lang=lang))
        else:
            csv_bytes = render_paginated_table_with_csv(
                display_df=display_df,
                raw_df=raw_detail,
                total_db_rows=detail_total_rows(raw_detail),
                palette=palette,
                table_key="comp_tbl",
                filter_signature=(source_choice, start_date, end_date, tuple(eff_rules), search_q),
                csv_filename=f"quantberg_compliance_{source_choice}.csv",
                csv_button_key="comp_download_csv",
                lang=lang,
            )

    with tab_dl:
        render_downloads_tab_content(
            csv_bytes=csv_bytes,
            row_count=len(raw_detail),
            total_db_rows=detail_total_rows(raw_detail) if not raw_detail.empty else 0,
            csv_filename=f"quantberg_compliance_{source_choice}.csv",
            download_key="comp_download_csv_tab",
            date_window=(start_date, end_date),
            source_label=t(sources[source_choice][0], lang=lang),
            lang=lang,
            table=sources[source_choice][1],
        )

    with tab_about:
        variant = "compliance_comp" if is_compliance else "compliance_risk"
        render_glossary_tab(
            variant,
            purpose_tables(variant, session.roles),
            (min_d, max_d),
            lang=lang,
            extra_note=t("compliance.about_alerts_note", lang=lang),
        )
