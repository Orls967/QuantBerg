"""Halaman 1: Ringkasan / Overview.

Mart:
- r_exec: executive_monthly + brokerage_daily
- r_finance: executive_monthly
- r_ops: brokerage_daily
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
    fetch_brokerage_daily_agg,
    fetch_brokerage_detail,
    fetch_brokerage_monthly_agg,
    fetch_brokerage_status_by_channel,
    fetch_executive_monthly,
    fetch_executive_monthly_series,
    get_date_bounds_for_overview,
)
from qb.app.i18n import (
    channel_label,
    fmt_date,
    fmt_idr,
    fmt_month_label,
    fmt_number,
    fmt_pct,
    fmt_usd,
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
    compute_period_delta,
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


# Perbaikan 9 butir 3: ruang tetap untuk angka + judul sumbu kanan (automargin Plotly kurang ±5 px)
DUAL_AXIS_RIGHT_MARGIN = 78


def unknown_channel_note(df: pd.DataFrame, value_col: str) -> str | None:
    """Catatan jumlah order kanal UNKNOWN (baris unknown dim_channel); None bila tidak ada."""
    if df.empty or "channel_group" not in df.columns:
        return None
    total = float(df[value_col].astype(float).sum())
    unknown = float(df.loc[df["channel_group"] == "UNKNOWN", value_col].astype(float).sum())
    if unknown <= 0:
        return None
    return t(
        "channel.unknown_note",
        orders=fmt_number(unknown, 0),
        share=fmt_pct(unknown / total if total else 0.0, 2),
    )


def _format_exec_df(df: pd.DataFrame, data_until=None) -> pd.DataFrame:
    if df.empty:
        return translate_columns(df)
    lang = get_lang()
    out = df.sort_values("month_end_date_key", ascending=False).copy()
    out["month_end_date_key"] = out["month_end_date_key"].map(lambda v: fmt_month_label(v, data_until=data_until, lang=lang))
    for col in ("aum_idr", "net_cash_flow_idr", "fee_revenue_idr"):
        out[col] = out[col].map(lambda v: fmt_idr(v, decimals=0))
    out["aum_usd"] = out["aum_usd"].map(lambda v: fmt_usd(v, decimals=2))
    out["usd_idr"] = out["usd_idr"].map(lambda v: fmt_number(v, 2))
    for col in ("investors", "active_customers", "registered_customers"):
        out[col] = out[col].map(lambda v: fmt_number(v, 0))
    return translate_columns(out)


def _format_brok_df(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return translate_columns(df)
    lang = get_lang()
    out = df.copy()
    out["full_date"] = out["full_date"].map(fmt_date)
    out["asset_class"] = out["asset_class"].map(lambda v: value_label("asset_class", v, lang))
    out["channel_group"] = out["channel_group"].map(lambda v: channel_label(v, lang))
    out["side"] = out["side"].map(lambda v: value_label("side", v, lang))
    out["reject_reason"] = out["reject_reason"].map(lambda v: value_label("reject_reason", v, lang))
    for col in ("orders", "filled_orders", "rejected_orders", "canceled_orders"):
        out[col] = out[col].map(lambda v: fmt_number(v, 0))
    out["filled_value_idr"] = out["filled_value_idr"].map(lambda v: fmt_idr(v, decimals=0))
    out["avg_lag_settle_days"] = out["avg_lag_settle_days"].map(lambda v: fmt_number(v, 2))
    return translate_columns(out)


def _render_exec_chart(exec_df: pd.DataFrame, palette: ThemePalette, lang: str, data_until) -> None:
    """Satu-satunya grafik varian eksekutif: AUM (garis, sumbu kiri) dan pendapatan fee (batang, sumbu kanan)."""
    render_chart_title(t("overview.chart_exec_trend", lang=lang))
    if exec_df.empty:
        st.info(t("common.no_data", lang=lang))
        return
    asc_exec = exec_df.sort_values("month_end_date_key", ascending=True)
    dt_x = to_plot_dates(asc_exec["month_end_date_key"])
    m_lbls = [fmt_month_label(v, data_until=data_until, lang=lang) for v in asc_exec["month_end_date_key"]]
    aum_lbls = [fmt_idr(v, compact=True, lang=lang) for v in asc_exec["aum_idr"]]
    fee_lbls = [fmt_idr(v, compact=True, lang=lang) for v in asc_exec["fee_revenue_idr"]]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name=t("overview.series_fee", lang=lang),
            x=dt_x,
            y=asc_exec["fee_revenue_idr"].astype(float),
            marker_color=palette.chart_sequence[1],
            opacity=0.85,
            yaxis="y2",
            customdata=list(zip(m_lbls, fee_lbls)),
            hovertemplate="%{customdata[0]}: %{customdata[1]}<extra>" + t("overview.series_fee", lang=lang) + "</extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            name=t("overview.series_aum", lang=lang),
            x=dt_x,
            y=asc_exec["aum_idr"].astype(float),
            mode="lines+markers",
            line=dict(color=palette.chart_sequence[0], width=2.5),
            marker=dict(symbol=MARKER_SYMBOLS[0], size=5),
            customdata=list(zip(m_lbls, aum_lbls)),
            hovertemplate="%{customdata[0]}: %{customdata[1]}<extra>" + t("overview.series_aum", lang=lang) + "</extra>",
        )
    )
    fig.update_layout(
        yaxis2=dict(
            overlaying="y",
            side="right",
            showgrid=False,
            rangemode="tozero",
            automargin=True,
            title=dict(text=t("overview.axis_fee_idr", lang=lang), font=dict(color=palette.text_muted), standoff=12),
            tickfont=dict(color=palette.text_primary),
        )
    )
    style_figure(
        fig,
        palette,
        xaxis_title=t("col.month_end_date_key", lang=lang),
        yaxis_title=t("overview.axis_aum_idr", lang=lang),
        xaxis_type="date",
        legend_position="top",
        right_margin=DUAL_AXIS_RIGHT_MARGIN,
    )
    apply_compact_numeric_axis(fig, asc_exec["aum_idr"].astype(float).tolist(), axis="y", lang=lang, include_zero=True)
    apply_compact_numeric_axis(fig, asc_exec["fee_revenue_idr"].astype(float).tolist(), axis="y2", lang=lang, include_zero=True)
    apply_monthly_axis_labels(fig, asc_exec["month_end_date_key"], data_until=data_until, lang=lang, max_ticks=6, palette=palette)
    st.plotly_chart(fig, width="stretch", theme=None, config=PLOTLY_CONFIG, key="ov_chart_main")


def _render_exec_monthly_table(
    exec_df: pd.DataFrame, brok_m_df: pd.DataFrame, palette: ThemePalette, lang: str, data_until
) -> None:
    """Pengganti grafik nasabah dan grafik brokerage: tabel ringkas bulanan (terbaru di atas)."""
    if exec_df.empty:
        render_section_table(t("overview.table_monthly", lang=lang), pd.DataFrame(), palette, lang=lang)
        return
    df = exec_df.copy()
    df["year_month"] = df["month_end_date_key"].astype(str).str.slice(0, 4) + "-" + df["month_end_date_key"].astype(str).str.slice(4, 6)
    cols = ["year_month", "aum_idr", "fee_revenue_idr", "net_cash_flow_idr", "investors", "active_customers"]
    out = df[cols]
    if not brok_m_df.empty:
        out = out.merge(brok_m_df[["year_month", "orders", "filled_value_idr"]], on="year_month", how="left")
    out = out.sort_values("year_month", ascending=False).reset_index(drop=True)
    disp = out.copy()
    disp["year_month"] = disp["year_month"].map(lambda v: fmt_month_label(v, data_until=data_until, lang=lang))
    for col in ("aum_idr", "fee_revenue_idr", "net_cash_flow_idr", "filled_value_idr"):
        if col in disp.columns:
            disp[col] = disp[col].map(lambda v: fmt_idr(v, compact=True, lang=lang))
    for col in ("investors", "active_customers", "orders"):
        if col in disp.columns:
            disp[col] = disp[col].map(lambda v: fmt_number(v, 0, lang=lang))
    render_section_table(t("overview.table_monthly", lang=lang), translate_columns(disp, lang=lang), palette, lang=lang)


def _render_ops_daily_chart(daily_df: pd.DataFrame, palette: ThemePalette, lang: str) -> None:
    """Satu-satunya grafik varian operasional: nilai order terpenuhi (batang) dan jumlah order (garis) harian."""
    render_chart_title(t("overview.chart_daily_orders", lang=lang))
    if daily_df.empty:
        st.info(t("common.no_data", lang=lang))
        return
    d = daily_df.sort_values("full_date")
    dx = to_plot_dates(d["full_date"])
    d_lbls = [fmt_date(v, lang=lang) for v in d["full_date"]]
    val_lbls = [fmt_idr(v, compact=True, lang=lang) for v in d["filled_value_idr"]]
    ord_lbls = [fmt_number(v, 0, lang=lang) for v in d["orders"]]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name=t("overview.series_filled_val", lang=lang),
            x=dx,
            y=d["filled_value_idr"].astype(float),
            marker_color=palette.chart_sequence[0],
            opacity=0.85,
            customdata=list(zip(d_lbls, val_lbls)),
            hovertemplate="%{customdata[0]}: %{customdata[1]}<extra>" + t("overview.series_filled_val", lang=lang) + "</extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            name=t("overview.axis_orders", lang=lang),
            x=dx,
            y=d["orders"].astype(float),
            mode="lines",
            line=dict(color=palette.chart_sequence[1], width=2.0),
            yaxis="y2",
            customdata=list(zip(d_lbls, ord_lbls)),
            hovertemplate="%{customdata[0]}: %{customdata[1]}<extra>" + t("overview.axis_orders", lang=lang) + "</extra>",
        )
    )
    fig.update_layout(
        yaxis2=dict(
            overlaying="y",
            side="right",
            showgrid=False,
            rangemode="tozero",
            automargin=True,
            title=dict(text=t("overview.axis_orders", lang=lang), font=dict(color=palette.text_muted), standoff=12),
            tickfont=dict(color=palette.text_primary),
        )
    )
    style_figure(
        fig,
        palette,
        xaxis_title=t("col.full_date", lang=lang),
        yaxis_title=t("overview.axis_filled_val_idr", lang=lang),
        xaxis_type="date",
        legend_position="top",
        right_margin=DUAL_AXIS_RIGHT_MARGIN,
    )
    apply_compact_numeric_axis(fig, d["filled_value_idr"].astype(float).tolist(), axis="y", lang=lang, nticks=5, include_zero=True)
    apply_compact_numeric_axis(fig, d["orders"].astype(float).tolist(), axis="y2", lang=lang, nticks=5, include_zero=True)
    st.plotly_chart(fig, width="stretch", theme=None, config=PLOTLY_CONFIG, key="ov_chart_main")


def build_order_status_table(status_df: pd.DataFrame, lang: str) -> pd.DataFrame:
    """Tabel status order (jumlah, persen) pengganti grafik komposisi status per kanal."""
    if status_df.empty:
        return pd.DataFrame()
    total = float(status_df["orders"].astype(float).sum())
    rows = []
    for col, key in (
        ("filled_orders", "overview.series_filled"),
        ("rejected_orders", "overview.series_rejected"),
        ("canceled_orders", "overview.series_canceled"),
    ):
        n = float(status_df[col].astype(float).sum())
        rows.append((t(key, lang=lang), n))
    other = max(total - sum(n for _, n in rows), 0.0)
    if other > 0:
        rows.append((t("overview.status_other", lang=lang), other))
    rows.append((t("overview.status_total", lang=lang), total))
    return pd.DataFrame(
        {
            t("overview.col_status", lang=lang): [r[0] for r in rows],
            t("overview.col_count", lang=lang): [fmt_number(r[1], 0, lang=lang) for r in rows],
            t("overview.col_share", lang=lang): [fmt_pct(r[1] / total if total else 0.0, 2, lang=lang) for r in rows],
        }
    )


def _render_ops_status_table(status_df: pd.DataFrame, palette: ThemePalette, lang: str) -> None:
    render_section_table(
        t("overview.table_order_status", lang=lang),
        build_order_status_table(status_df, lang),
        palette,
        caption=unknown_channel_note(status_df, "orders"),
        lang=lang,
    )


def render(session: AuthSession, palette: ThemePalette) -> None:
    lang = get_lang()
    has_exec = can_access_mart(session.roles, "executive_monthly")
    has_brok = can_access_mart(session.roles, "brokerage_daily")

    try:
        min_d, max_d = get_date_bounds_for_overview(session.conn, session.roles)
    except DataAccessError:
        st.error(t("common.db_error"))
        return

    data_until = render_page_header(
        "overview",
        session,
        palette,
        latest_date=max_d,
        subtitle_key="overview.subtitle",
        purpose_key="overview_exec" if has_exec else "overview_ops",
    )
    start_date, end_date, _ = render_period_filter_bar(
        prefix="ov",
        min_d=min_d,
        max_d=max_d,
        start_key="ov_start",
        end_key="ov_end",
        lang=lang,
    )

    skel_kpi = st.empty()
    skel_chart = st.empty()
    render_loading_skeleton(skel_kpi, "kpi")
    render_loading_skeleton(skel_chart, "chart")

    try:
        exec_df = fetch_executive_monthly_series(session.conn, session.roles, start_date, end_date) if has_exec else pd.DataFrame()
        brok_m_df = fetch_brokerage_monthly_agg(session.conn, session.roles, start_date, end_date) if has_brok else pd.DataFrame()
        brok_ch_df = (
            fetch_brokerage_status_by_channel(session.conn, session.roles, start_date, end_date)
            if (has_brok and not has_exec)
            else pd.DataFrame()
        )
        brok_d_df = (
            fetch_brokerage_daily_agg(session.conn, session.roles, start_date, end_date)
            if (has_brok and not has_exec)
            else pd.DataFrame()
        )
    except DataAccessError:
        skel_kpi.empty()
        skel_chart.empty()
        st.error(t("common.db_error"))
        return

    skel_kpi.empty()
    skel_chart.empty()

    kpi_defs_for_about: list[tuple[str, str]] = []
    if has_exec:
        ordered_exec = exec_df.sort_values("month_end_date_key", ascending=True) if not exec_df.empty else pd.DataFrame()
        if ordered_exec.empty:
            kpi_specs = [
                KpiSpec("ov_aum", t("overview.kpi_aum", lang=lang), "-", icon="wallet", info_body=t("kpi_def.ov_aum", lang=lang), info_source="mart.executive_monthly"),
                KpiSpec("ov_active", t("overview.kpi_active_customers", lang=lang), "-", icon="users", info_body=t("kpi_def.ov_active", lang=lang), info_source="mart.executive_monthly"),
                KpiSpec("ov_fee", t("overview.kpi_fee_revenue", lang=lang), "-", icon="coins", info_body=t("kpi_def.ov_fee", lang=lang), info_source="mart.executive_monthly"),
                KpiSpec("ov_net_cash", t("overview.kpi_net_cash", lang=lang), "-", icon="activity", info_body=t("kpi_def.ov_net_cash", lang=lang), info_source="mart.executive_monthly"),
            ]
        else:
            latest = ordered_exec.iloc[-1]
            exec_periods = ordered_exec["month_end_date_key"].tolist()
            aum_series = ordered_exec["aum_idr"].astype(float).tolist()
            act_series = ordered_exec["active_customers"].astype(float).tolist()
            fee_series = ordered_exec["fee_revenue_idr"].astype(float).tolist()
            cash_series = ordered_exec["net_cash_flow_idr"].astype(float).tolist()
            aum_delta = compute_period_delta(exec_periods, aum_series, data_until=data_until, lang=lang)
            act_delta = compute_period_delta(exec_periods, act_series, data_until=data_until, lang=lang)
            fee_delta = compute_period_delta(exec_periods, fee_series, data_until=data_until, lang=lang)
            cash_delta = compute_period_delta(exec_periods, cash_series, data_until=data_until, lang=lang)
            kpi_specs = [
                KpiSpec(
                    key="ov_aum",
                    label=t("overview.kpi_aum", lang=lang),
                    value=fmt_idr(latest["aum_idr"], compact=True, lang=lang),
                    icon="wallet",
                    subtitle_text=fmt_usd(latest["aum_usd"], compact=True, lang=lang),
                    delta_text=aum_delta.text,
                    delta_direction=aum_delta.direction,
                    delta_tone=aum_delta.tone,
                    delta_period=aum_delta.period_label,
                    sparkline=aum_series,
                    info_body=t("kpi_def.ov_aum", lang=lang),
                    info_source="mart.executive_monthly",
                ),
                KpiSpec(
                    key="ov_active",
                    label=t("overview.kpi_active_customers", lang=lang),
                    value=fmt_number(latest["active_customers"], 0, lang=lang),
                    icon="users",
                    subtitle_text=t("overview.kpi_registered_sub", lang=lang, val=fmt_number(latest["registered_customers"], 0, lang=lang)),
                    delta_text=act_delta.text,
                    delta_direction=act_delta.direction,
                    delta_tone=act_delta.tone,
                    delta_period=act_delta.period_label,
                    sparkline=act_series,
                    info_body=t("kpi_def.ov_active", lang=lang),
                    info_source="mart.executive_monthly",
                ),
                KpiSpec(
                    key="ov_fee",
                    label=t("overview.kpi_fee_revenue", lang=lang),
                    value=fmt_idr(ordered_exec["fee_revenue_idr"].astype(float).sum(), compact=True, lang=lang),
                    icon="coins",
                    delta_text=fee_delta.text,
                    delta_direction=fee_delta.direction,
                    delta_tone=fee_delta.tone,
                    delta_period=fee_delta.period_label,
                    sparkline=fee_series,
                    info_body=t("kpi_def.ov_fee", lang=lang),
                    info_source="mart.executive_monthly",
                ),
                KpiSpec(
                    key="ov_net_cash",
                    label=t("overview.kpi_net_cash", lang=lang),
                    value=fmt_idr(ordered_exec["net_cash_flow_idr"].astype(float).sum(), compact=True, lang=lang),
                    icon="activity",
                    delta_text=cash_delta.text,
                    delta_direction=cash_delta.direction,
                    delta_tone=cash_delta.tone,
                    delta_period=cash_delta.period_label,
                    sparkline=cash_series,
                    info_body=t("kpi_def.ov_net_cash", lang=lang),
                    info_source="mart.executive_monthly",
                ),
            ]
        kpi_defs_for_about = [(s.label, s.info_body) for s in kpi_specs]
    else:
        if brok_m_df.empty:
            kpi_specs = [
                KpiSpec("ov_orders", t("overview.kpi_total_orders", lang=lang), "-", icon="orders", info_body=t("kpi_def.ov_orders", lang=lang), info_source="mart.brokerage_daily"),
                KpiSpec("ov_rejected", t("overview.kpi_rejected_share", lang=lang), "-", icon="alert", info_body=t("kpi_def.ov_rejected_share", lang=lang), info_source="mart.brokerage_daily"),
                KpiSpec("ov_val", t("overview.kpi_filled_value", lang=lang), "-", icon="coins", info_body=t("kpi_def.ov_filled_val", lang=lang), info_source="mart.brokerage_daily"),
                KpiSpec("ov_lag", t("overview.kpi_settle_lag", lang=lang), "-", icon="clock", info_body=t("kpi_def.ov_settle_lag", lang=lang), info_source="mart.brokerage_daily"),
            ]
        else:
            ym_periods = brok_m_df["year_month"].tolist()
            ord_s = brok_m_df["orders"].astype(float)
            rej_s = brok_m_df["rejected_orders"].astype(float)
            val_s = brok_m_df["filled_value_idr"].astype(float)
            rate_series_raw = rej_s / ord_s.replace(0, pd.NA)
            rate_s = rate_series_raw.dropna().tolist()
            lag_mask = brok_m_df["avg_lag_settle_days"].notna()
            lag_periods = brok_m_df.loc[lag_mask, "year_month"].tolist()
            lag_vals = brok_m_df.loc[lag_mask, "avg_lag_settle_days"].astype(float)

            ord_delta = compute_period_delta(ym_periods, ord_s.tolist(), data_until=data_until, lang=lang)
            rate_delta = compute_period_delta(
                ym_periods,
                [None if pd.isna(v) else float(v) for v in rate_series_raw.tolist()],
                data_until=data_until,
                lang=lang,
                is_percentage=True,
                invert_good=True,
            )
            val_delta = compute_period_delta(ym_periods, val_s.tolist(), data_until=data_until, lang=lang)
            lag_delta = compute_period_delta(lag_periods, lag_vals.tolist(), data_until=data_until, lang=lang, invert_good=True)

            tot_ord = float(ord_s.sum())
            tot_rej = float(rej_s.sum())
            tot_val = float(val_s.sum())
            kpi_specs = [
                KpiSpec(
                    key="ov_orders",
                    label=t("overview.kpi_total_orders", lang=lang),
                    value=fmt_number(tot_ord, 0, lang=lang),
                    icon="orders",
                    delta_text=ord_delta.text,
                    delta_direction=ord_delta.direction,
                    delta_tone=ord_delta.tone,
                    delta_period=ord_delta.period_label,
                    sparkline=ord_s.tolist(),
                    info_body=t("kpi_def.ov_orders", lang=lang),
                    info_source="mart.brokerage_daily",
                ),
                KpiSpec(
                    key="ov_rejected",
                    label=t("overview.kpi_rejected_share", lang=lang),
                    value=fmt_pct(tot_rej / tot_ord if tot_ord else 0.0, 2, lang=lang),
                    icon="alert",
                    target_actual=(tot_rej / tot_ord) if tot_ord else None,
                    delta_text=rate_delta.text,
                    delta_direction=rate_delta.direction,
                    delta_tone=rate_delta.tone,
                    delta_period=rate_delta.period_label,
                    sparkline=rate_s,
                    info_body=t("kpi_def.ov_rejected_share", lang=lang),
                    info_source="mart.brokerage_daily",
                ),
                KpiSpec(
                    key="ov_val",
                    label=t("overview.kpi_filled_value", lang=lang),
                    value=fmt_idr(tot_val, compact=True, lang=lang),
                    icon="coins",
                    delta_text=val_delta.text,
                    delta_direction=val_delta.direction,
                    delta_tone=val_delta.tone,
                    delta_period=val_delta.period_label,
                    sparkline=val_s.tolist(),
                    info_body=t("kpi_def.ov_filled_val", lang=lang),
                    info_source="mart.brokerage_daily",
                ),
                KpiSpec(
                    key="ov_lag",
                    label=t("overview.kpi_settle_lag", lang=lang),
                    value=t("overview.kpi_days_unit", lang=lang, val=fmt_number(lag_vals.mean(), 2, lang=lang)) if not lag_vals.empty else "-",
                    icon="clock",
                    delta_text=lag_delta.text,
                    delta_direction=lag_delta.direction,
                    delta_tone=lag_delta.tone,
                    delta_period=lag_delta.period_label,
                    sparkline=lag_vals.tolist(),
                    info_body=t("kpi_def.ov_settle_lag", lang=lang),
                    info_source="mart.brokerage_daily",
                ),
            ]
        kpi_defs_for_about = [(s.label, s.info_body) for s in kpi_specs]

    render_kpi_row(kpi_specs, palette, lang=lang)

    # Perbaikan 12 butir 3: tepat satu grafik per varian; informasi grafik pendamping pindah ke tabel ringkas
    if has_exec:
        _render_exec_chart(exec_df, palette, lang, data_until)
        _render_exec_monthly_table(exec_df, brok_m_df if has_brok else pd.DataFrame(), palette, lang, data_until)
    else:
        _render_ops_daily_chart(brok_d_df, palette, lang)
        _render_ops_status_table(brok_ch_df, palette, lang)

    # B5: Detail tab [Tabel detail] [Unduhan] [Tentang data]
    tab_detail, tab_dl, tab_about = st.tabs(
        [t("tab.detail_table", lang=lang), t("tab.downloads", lang=lang), t("tab.about_data", lang=lang)]
    )

    sources = {}
    if has_exec:
        sources["exec"] = "overview.source_exec"
    if has_brok:
        sources["brok"] = "overview.source_brok"

    detail_df = pd.DataFrame()
    csv_bytes: bytes | None = None
    source_choice = next(iter(sources.keys()))
    detail_start, detail_end = start_date, end_date

    with tab_detail:
        if len(sources) > 1:
            d1, d2 = st.columns([1.6, 1.4])
            with d1:
                source_choice = st.selectbox(
                    t("common.table_source", lang=lang),
                    options=list(sources.keys()),
                    format_func=lambda k, _l=lang: t(sources[k], lang=_l),
                    key="ov_source",
                )
            with d2:
                search_q = st.text_input(
                    t("common.search", lang=lang),
                    placeholder=t("common.search_placeholder", lang=lang),
                    key="ov_search",
                )
        else:
            source_choice = next(iter(sources.keys()))
            search_q = st.text_input(
                t("common.search", lang=lang),
                placeholder=t("common.search_placeholder", lang=lang),
                key="ov_search",
            )

        effective_search = search_q.strip()
        try:
            if source_choice == "exec":
                detail_df, disp = run_detail_search(
                    lambda q: fetch_executive_monthly(session.conn, session.roles, detail_start, detail_end, search=q),
                    lambda df: _format_exec_df(df, data_until=data_until),
                    effective_search,
                )
            else:
                detail_df, disp = run_detail_search(
                    lambda q: fetch_brokerage_detail(session.conn, session.roles, detail_start, detail_end, search=q),
                    _format_brok_df,
                    effective_search,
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
                table_key="ov_tbl",
                filter_signature=(source_choice, detail_start, detail_end, effective_search),
                csv_filename=f"quantberg_overview_{source_choice}.csv",
                csv_button_key="ov_csv",
                lang=lang,
            )

    with tab_dl:
        render_downloads_tab_content(
            csv_bytes=csv_bytes,
            row_count=len(detail_df),
            total_db_rows=detail_total_rows(detail_df) if not detail_df.empty else 0,
            csv_filename=f"quantberg_overview_{source_choice}.csv",
            download_key="ov_csv_tab",
            date_window=(start_date, end_date),
            source_label=t(sources[source_choice], lang=lang),
            lang=lang,
        )

    with tab_about:
        marts_used = [m for m, ok in [("mart.executive_monthly", has_exec), ("mart.brokerage_daily", has_brok)] if ok]
        render_about_data_card(
            marts=marts_used,
            date_window=(min_d, max_d),
            kpi_definitions=kpi_defs_for_about,
            access_note=t("about.access_standard", lang=lang),
            lang=lang,
        )
