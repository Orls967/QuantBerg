"""Halaman 2: Portofolio Nasabah / Customer Portfolio.

Mart:
- r_marketing, r_exec: portfolio_performance (agregat)
- r_risk: risk_concentration, customer_concentration
- r_compliance: risk_concentration, customer_concentration, portfolio_performance_customer
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from qb.app.auth import AuthSession
from qb.app.charts import apply_monthly_axis_labels, build_tooltip, fmt_signed_pp
from qb.app.data import (
    DataAccessError,
    detail_total_rows,
    fetch_customer_concentration,
    fetch_customer_concentration_series,
    fetch_portfolio_aggregate,
    fetch_portfolio_aggregate_series,
    fetch_portfolio_customer_detail,
    fetch_risk_concentration,
    fetch_top_instruments_latest_month,
    get_date_bounds_for_portfolio,
)
from qb.app.i18n import (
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
from qb.app.pages_registry import can_access_mart, can_view_aml, purpose_tables
from qb.app.theme import (
    PLOTLY_CONFIG,
    LINE_DASHES,
    MARKER_SYMBOLS,
    ThemePalette,
    render_chart_title,
    style_figure,
)
from qb.app.ui import (
    KpiSpec,
    build_kpi_snapshot_note,
    compute_period_delta,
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

RISK_PROFILES: tuple[str, ...] = ("ALL", "konservatif", "moderat", "agresif")
RISK_PROFILE_ORDER: tuple[str, ...] = ("konservatif", "moderat", "agresif")
ASSET_CLASSES: tuple[str, ...] = ("ALL", "SAHAM", "REKSA_DANA")


def _ordered_risk_profiles(values) -> list[str]:
    present = {str(v) for v in values if v is not None}
    ordered = [rp for rp in RISK_PROFILE_ORDER if rp in present]
    ordered.extend(sorted(present - set(ordered)))
    return ordered


def _format_perf_df(df: pd.DataFrame, data_until=None) -> pd.DataFrame:
    if df.empty:
        return translate_columns(df)
    lang = get_lang()
    out = df.copy()
    out["month_end_date_key"] = out["month_end_date_key"].map(lambda v: fmt_month_label(v, data_until=data_until, lang=lang))
    out["risk_profile"] = out["risk_profile"].map(lambda v: value_label("risk_profile", v, lang))
    out["customers"] = out["customers"].map(lambda v: fmt_number(v, 0))
    for col in ("return_m_p25", "return_m_median", "return_m_p75", "share_positive", "drawdown_median", "ihsg_return_m"):
        out[col] = out[col].map(lambda v: fmt_pct(v, 2, is_ratio=True))
    out["sharpe_12m_median"] = out["sharpe_12m_median"].map(lambda v: fmt_number(v, 2))
    return translate_columns(out)


def _format_conc_df(df: pd.DataFrame, source_key: str, data_until=None) -> pd.DataFrame:
    if df.empty:
        return translate_columns(df)
    lang = get_lang()
    out = df.copy()
    out["month_end_date_key"] = out["month_end_date_key"].map(lambda v: fmt_month_label(v, data_until=data_until, lang=lang))
    if source_key == "risk_conc":
        out["asset_class"] = out["asset_class"].map(lambda v: value_label("asset_class", v, lang))
        out["sector"] = out["sector"].map(lambda v: value_label("sector", v, lang))
        out["market_value_idr"] = out["market_value_idr"].map(lambda v: fmt_idr(v, decimals=0))
        out["share_of_aum"] = out["share_of_aum"].map(lambda v: fmt_pct(v, 2, is_ratio=True))
        out["holders"] = out["holders"].map(lambda v: fmt_number(v, 0))
        out["rank_in_month"] = out["rank_in_month"].map(lambda v: fmt_number(v, 0))
        out["vol_annualized"] = out["vol_annualized"].map(lambda v: fmt_pct(v, 2, is_ratio=True))
    elif source_key == "cust_conc":
        out["risk_profile"] = out["risk_profile"].map(lambda v: value_label("risk_profile", v, lang))
        out["customers"] = out["customers"].map(lambda v: fmt_number(v, 0))
        out["customers_over_50pct"] = out["customers_over_50pct"].map(lambda v: fmt_number(v, 0))
        out["share_over_50pct"] = out["share_over_50pct"].map(lambda v: fmt_pct(v, 2, is_ratio=True))
    elif source_key == "cust_perf":
        for col in ("mv_begin", "mv_end", "net_flow_idr"):
            out[col] = out[col].map(lambda v: fmt_idr(v, decimals=0))
        for col in ("return_m", "return_12m", "vol_12m_annualized", "drawdown_from_12m_peak"):
            out[col] = out[col].map(lambda v: fmt_pct(v, 2, is_ratio=True))
        out["sharpe_12m"] = out["sharpe_12m"].map(lambda v: fmt_number(v, 2))
    return translate_columns(out)


def build_quartile_table(perf_df: pd.DataFrame, lang: str) -> pd.DataFrame:
    """Tabel P25 / median / P75 imbal hasil bulanan per profil risiko (rata-rata bulan di periode)."""
    if perf_df.empty:
        return pd.DataFrame()
    q_df = perf_df.groupby("risk_profile", as_index=False).agg(
        return_m_p25=("return_m_p25", "mean"),
        return_m_median=("return_m_median", "mean"),
        return_m_p75=("return_m_p75", "mean"),
        ihsg_return_m=("ihsg_return_m", "mean"),
    )
    order_map = {rp: i for i, rp in enumerate(_ordered_risk_profiles(q_df["risk_profile"]))}
    q_df = q_df.assign(_ord=q_df["risk_profile"].map(order_map)).sort_values("_ord").drop(columns=["_ord"])
    out = q_df.copy()
    out["risk_profile"] = out["risk_profile"].map(lambda v: value_label("risk_profile", v, lang))
    for col in ("return_m_p25", "return_m_median", "return_m_p75", "ihsg_return_m"):
        out[col] = out[col].map(lambda v: fmt_pct(v, 2, is_ratio=True, lang=lang))
    return translate_columns(out, lang=lang)


def build_customer_concentration_table(cust_df: pd.DataFrame, lang: str, data_until=None) -> pd.DataFrame:
    """Konsentrasi nasabah per profil risiko pada bulan terakhir periode, urut porsi >50% tertinggi."""
    if cust_df.empty:
        return pd.DataFrame()
    latest = cust_df[cust_df["month_end_date_key"] == cust_df["month_end_date_key"].max()].copy()
    latest = latest.sort_values("share_over_50pct", ascending=False)
    out = latest[["month_end_date_key", "risk_profile", "customers", "customers_over_50pct", "share_over_50pct"]].copy()
    out["month_end_date_key"] = out["month_end_date_key"].map(lambda v: fmt_month_label(v, data_until=data_until, lang=lang))
    out["risk_profile"] = out["risk_profile"].map(lambda v: value_label("risk_profile", v, lang))
    for col in ("customers", "customers_over_50pct"):
        out[col] = out[col].map(lambda v: fmt_number(v, 0, lang=lang))
    out["share_over_50pct"] = out["share_over_50pct"].map(lambda v: fmt_pct(v, 2, is_ratio=True, lang=lang))
    return translate_columns(out, lang=lang)


def build_top_instruments_table(top_df: pd.DataFrame, lang: str) -> pd.DataFrame:
    """Instrumen dengan porsi AUM terbesar pada bulan terakhir periode."""
    if top_df.empty:
        return pd.DataFrame()
    out = top_df.sort_values("share_of_aum", ascending=False)[
        ["symbol", "asset_class", "sector", "market_value_idr", "share_of_aum", "holders", "vol_annualized"]
    ].copy()
    out["asset_class"] = out["asset_class"].map(lambda v: value_label("asset_class", v, lang))
    out["sector"] = out["sector"].map(lambda v: value_label("sector", v, lang))
    out["market_value_idr"] = out["market_value_idr"].map(lambda v: fmt_idr(v, compact=True, lang=lang))
    out["share_of_aum"] = out["share_of_aum"].map(lambda v: fmt_pct(v, 2, is_ratio=True, lang=lang))
    out["holders"] = out["holders"].map(lambda v: fmt_number(v, 0, lang=lang))
    out["vol_annualized"] = out["vol_annualized"].map(lambda v: fmt_pct(v, 2, is_ratio=True, lang=lang))
    return translate_columns(out, lang=lang)


def _render_aggregate_mode(session: AuthSession, palette: ThemePalette, min_d, max_d, data_until=None) -> None:
    lang = get_lang()
    start_date, end_date, extra_cols = render_period_filter_bar(
        prefix="pf",
        min_d=min_d,
        max_d=max_d,
        start_key="pf_start",
        end_key="pf_end",
        lang=lang,
        extra_cols_spec=[1.2],
    )
    with extra_cols[0]:
        risk_prof = st.selectbox(
            t("portfolio.filter_risk_profile", lang=lang),
            options=list(RISK_PROFILES),
            format_func=lambda v, _l=lang: t("common.all", lang=_l) if v == "ALL" else value_label("risk_profile", v, _l),
            key="pf_risk_profile",
        )

    skel_kpi = st.empty()
    skel_chart = st.empty()
    render_loading_skeleton(skel_kpi, "kpi")
    render_loading_skeleton(skel_chart, "chart")

    try:
        perf_df = fetch_portfolio_aggregate_series(session.conn, session.roles, start_date, end_date, risk_prof)
    except DataAccessError:
        skel_kpi.empty()
        skel_chart.empty()
        st.error(t("common.db_error", lang=lang))
        return

    skel_kpi.empty()
    skel_chart.empty()

    if perf_df.empty:
        kpi_specs = [
            KpiSpec("pf_cust", t("portfolio.kpi_customers", lang=lang), "-", icon="users", info_body=t("kpi_def.pf_customers", lang=lang), info_source="mart.portfolio_performance"),
            KpiSpec("pf_ret", t("portfolio.kpi_median_return", lang=lang), "-", icon="chart", info_body=t("kpi_def.pf_med_ret", lang=lang), info_source="mart.portfolio_performance"),
            KpiSpec("pf_sharpe", t("portfolio.kpi_median_sharpe", lang=lang), "-", icon="activity", info_body=t("kpi_def.pf_sharpe", lang=lang), info_source="mart.portfolio_performance"),
            KpiSpec("pf_pos", t("portfolio.kpi_positive_share", lang=lang), "-", icon="percent", info_body=t("kpi_def.pf_pos_share", lang=lang), info_source="mart.portfolio_performance"),
        ]
    else:
        asc_m = perf_df.groupby("month_end_date_key", as_index=False).agg(
            customers=("customers", "sum"),
            return_m_median=("return_m_median", "median"),
            sharpe_12m_median=("sharpe_12m_median", "median"),
            share_positive=("share_positive", "mean"),
        ).sort_values("month_end_date_key")
        latest_me = perf_df["month_end_date_key"].max()
        latest_rows = perf_df[perf_df["month_end_date_key"] == latest_me]
        sharpe_vals = perf_df["sharpe_12m_median"].dropna().astype(float)
        pf_periods = asc_m["month_end_date_key"].tolist()
        c_delta = compute_period_delta(pf_periods, asc_m["customers"].tolist(), data_until=data_until, lang=lang)
        ret_delta = compute_period_delta(
            pf_periods, asc_m["return_m_median"].tolist(), data_until=data_until, lang=lang, is_percentage=True
        )
        p_delta = compute_period_delta(
            pf_periods, asc_m["share_positive"].tolist(), data_until=data_until, lang=lang, is_percentage=True
        )
        med_ret = float(perf_df["return_m_median"].astype(float).median())
        kpi_specs = [
            KpiSpec(
                key="pf_cust",
                label=t("portfolio.kpi_customers", lang=lang),
                value=fmt_number(latest_rows["customers"].sum(), 0, lang=lang),
                icon="users",
                delta_text=c_delta.text,
                delta_direction=c_delta.direction,
                delta_tone=c_delta.tone,
                delta_period=c_delta.period_label,
                sparkline=asc_m["customers"].tolist(),
                info_body=t("kpi_def.pf_customers", lang=lang),
                info_source="mart.portfolio_performance",
            ),
            KpiSpec(
                key="pf_ret",
                label=t("portfolio.kpi_median_return", lang=lang),
                value=fmt_pct(med_ret, 2, lang=lang),
                icon="chart",
                delta_text=ret_delta.text,
                delta_direction=ret_delta.direction,
                delta_tone=ret_delta.tone,
                delta_period=ret_delta.period_label,
                sparkline=asc_m["return_m_median"].tolist(),
                info_body=t("kpi_def.pf_med_ret", lang=lang),
                info_source="mart.portfolio_performance",
            ),
            KpiSpec(
                key="pf_sharpe",
                label=t("portfolio.kpi_median_sharpe", lang=lang),
                value=fmt_number(sharpe_vals.median(), 2, lang=lang) if not sharpe_vals.empty else "-",
                icon="activity",
                sparkline=asc_m["sharpe_12m_median"].dropna().tolist(),
                info_body=t("kpi_def.pf_sharpe", lang=lang),
                info_source="mart.portfolio_performance",
            ),
            KpiSpec(
                key="pf_pos",
                label=t("portfolio.kpi_positive_share", lang=lang),
                value=fmt_pct(perf_df["share_positive"].astype(float).mean(), 2, lang=lang),
                icon="percent",
                delta_text=p_delta.text,
                delta_direction=p_delta.direction,
                delta_tone=p_delta.tone,
                delta_period=p_delta.period_label,
                sparkline=asc_m["share_positive"].tolist(),
                info_body=t("kpi_def.pf_pos_share", lang=lang),
                info_source="mart.portfolio_performance",
            ),
        ]

    render_kpi_row(kpi_specs, palette, lang=lang)

    # Perbaikan 12 butir 3: satu grafik (median imbal hasil vs IHSG); grafik kuartil diganti tabel
    render_chart_title(t("portfolio.chart_perf_vs_ihsg", lang=lang))
    if perf_df.empty:
        st.info(t("common.no_data", lang=lang))
    else:
        asc_df = perf_df.sort_values("month_end_date_key").copy()
        asc_df["dt_x"] = to_plot_dates(asc_df["month_end_date_key"])
        fig1 = go.Figure()
        for idx, rp in enumerate(_ordered_risk_profiles(asc_df["risk_profile"].unique())):
            sub = asc_df[asc_df["risk_profile"] == rp]
            rp_lbl = value_label("risk_profile", rp, lang)
            fig1.add_trace(
                go.Scatter(
                    name=rp_lbl,
                    x=sub["dt_x"],
                    y=sub["return_m_median"].astype(float) * 100.0,
                    mode="lines+markers",
                    line=dict(
                        color=palette.chart_sequence[idx % len(palette.chart_sequence)],
                        width=2,
                        dash=LINE_DASHES[idx % len(LINE_DASHES)],
                    ),
                    marker=dict(symbol=MARKER_SYMBOLS[idx % len(MARKER_SYMBOLS)], size=5),
                    **build_tooltip(
                        [
                            ("tip.month", [fmt_month_label(v, data_until=data_until, lang=lang) for v in sub["month_end_date_key"]]),
                            ("tip.risk_profile", [rp_lbl] * len(sub)),
                            ("tip.median_return", [fmt_pct(v, 2, is_ratio=True, lang=lang) for v in sub["return_m_median"]]),
                            ("tip.ihsg_return_m", [fmt_pct(v, 2, is_ratio=True, lang=lang) for v in sub["ihsg_return_m"]]),
                            ("tip.diff_ihsg", [
                                fmt_signed_pp(v, lang)
                                for v in sub["return_m_median"].astype(float) - sub["ihsg_return_m"].astype(float)
                            ]),
                            ("tip.customers", [fmt_number(v, 0, lang=lang) for v in sub["customers"]]),
                            ("tip.p25_p75", [
                                t(
                                    "tip.range",
                                    lang=lang,
                                    lo=fmt_pct(lo, 2, is_ratio=True, lang=lang),
                                    hi=fmt_pct(hi, 2, is_ratio=True, lang=lang),
                                )
                                for lo, hi in zip(sub["return_m_p25"], sub["return_m_p75"])
                            ]),
                        ],
                        lang,
                    ),
                )
            )
        ihsg_sub = asc_df.groupby(["dt_x", "month_end_date_key"], as_index=False)["ihsg_return_m"].max().dropna()
        if not ihsg_sub.empty:
            ihsg_lbl = t("portfolio.series_ihsg", lang=lang)
            fig1.add_trace(
                go.Scatter(
                    name=ihsg_lbl,
                    x=ihsg_sub["dt_x"],
                    y=ihsg_sub["ihsg_return_m"].astype(float) * 100.0,
                    mode="lines",
                    line=dict(color=palette.benchmark_color, width=2.2, dash="dash"),
                    **build_tooltip(
                        [
                            ("tip.month", [fmt_month_label(v, data_until=data_until, lang=lang) for v in ihsg_sub["month_end_date_key"]]),
                            ("tip.ihsg_return_m", [fmt_pct(v, 2, is_ratio=True, lang=lang) for v in ihsg_sub["ihsg_return_m"]]),
                        ],
                        lang,
                    ),
                )
            )
        style_figure(
            fig1,
            palette,
            xaxis_title=t("col.month_end_date_key", lang=lang),
            yaxis_title=t("portfolio.axis_return_pct", lang=lang),
            xaxis_type="date",
            legend_position="top",
        )
        apply_monthly_axis_labels(fig1, asc_df["month_end_date_key"], data_until=data_until, lang=lang, max_ticks=6, palette=palette)
        st.plotly_chart(fig1, width="stretch", theme=None, config=PLOTLY_CONFIG, key="pf_chart_main")

    render_section_table(
        t("portfolio.table_quartiles", lang=lang),
        build_quartile_table(perf_df, lang),
        palette,
        caption=t("portfolio.table_quartiles_note", lang=lang),
        lang=lang,
    )

    tab_detail, tab_dl, tab_about = st.tabs(
        [t("tab.detail_table", lang=lang), t("tab.downloads", lang=lang), t("tab.about_data", lang=lang)]
    )
    detail_df = pd.DataFrame()
    csv_bytes: bytes | None = None

    with tab_detail:
        _, search_q = render_detail_controls(
            {"perf": ("portfolio.source_perf", "mart.portfolio_performance")}, "pf_agg_source", "pf_agg_search", lang
        )
        eff_rp = risk_prof
        try:
            detail_df, disp = run_detail_search(
                lambda q: fetch_portfolio_aggregate(session.conn, session.roles, start_date, end_date, eff_rp, search=q),
                lambda df: _format_perf_df(df, data_until=data_until),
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
                table_key="pf_agg_tbl",
                filter_signature=(start_date, end_date, eff_rp, search_q),
                csv_filename="quantberg_portfolio_performance.csv",
                csv_button_key="pf_agg_csv",
                lang=lang,
            )

    with tab_dl:
        render_downloads_tab_content(
            csv_bytes=csv_bytes,
            row_count=len(detail_df),
            total_db_rows=detail_total_rows(detail_df) if not detail_df.empty else 0,
            csv_filename="quantberg_portfolio_performance.csv",
            download_key="pf_agg_csv_tab",
            date_window=(start_date, end_date),
            source_label=t("portfolio.source_perf", lang=lang),
            lang=lang,
            table="mart.portfolio_performance",
        )

    with tab_about:
        render_glossary_tab(
            "portfolio_perf", purpose_tables("portfolio_perf", session.roles), (min_d, max_d), lang=lang
        )


def _render_concentration_mode(session: AuthSession, palette: ThemePalette, min_d, max_d, data_until=None) -> None:
    lang = get_lang()
    start_date, end_date, extra_cols = render_period_filter_bar(
        prefix="pfc",
        min_d=min_d,
        max_d=max_d,
        start_key="pfc_start",
        end_key="pfc_end",
        lang=lang,
        extra_cols_spec=[1.2],
    )
    with extra_cols[0]:
        asset_cls = st.selectbox(
            t("portfolio.filter_asset_class", lang=lang),
            options=list(ASSET_CLASSES),
            format_func=lambda v, _l=lang: t("common.all", lang=_l) if v == "ALL" else value_label("asset_class", v, _l),
            key="pfc_asset_class",
        )

    skel_kpi = st.empty()
    skel_chart = st.empty()
    render_loading_skeleton(skel_kpi, "kpi")
    render_loading_skeleton(skel_chart, "chart")

    try:
        top_df = fetch_top_instruments_latest_month(session.conn, session.roles, start_date, end_date, asset_cls, top_n=10)
        cust_conc_df = fetch_customer_concentration_series(session.conn, session.roles, start_date, end_date)
    except DataAccessError:
        skel_kpi.empty()
        skel_chart.empty()
        st.error(t("common.db_error", lang=lang))
        return

    skel_kpi.empty()
    skel_chart.empty()

    total_mv_s = fmt_idr(top_df["market_value_idr"].astype(float).sum(), compact=True, lang=lang) if not top_df.empty else "-"
    top_sh_s = fmt_pct(top_df["share_of_aum"].astype(float).max(), 2, lang=lang) if not top_df.empty else "-"
    vols = top_df["vol_annualized"].dropna().astype(float) if not top_df.empty else pd.Series(dtype=float)
    avg_vol_s = fmt_pct(vols.mean(), 2, lang=lang) if not vols.empty else "-"

    over50_s = "-"
    over50_spark: list[float] = []
    over50_d: str | None = None
    over50_dir, over50_tone = "neutral", "neutral"
    over50_period: str | None = None
    if not cust_conc_df.empty:
        by_m = cust_conc_df.groupby("month_end_date_key", as_index=False)[["customers", "customers_over_50pct"]].sum().sort_values("month_end_date_key")
        by_m["ratio"] = by_m["customers_over_50pct"].astype(float) / by_m["customers"].astype(float).replace(0, pd.NA)
        over50_spark = by_m["ratio"].dropna().tolist()
        ov50_delta = compute_period_delta(
            by_m["month_end_date_key"].tolist(),
            [None if pd.isna(v) else float(v) for v in by_m["ratio"].tolist()],
            data_until=data_until,
            lang=lang,
            invert_good=True,
            is_percentage=True,
        )
        over50_d, over50_dir, over50_tone, over50_period = (
            ov50_delta.text,
            ov50_delta.direction,
            ov50_delta.tone,
            ov50_delta.period_label,
        )
        latest_c = cust_conc_df[cust_conc_df["month_end_date_key"] == cust_conc_df["month_end_date_key"].max()]
        tot_c = latest_c["customers"].astype(float).sum()
        over_c = latest_c["customers_over_50pct"].astype(float).sum()
        over50_s = fmt_pct(over_c / tot_c if tot_c else 0.0, 2, lang=lang)

    kpi_specs = [
        KpiSpec("pfc_aum", t("portfolio.kpi_total_aum", lang=lang), total_mv_s, icon="wallet", info_body=t("kpi_def.pf_total_aum", lang=lang), info_source="mart.risk_concentration"),
        KpiSpec("pfc_top", t("portfolio.kpi_top_share", lang=lang), top_sh_s, icon="layers", info_body=t("kpi_def.pf_top_share", lang=lang), info_source="mart.risk_concentration"),
        KpiSpec(
            "pfc_over50",
            t("portfolio.kpi_over50_pct", lang=lang),
            over50_s,
            icon="alert",
            delta_text=over50_d,
            delta_direction=over50_dir,
            delta_tone=over50_tone,
            delta_period=over50_period,
            sparkline=over50_spark,
            info_body=t("kpi_def.pf_over50", lang=lang),
            info_source="mart.customer_concentration",
        ),
        KpiSpec("pfc_vol", t("portfolio.kpi_avg_vol", lang=lang), avg_vol_s, icon="activity", info_body=t("kpi_def.pf_avg_vol", lang=lang), info_source="mart.risk_concentration"),
    ]
    # Perbaikan 12b butir 5: keempat KPI = snapshot bulan terakhir periode filter
    snap_month = None
    if not top_df.empty and "month_end_date_key" in top_df.columns:
        snap_month = top_df["month_end_date_key"].max()
    elif not cust_conc_df.empty:
        snap_month = cust_conc_df["month_end_date_key"].max()
    st.caption(build_kpi_snapshot_note(snap_month, end_date, lang=lang))
    render_kpi_row(kpi_specs, palette, lang=lang)

    # Perbaikan 12 butir 3: varian konsentrasi tanpa grafik; dua tabel ringkas
    render_section_table(
        t("portfolio.table_cust_conc", lang=lang),
        build_customer_concentration_table(cust_conc_df, lang, data_until=data_until),
        palette,
        caption=t("portfolio.table_cust_conc_note", lang=lang),
        lang=lang,
    )
    render_section_table(
        t("portfolio.chart_top_instruments", lang=lang),
        build_top_instruments_table(top_df, lang),
        palette,
        lang=lang,
    )

    tab_detail, tab_dl, tab_about = st.tabs(
        [t("tab.detail_table", lang=lang), t("tab.downloads", lang=lang), t("tab.about_data", lang=lang)]
    )
    sources = {
        "risk_conc": ("portfolio.source_risk_conc", "mart.risk_concentration"),
        "cust_conc": ("portfolio.source_cust_conc", "mart.customer_concentration"),
    }
    if can_access_mart(session.roles, "portfolio_performance_customer"):
        sources["cust_perf"] = ("portfolio.source_cust_perf", "mart.portfolio_performance_customer")

    raw_detail = pd.DataFrame()
    csv_bytes: bytes | None = None
    source_choice = "risk_conc"

    with tab_detail:
        source_choice, eff_search = render_detail_controls(sources, "pfc_table_source", "pfc_search", lang)
        try:
            if source_choice == "risk_conc":
                fetch_fn = lambda q: fetch_risk_concentration(  # noqa: E731
                    session.conn, session.roles, start_date, end_date, asset_cls, search=q
                )
            elif source_choice == "cust_conc":
                fetch_fn = lambda q: fetch_customer_concentration(  # noqa: E731
                    session.conn, session.roles, start_date, end_date, search=q
                )
            else:
                fetch_fn = lambda q: fetch_portfolio_customer_detail(  # noqa: E731
                    session.conn, session.roles, start_date, end_date, search=q
                )
            raw_detail, disp = run_detail_search(
                fetch_fn,
                lambda df: _format_conc_df(df, source_choice, data_until=data_until),
                eff_search,
            )
        except DataAccessError:
            st.error(t("common.db_error", lang=lang))
            return

        if raw_detail.empty:
            st.info(t("common.no_data", lang=lang))
        else:
            csv_bytes = render_paginated_table_with_csv(
                display_df=disp,
                raw_df=raw_detail,
                total_db_rows=detail_total_rows(raw_detail),
                palette=palette,
                table_key="pfc_tbl",
                filter_signature=(source_choice, start_date, end_date, asset_cls, eff_search),
                csv_filename=f"quantberg_portfolio_{source_choice}.csv",
                csv_button_key="pfc_csv",
                lang=lang,
            )

    with tab_dl:
        render_downloads_tab_content(
            csv_bytes=csv_bytes,
            row_count=len(raw_detail),
            total_db_rows=detail_total_rows(raw_detail) if not raw_detail.empty else 0,
            csv_filename=f"quantberg_portfolio_{source_choice}.csv",
            download_key="pfc_csv_tab",
            date_window=(start_date, end_date),
            source_label=t(sources[source_choice][0], lang=lang),
            lang=lang,
            table=sources[source_choice][1],
        )

    with tab_about:
        render_glossary_tab(
            "portfolio_conc_comp" if can_view_aml(session.roles) else "portfolio_conc_risk",
            purpose_tables("portfolio_conc", session.roles),
            (min_d, max_d),
            lang=lang,
        )


def render(session: AuthSession, palette: ThemePalette) -> None:
    try:
        min_d, max_d = get_date_bounds_for_portfolio(session.conn, session.roles)
    except DataAccessError:
        st.error(t("common.db_error"))
        return

    is_perf = can_access_mart(session.roles, "portfolio_performance")
    data_until = render_page_header(
        "portfolio",
        session,
        palette,
        latest_date=max_d,
        subtitle_key="portfolio.subtitle",
        purpose_key="portfolio_perf" if is_perf else "portfolio_conc",
    )

    if is_perf:
        _render_aggregate_mode(session, palette, min_d, max_d, data_until=data_until)
    else:
        _render_concentration_mode(session, palette, min_d, max_d, data_until=data_until)
