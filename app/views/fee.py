"""Halaman 4: Pendapatan Fee / Fee Revenue.

Mart:
- r_finance, r_exec: fee_revenue
- r_marketing: promo_uplift, churn_cohort
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from qb.app.auth import AuthSession
from qb.app.charts import apply_compact_numeric_axis, apply_monthly_axis_labels
from qb.app.data import (
    DataAccessError,
    detail_total_rows,
    fetch_churn_cohort_detail,
    fetch_cohort_retention_curve,
    fetch_fee_by_channel_asset,
    fetch_fee_detail,
    fetch_fee_monthly_trend,
    fetch_promo_uplift,
    fetch_promo_uplift_series,
    get_date_bounds_for_fee,
)
from qb.app.i18n import (
    channel_label,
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
from qb.app.pages_registry import can_access_mart
from qb.app.theme import (
    PLOTLY_CONFIG,
    MARKER_SYMBOLS,
    ThemePalette,
    render_chart_title,
    style_figure,
)
from qb.app.ui import (
    KpiSpec,
    SeriesDelta,
    compute_period_delta,
    compute_signed_idr_period_delta,
    render_about_data_card,
    render_downloads_tab_content,
    render_kpi_row,
    render_loading_skeleton,
    render_page_header,
    render_paginated_table_with_csv,
    run_detail_search,
    render_period_filter_bar,
    render_section_table,
)


def _format_fee_df(df: pd.DataFrame, data_until=None) -> pd.DataFrame:
    if df.empty:
        return translate_columns(df)
    lang = get_lang()
    out = df.copy()
    out["year_month"] = out["year_month"].map(lambda v: fmt_month_label(v, data_until=data_until, lang=lang))
    if "asset_class" in out.columns:
        out["asset_class"] = out["asset_class"].map(lambda v: value_label("asset_class", v, lang))
    if "side" in out.columns:
        out["side"] = out["side"].map(lambda v: value_label("side", v, lang))
    if "channel_group" in out.columns:
        out["channel_group"] = out["channel_group"].map(lambda v: channel_label(v, lang))
    for col in ("trades", "trades_with_variance"):
        out[col] = out[col].map(lambda v: fmt_number(v, 0))
    for col in ("gross_value_idr", "fee_actual_idr", "fee_expected_idr", "fee_waived_idr", "fee_variance_idr", "tax_idr"):
        out[col] = out[col].map(lambda v: fmt_idr(v, decimals=0))
    return translate_columns(out)


def _format_marketing_df(df: pd.DataFrame, source_key: str, data_until=None) -> pd.DataFrame:
    if df.empty:
        return translate_columns(df)
    lang = get_lang()
    out = df.copy()
    if source_key == "promo":
        out["year_month"] = out["year_month"].map(lambda v: fmt_month_label(v, data_until=data_until, lang=lang))
        out["is_promo_month"] = out["is_promo_month"].map(lambda v: t("common.yes") if bool(v) else t("common.no"))
        for col in ("new_customers", "orders", "active_customers"):
            out[col] = out[col].map(lambda v: fmt_number(v, 0))
        out["orders_per_active"] = out["orders_per_active"].map(lambda v: fmt_number(v, 2))
        out["fee_waived_idr"] = out["fee_waived_idr"].map(lambda v: fmt_idr(v, decimals=0))
    else:
        out["cohort_month"] = out["cohort_month"].map(lambda v: fmt_month_label(v, data_until=data_until, lang=lang))
        out["activity_month"] = out["activity_month"].map(lambda v: fmt_month_label(v, data_until=data_until, lang=lang))
        for col in ("months_since_signup", "active_customers", "cohort_size"):
            out[col] = out[col].map(lambda v: fmt_number(v, 0))
        out["retention_rate"] = out["retention_rate"].map(lambda v: fmt_pct(v, 2, is_ratio=True))
    return translate_columns(out)


def build_channel_asset_table(chan_df: pd.DataFrame, lang: str) -> pd.DataFrame:
    """Fee per kanal dan kelas aset (pengganti grafik per kanal), urut fee aktual terbesar."""
    if chan_df.empty:
        return pd.DataFrame()
    out = chan_df.sort_values("fee_actual_idr", ascending=False)[
        ["channel_group", "asset_class", "trades", "gross_value_idr", "fee_actual_idr", "fee_waived_idr"]
    ].copy()
    out["channel_group"] = out["channel_group"].map(lambda v: channel_label(v, lang))
    out["asset_class"] = out["asset_class"].map(lambda v: value_label("asset_class", v, lang))
    out["trades"] = out["trades"].map(lambda v: fmt_number(v, 0, lang=lang))
    for col in ("gross_value_idr", "fee_actual_idr", "fee_waived_idr"):
        out[col] = out[col].map(lambda v: fmt_idr(v, compact=True, lang=lang))
    return translate_columns(out, lang=lang)


def build_promo_table(promo_df: pd.DataFrame, lang: str, data_until=None) -> pd.DataFrame:
    """Efek promo per bulan (bulan promo vs normal), terbaru di atas."""
    if promo_df.empty:
        return pd.DataFrame()
    cols = [c for c in ("year_month", "promo_codes", "is_promo_month", "new_customers", "orders",
                        "active_customers", "orders_per_active", "fee_waived_idr") if c in promo_df.columns]
    out = promo_df.sort_values("year_month", ascending=False)[cols].copy()
    out["year_month"] = out["year_month"].map(lambda v: fmt_month_label(v, data_until=data_until, lang=lang))
    out["is_promo_month"] = out["is_promo_month"].map(lambda v: t("common.yes" if bool(v) else "common.no", lang=lang))
    for col in ("new_customers", "orders", "active_customers"):
        if col in out.columns:
            out[col] = out[col].map(lambda v: fmt_number(v, 0, lang=lang))
    if "orders_per_active" in out.columns:
        out["orders_per_active"] = out["orders_per_active"].map(lambda v: fmt_number(v, 2, lang=lang))
    if "fee_waived_idr" in out.columns:
        out["fee_waived_idr"] = out["fee_waived_idr"].map(lambda v: fmt_idr(v, compact=True, lang=lang))
    return translate_columns(out, lang=lang)


def build_cohort_table(curve_df: pd.DataFrame, lang: str) -> pd.DataFrame:
    """Retensi rata-rata kohort per bulan sejak daftar (pengganti kurva retensi)."""
    if curve_df.empty:
        return pd.DataFrame()
    out = curve_df.sort_values("months_since_signup")[["months_since_signup", "retention_rate", "active_customers"]].copy()
    out["months_since_signup"] = out["months_since_signup"].map(lambda v: f"M+{int(v)}")
    out["retention_rate"] = out["retention_rate"].map(lambda v: fmt_pct(v, 2, is_ratio=True, lang=lang))
    out["active_customers"] = out["active_customers"].map(lambda v: fmt_number(v, 0, lang=lang))
    return translate_columns(out, lang=lang)


def _render_fee_mode(session: AuthSession, palette: ThemePalette, min_d, max_d, start_date, end_date, data_until=None) -> None:
    lang = get_lang()

    skel_kpi = st.empty()
    skel_chart = st.empty()
    render_loading_skeleton(skel_kpi, "kpi")
    render_loading_skeleton(skel_chart, "chart")

    try:
        trend_df = fetch_fee_monthly_trend(session.conn, session.roles, start_date, end_date)
        chan_df = fetch_fee_by_channel_asset(session.conn, session.roles, start_date, end_date)
    except DataAccessError:
        skel_kpi.empty()
        skel_chart.empty()
        st.error(t("common.db_error", lang=lang))
        return

    skel_kpi.empty()
    skel_chart.empty()

    if trend_df.empty:
        kpi_specs = [
            KpiSpec("fee_act", t("fee.kpi_fee_actual", lang=lang), "-", icon="coins", info_body=t("kpi_def.fee_actual", lang=lang), info_source="mart.fee_revenue"),
            KpiSpec("fee_wai", t("fee.kpi_fee_waived", lang=lang), "-", icon="percent", info_body=t("kpi_def.fee_waived", lang=lang), info_source="mart.fee_revenue"),
            KpiSpec("fee_var", t("fee.kpi_fee_variance", lang=lang), "-", icon="activity", info_body=t("kpi_def.fee_variance", lang=lang), info_source="mart.fee_revenue"),
            KpiSpec("fee_vt", t("fee.kpi_variance_trades", lang=lang), "-", icon="orders", info_body=t("kpi_def.fee_var_trades", lang=lang), info_source="mart.fee_revenue"),
        ]
    else:
        ym_list = trend_df["year_month"].tolist()
        act_s = trend_df["fee_actual_idr"].astype(float).tolist()
        wai_s = trend_df["fee_waived_idr"].astype(float).tolist()
        var_s = trend_df["fee_variance_idr"].astype(float).tolist()
        vt_s = trend_df["trades_with_variance"].astype(float).tolist()
        act_delta = compute_period_delta(ym_list, act_s, data_until=data_until, lang=lang)
        wai_delta = compute_period_delta(ym_list, wai_s, data_until=data_until, lang=lang)
        var_delta = compute_signed_idr_period_delta(ym_list, var_s, data_until=data_until, lang=lang)
        vt_delta = compute_period_delta(ym_list, vt_s, data_until=data_until, lang=lang, invert_good=True)
        kpi_specs = [
            KpiSpec("fee_act", t("fee.kpi_fee_actual", lang=lang), fmt_idr(sum(act_s), compact=True, lang=lang), icon="coins", delta_text=act_delta.text, delta_direction=act_delta.direction, delta_tone=act_delta.tone, delta_period=act_delta.period_label, sparkline=act_s, info_body=t("kpi_def.fee_actual", lang=lang), info_source="mart.fee_revenue"),
            KpiSpec("fee_wai", t("fee.kpi_fee_waived", lang=lang), fmt_idr(sum(wai_s), compact=True, lang=lang), icon="percent", delta_text=wai_delta.text, delta_direction=wai_delta.direction, delta_tone=wai_delta.tone, delta_period=wai_delta.period_label, sparkline=wai_s, info_body=t("kpi_def.fee_waived", lang=lang), info_source="mart.fee_revenue"),
            KpiSpec("fee_var", t("fee.kpi_fee_variance", lang=lang), fmt_idr(sum(var_s), compact=True, lang=lang), icon="activity", delta_text=var_delta.text, delta_direction=var_delta.direction, delta_tone=var_delta.tone, delta_period=var_delta.period_label, sparkline=var_s, info_body=t("kpi_def.fee_variance", lang=lang), info_source="mart.fee_revenue", target_actual=sum(var_s)),
            KpiSpec("fee_vt", t("fee.kpi_variance_trades", lang=lang), fmt_number(sum(vt_s), 0, lang=lang), icon="orders", delta_text=vt_delta.text, delta_direction=vt_delta.direction, delta_tone=vt_delta.tone, delta_period=vt_delta.period_label, sparkline=vt_s, info_body=t("kpi_def.fee_var_trades", lang=lang), info_source="mart.fee_revenue", target_actual=sum(vt_s)),
        ]
    render_kpi_row(kpi_specs, palette, lang=lang)

    # Perbaikan 12 butir 3: satu grafik (fee aktual vs fee jadwal); grafik per kanal diganti tabel
    render_chart_title(t("fee.chart_actual_vs_expected", lang=lang))
    if trend_df.empty:
        st.info(t("common.no_data", lang=lang))
    else:
        trend_x = to_plot_dates(trend_df["year_month"])
        m_lbls = [fmt_month_label(v, data_until=data_until, lang=lang) for v in trend_df["year_month"]]
        fig1 = go.Figure()
        fig1.add_trace(
            go.Scatter(
                name=t("fee.series_actual", lang=lang),
                x=trend_x,
                y=trend_df["fee_actual_idr"].astype(float),
                mode="lines+markers",
                line=dict(color=palette.chart_sequence[0], width=2.5),
                marker=dict(symbol=MARKER_SYMBOLS[0], size=5),
                customdata=list(zip(m_lbls, [fmt_idr(v, compact=True, lang=lang) for v in trend_df["fee_actual_idr"]])),
                hovertemplate="%{customdata[0]}: %{customdata[1]}<extra>" + t("fee.series_actual", lang=lang) + "</extra>",
            )
        )
        fig1.add_trace(
            go.Scatter(
                name=t("fee.series_expected", lang=lang),
                x=trend_x,
                y=trend_df["fee_expected_idr"].astype(float),
                mode="lines",
                line=dict(color=palette.benchmark_color, width=2.2, dash="dash"),
                customdata=list(zip(m_lbls, [fmt_idr(v, compact=True, lang=lang) for v in trend_df["fee_expected_idr"]])),
                hovertemplate="%{customdata[0]}: %{customdata[1]}<extra>" + t("fee.series_expected", lang=lang) + "</extra>",
            )
        )
        style_figure(
            fig1,
            palette,
            xaxis_title=t("col.year_month", lang=lang),
            yaxis_title=t("fee.axis_idr", lang=lang),
            xaxis_type="date",
            legend_position="top",
        )
        all_y = trend_df["fee_actual_idr"].astype(float).tolist() + trend_df["fee_expected_idr"].astype(float).tolist()
        apply_compact_numeric_axis(fig1, all_y, axis="y", lang=lang, nticks=5, include_zero=True)
        apply_monthly_axis_labels(fig1, trend_df["year_month"], data_until=data_until, lang=lang, max_ticks=6, palette=palette)
        st.plotly_chart(fig1, width="stretch", theme=None, config=PLOTLY_CONFIG, key="fee_chart_main")

    render_section_table(
        t("fee.table_channel_asset", lang=lang),
        build_channel_asset_table(chan_df, lang),
        palette,
        lang=lang,
    )

    tab_detail, tab_dl, tab_about = st.tabs(
        [t("tab.detail_table", lang=lang), t("tab.downloads", lang=lang), t("tab.about_data", lang=lang)]
    )
    detail_df = pd.DataFrame()
    csv_bytes: bytes | None = None

    with tab_detail:
        search_q = st.text_input(
            t("common.search", lang=lang),
            placeholder=t("common.search_placeholder", lang=lang),
            key="fee_search",
        )
        eff_search = search_q.strip()
        try:
            detail_df, disp = run_detail_search(
                lambda q: fetch_fee_detail(session.conn, session.roles, start_date, end_date, search=q),
                lambda df: _format_fee_df(df, data_until=data_until),
                eff_search,
            )
        except DataAccessError:
            st.error(t("common.db_error", lang=lang))
            return

        if detail_df.empty:
            st.info(t("common.no_data", lang=lang))
        else:
            csv_bytes = render_paginated_table_with_csv(
                display_df=disp,
                raw_df=detail_df,
                total_db_rows=detail_total_rows(detail_df),
                palette=palette,
                table_key="fee_tbl",
                filter_signature=(start_date, end_date, eff_search),
                csv_filename="quantberg_fee_revenue.csv",
                csv_button_key="fee_csv",
                lang=lang,
            )

    with tab_dl:
        render_downloads_tab_content(
            csv_bytes=csv_bytes,
            row_count=len(detail_df),
            total_db_rows=detail_total_rows(detail_df) if not detail_df.empty else 0,
            csv_filename="quantberg_fee_revenue.csv",
            download_key="fee_csv_tab",
            date_window=(start_date, end_date),
            source_label=t("fee.source_fee", lang=lang),
            lang=lang,
        )

    with tab_about:
        render_about_data_card(
            marts=["mart.fee_revenue"],
            date_window=(min_d, max_d),
            kpi_definitions=[(s.label, s.info_body) for s in kpi_specs],
            access_note=t("about.access_standard", lang=lang),
            lang=lang,
        )


def _render_marketing_promo_mode(session: AuthSession, palette: ThemePalette, min_d, max_d, start_date, end_date, data_until=None) -> None:
    lang = get_lang()

    skel_kpi = st.empty()
    skel_chart = st.empty()
    render_loading_skeleton(skel_kpi, "kpi")
    render_loading_skeleton(skel_chart, "chart")

    try:
        promo_df = fetch_promo_uplift_series(session.conn, session.roles, start_date, end_date)
        curve_df = fetch_cohort_retention_curve(session.conn, session.roles, start_date, end_date)
    except DataAccessError:
        skel_kpi.empty()
        skel_chart.empty()
        st.error(t("common.db_error", lang=lang))
        return

    skel_kpi.empty()
    skel_chart.empty()

    new_c_s = "-"
    ord_a_s = "-"
    promo_m_s = "-"
    ret_m3_s = "-"
    new_spark: list[float] = []
    opa_spark: list[float] = []
    ret_spark: list[float] = []
    new_delta = SeriesDelta(None)
    opa_delta = SeriesDelta(None)

    if not promo_df.empty:
        ym_list = promo_df["year_month"].tolist()
        new_spark = promo_df["new_customers"].astype(float).tolist()
        opa_spark = promo_df["orders_per_active"].astype(float).tolist()
        new_delta = compute_period_delta(ym_list, new_spark, data_until=data_until, lang=lang)
        opa_delta = compute_period_delta(ym_list, opa_spark, data_until=data_until, lang=lang)
        new_c_s = fmt_number(sum(new_spark), 0, lang=lang)
        ord_a_s = fmt_number(promo_df["orders_per_active"].astype(float).mean(), 2, lang=lang)
        promo_m_s = fmt_number(promo_df["is_promo_month"].astype(bool).sum(), 0, lang=lang)
    if not curve_df.empty:
        ret_spark = curve_df["retention_rate"].astype(float).tolist()
        m3 = curve_df[curve_df["months_since_signup"] == 3]
        val_m3 = m3["retention_rate"].astype(float).mean() if not m3.empty else curve_df["retention_rate"].astype(float).mean()
        ret_m3_s = fmt_pct(val_m3, 2, lang=lang)

    kpi_specs = [
        KpiSpec("mkt_new", t("fee.kpi_new_customers", lang=lang), new_c_s, icon="users", delta_text=new_delta.text, delta_direction=new_delta.direction, delta_tone=new_delta.tone, delta_period=new_delta.period_label, sparkline=new_spark, info_body=t("kpi_def.mkt_new_cust", lang=lang), info_source="mart.promo_uplift"),
        KpiSpec("mkt_opa", t("fee.kpi_orders_per_active", lang=lang), ord_a_s, icon="orders", delta_text=opa_delta.text, delta_direction=opa_delta.direction, delta_tone=opa_delta.tone, delta_period=opa_delta.period_label, sparkline=opa_spark, info_body=t("kpi_def.mkt_ord_active", lang=lang), info_source="mart.promo_uplift"),
        KpiSpec("mkt_pm", t("fee.kpi_promo_months", lang=lang), promo_m_s, icon="flame", info_body=t("kpi_def.mkt_promo_months", lang=lang), info_source="mart.promo_uplift"),
        KpiSpec("mkt_m3", t("fee.kpi_retention_m3", lang=lang), ret_m3_s, icon="percent", sparkline=ret_spark, info_body=t("kpi_def.mkt_ret_m3", lang=lang), info_source="mart.churn_cohort"),
    ]
    render_kpi_row(kpi_specs, palette, lang=lang)

    # Perbaikan 12 butir 3: varian pemasaran tanpa grafik; tabel efek promo dan retensi kohort
    render_section_table(
        t("fee.table_promo", lang=lang),
        build_promo_table(promo_df, lang, data_until=data_until),
        palette,
        lang=lang,
    )
    render_section_table(
        t("fee.table_cohort", lang=lang),
        build_cohort_table(curve_df, lang),
        palette,
        caption=t("fee.table_cohort_note", lang=lang),
        lang=lang,
    )
    tab_detail, tab_dl, tab_about = st.tabs(
        [t("tab.detail_table", lang=lang), t("tab.downloads", lang=lang), t("tab.about_data", lang=lang)]
    )
    sources = {"promo": "fee.source_promo", "cohort": "fee.source_cohort"}
    detail_df = pd.DataFrame()
    csv_bytes: bytes | None = None
    source_choice = "promo"

    with tab_detail:
        d1, d2 = st.columns([1.6, 1.4])
        with d1:
            source_choice = st.selectbox(
                t("common.table_source", lang=lang),
                options=list(sources.keys()),
                format_func=lambda k, _l=lang: t(sources[k], lang=_l),
                key="fee_mkt_source",
            )
        with d2:
            search_q = st.text_input(
                t("common.search", lang=lang),
                placeholder=t("common.search_placeholder", lang=lang),
                key="fee_mkt_search",
            )
        try:
            mkt_fetch = fetch_promo_uplift if source_choice == "promo" else fetch_churn_cohort_detail
            detail_df, disp = run_detail_search(
                lambda q: mkt_fetch(session.conn, session.roles, start_date, end_date, search=q),
                lambda df: _format_marketing_df(df, source_choice, data_until=data_until),
                search_q,
            )
        except DataAccessError:
            st.error(t("common.db_error", lang=lang))
            return

        if detail_df.empty:
            st.info(t("common.no_data", lang=lang))
        else:
            csv_bytes = render_paginated_table_with_csv(
                display_df=disp,
                raw_df=detail_df,
                total_db_rows=detail_total_rows(detail_df),
                palette=palette,
                table_key="fee_mkt_tbl",
                filter_signature=(source_choice, start_date, end_date, search_q),
                csv_filename=f"quantberg_marketing_{source_choice}.csv",
                csv_button_key="fee_mkt_csv",
                lang=lang,
            )

    with tab_dl:
        render_downloads_tab_content(
            csv_bytes=csv_bytes,
            row_count=len(detail_df),
            total_db_rows=detail_total_rows(detail_df) if not detail_df.empty else 0,
            csv_filename=f"quantberg_marketing_{source_choice}.csv",
            download_key="fee_mkt_csv_tab",
            date_window=(start_date, end_date),
            source_label=t(sources[source_choice], lang=lang),
            lang=lang,
        )

    with tab_about:
        render_about_data_card(
            marts=["mart.promo_uplift", "mart.churn_cohort"],
            date_window=(min_d, max_d),
            kpi_definitions=[(s.label, s.info_body) for s in kpi_specs],
            access_note=t("about.access_standard", lang=lang),
            lang=lang,
        )


def render(session: AuthSession, palette: ThemePalette) -> None:
    lang = get_lang()
    try:
        min_d, max_d = get_date_bounds_for_fee(session.conn, session.roles)
    except DataAccessError:
        st.error(t("common.db_error", lang=lang))
        return

    is_finance = can_access_mart(session.roles, "fee_revenue")
    data_until = render_page_header(
        "fee",
        session,
        palette,
        latest_date=max_d,
        subtitle_key="fee.subtitle",
        purpose_key="fee_finance" if is_finance else "fee_marketing",
    )
    start_date, end_date, _ = render_period_filter_bar(
        prefix="fee",
        min_d=min_d,
        max_d=max_d,
        start_key="fee_start",
        end_key="fee_end",
        lang=lang,
    )

    if is_finance:
        _render_fee_mode(session, palette, min_d, max_d, start_date, end_date, data_until=data_until)
    else:
        _render_marketing_promo_mode(session, palette, min_d, max_d, start_date, end_date, data_until=data_until)
