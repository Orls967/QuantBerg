"""Halaman 5: Pasar / Market.

Mart:
- r_ops, r_exec: market_daily + trade_cube_daily (selalu diagregasi di SQL)
- r_marketing: market_daily
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from qb.app.auth import AuthSession
from qb.app.charts import apply_compact_numeric_axis, apply_yearly_date_ticks
from qb.app.data import (
    DataAccessError,
    detail_total_rows,
    fetch_market_daily,
    fetch_market_daily_series,
    fetch_market_kpis,
    fetch_market_panic_comparison,
    fetch_trade_cube_instrument_detail,
    fetch_trade_cube_sector_agg,
    get_date_bounds_for_market,
)
from qb.app.i18n import (
    channel_label,
    fmt_date,
    fmt_idr,
    fmt_number,
    fmt_pct,
    get_lang,
    t,
    to_plot_dates,
    translate_columns,
    value_label,
)
from qb.app.pages_registry import can_access_mart
from qb.app.theme import PLOTLY_CONFIG, ThemePalette, render_chart_title, style_figure
from qb.app.ui import (
    KpiSpec,
    SeriesDelta,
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


def _format_market_df(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return translate_columns(df)
    out = df.sort_values("full_date", ascending=False).copy()
    out["full_date"] = out["full_date"].map(fmt_date)
    out["ihsg_close"] = out["ihsg_close"].map(lambda v: fmt_number(v, 2))
    out["ihsg_return"] = out["ihsg_return"].map(lambda v: fmt_pct(v, 2, is_ratio=True))
    out["orders"] = out["orders"].map(lambda v: fmt_number(v, 0))
    out["sell_orders"] = out["sell_orders"].map(lambda v: fmt_number(v, 0))
    out["sell_ratio"] = out["sell_ratio"].map(lambda v: fmt_pct(v, 2, is_ratio=True))
    out["net_cash_flow_idr"] = out["net_cash_flow_idr"].map(lambda v: fmt_idr(v, decimals=0))
    out["is_panic_day"] = out["is_panic_day"].map(lambda v: t("common.yes") if bool(v) else t("common.no"))
    return translate_columns(out)


def _format_cube_df(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return translate_columns(df)
    lang = get_lang()
    out = df.copy()
    if "asset_class" in out.columns:
        out["asset_class"] = out["asset_class"].map(lambda v: value_label("asset_class", v, lang))
    if "sector" in out.columns:
        out["sector"] = out["sector"].map(lambda v: value_label("sector", v, lang))
    if "channel_group" in out.columns:
        out["channel_group"] = out["channel_group"].map(lambda v: channel_label(v, lang))
    if "side" in out.columns:
        out["side"] = out["side"].map(lambda v: value_label("side", v, lang))
    out["trades"] = out["trades"].map(lambda v: fmt_number(v, 0))
    out["units"] = out["units"].map(lambda v: fmt_number(v, 2))
    out["gross_value_idr"] = out["gross_value_idr"].map(lambda v: fmt_idr(v, decimals=0))
    out["fee_idr"] = out["fee_idr"].map(lambda v: fmt_idr(v, decimals=0))
    return translate_columns(out)


def build_sector_table(cube_sec_df: pd.DataFrame, lang: str) -> pd.DataFrame:
    """Kubus transaksi per sektor (beli vs jual), pengganti grafik kubus sektor; urut nilai bruto terbesar."""
    if cube_sec_df.empty:
        return pd.DataFrame()
    df = cube_sec_df.copy()
    df["gross_value_idr"] = df["gross_value_idr"].astype(float)
    buy = df[df["side"] == "BUY"].groupby("sector")["gross_value_idr"].sum()
    sell = df[df["side"] == "SELL"].groupby("sector")["gross_value_idr"].sum()
    agg = df.groupby("sector", as_index=False).agg(trades=("trades", "sum"), gross_value_idr=("gross_value_idr", "sum"), fee_idr=("fee_idr", "sum"))
    agg["buy_value"] = agg["sector"].map(buy).fillna(0.0)
    agg["sell_value"] = agg["sector"].map(sell).fillna(0.0)
    agg = agg.sort_values("gross_value_idr", ascending=False)
    return pd.DataFrame(
        {
            t("col.sector", lang=lang): agg["sector"].map(lambda v: value_label("sector", v, lang)),
            t("market.col_buy_value", lang=lang): agg["buy_value"].map(lambda v: fmt_idr(v, compact=True, lang=lang)),
            t("market.col_sell_value", lang=lang): agg["sell_value"].map(lambda v: fmt_idr(v, compact=True, lang=lang)),
            t("col.gross_value_idr", lang=lang): agg["gross_value_idr"].map(lambda v: fmt_idr(v, compact=True, lang=lang)),
            t("col.trades", lang=lang): agg["trades"].map(lambda v: fmt_number(v, 0, lang=lang)),
            t("col.fee_idr", lang=lang): agg["fee_idr"].map(lambda v: fmt_idr(v, compact=True, lang=lang)),
        }
    )


def build_panic_table(panic_cmp_df: pd.DataFrame, lang: str) -> pd.DataFrame:
    """Perbandingan hari Panic Sell vs hari normal (pengganti grafik perbandingan)."""
    if panic_cmp_df.empty:
        return pd.DataFrame()
    df = panic_cmp_df.sort_values("is_panic_day", ascending=False)
    return pd.DataFrame(
        {
            t("market.col_day_type", lang=lang): [
                t("market.series_panic_day" if bool(v) else "market.series_normal_day", lang=lang) for v in df["is_panic_day"]
            ],
            t("market.col_days", lang=lang): [fmt_number(v, 0, lang=lang) for v in df["days"]],
            t("col.sell_ratio", lang=lang): [fmt_pct(v, 2, is_ratio=True, lang=lang) for v in df["avg_sell_ratio"]],
            t("market.col_avg_orders", lang=lang): [fmt_number(v, 0, lang=lang) for v in df["avg_orders"]],
            t("market.col_avg_net_cash", lang=lang): [fmt_idr(v, compact=True, lang=lang) for v in df["avg_net_cash_flow_idr"]],
        }
    )


def render(session: AuthSession, palette: ThemePalette) -> None:
    lang = get_lang()
    has_cube = can_access_mart(session.roles, "trade_cube_daily")

    try:
        min_d, max_d = get_date_bounds_for_market(session.conn, session.roles)
    except DataAccessError:
        st.error(t("common.db_error", lang=lang))
        return

    render_page_header(
        "market", session, palette, latest_date=max_d, subtitle_key="market.subtitle", purpose_key="market"
    )
    start_date, end_date, extra_cols = render_period_filter_bar(
        prefix="mkt",
        min_d=min_d,
        max_d=max_d,
        start_key="mkt_start",
        end_key="mkt_end",
        lang=lang,
        extra_cols_spec=[1.45],
    )
    with extra_cols[0]:
        panic_only = st.checkbox(t("market.filter_panic_only", lang=lang), value=False, key="mkt_panic_only")

    skel_kpi = st.empty()
    skel_chart = st.empty()
    render_loading_skeleton(skel_kpi, "kpi")
    render_loading_skeleton(skel_chart, "chart")

    try:
        kpis = fetch_market_kpis(session.conn, session.roles, start_date, end_date, panic_only=panic_only)
        # Seri lengkap tanpa LIMIT, hanya hari bursa (ihsg_close tidak kosong)
        mkt_series_df = fetch_market_daily_series(
            session.conn,
            session.roles,
            start_date,
            end_date,
            panic_only=panic_only,
            trading_days_only=True,
        )
        cube_sec_df = fetch_trade_cube_sector_agg(session.conn, session.roles, start_date, end_date) if has_cube else pd.DataFrame()
        panic_cmp_df = (
            fetch_market_panic_comparison(session.conn, session.roles, start_date, end_date)
            if not has_cube
            else pd.DataFrame()
        )
    except DataAccessError:
        skel_kpi.empty()
        skel_chart.empty()
        st.error(t("common.db_error", lang=lang))
        return

    skel_kpi.empty()
    skel_chart.empty()

    ihsg_spark: list[float] = []
    sell_spark: list[float] = []
    cash_spark: list[float] = []
    ihsg_delta = SeriesDelta(None)
    sell_delta = SeriesDelta(None)
    if not mkt_series_df.empty:
        ord_m = mkt_series_df.dropna(subset=["ihsg_close"]).sort_values("full_date")
        ihsg_tail = ord_m.tail(12)
        ihsg_spark = ihsg_tail["ihsg_close"].astype(float).tolist()
        sell_valid = ord_m.dropna(subset=["sell_ratio"]).tail(12)
        sell_spark = sell_valid["sell_ratio"].astype(float).tolist()
        cash_spark = ord_m["net_cash_flow_idr"].dropna().astype(float).tail(12).tolist()
        ihsg_delta = compute_period_delta(
            ihsg_tail["full_date"].tolist(), ihsg_spark, lang=lang, period_granularity="day"
        )
        sell_delta = compute_period_delta(
            sell_valid["full_date"].tolist(),
            sell_spark,
            lang=lang,
            invert_good=True,
            is_percentage=True,
            period_granularity="day",
        )

    kpi_specs = [
        KpiSpec(
            key="mkt_ihsg",
            label=t("market.kpi_ihsg_close", lang=lang),
            value=fmt_number(kpis.get("latest_ihsg_close"), 2, lang=lang),
            icon="chart",
            delta_text=ihsg_delta.text,
            delta_direction=ihsg_delta.direction,
            delta_tone=ihsg_delta.tone,
            delta_period=ihsg_delta.period_label,
            sparkline=ihsg_spark,
            info_body=t("kpi_def.market_ihsg", lang=lang),
            info_source="mart.market_daily",
        ),
        KpiSpec(
            key="mkt_panic",
            label=t("market.kpi_panic_days", lang=lang),
            value=fmt_number(kpis.get("panic_days", 0), 0, lang=lang),
            icon="flame",
            info_body=t("kpi_def.market_panic", lang=lang),
            info_source="mart.market_daily",
        ),
        KpiSpec(
            key="mkt_sell",
            label=t("market.kpi_avg_sell_ratio", lang=lang),
            value=fmt_pct(kpis.get("avg_sell_ratio"), 2, lang=lang),
            icon="percent",
            delta_text=sell_delta.text,
            delta_direction=sell_delta.direction,
            delta_tone=sell_delta.tone,
            delta_period=sell_delta.period_label,
            sparkline=sell_spark,
            info_body=t("kpi_def.market_sell_ratio", lang=lang),
            info_source="mart.market_daily",
        ),
        KpiSpec(
            key="mkt_cash",
            label=t("market.kpi_net_cash", lang=lang),
            value=fmt_idr(kpis.get("total_net_cash_idr", 0), compact=True, lang=lang),
            icon="activity",
            sparkline=cash_spark,
            info_body=t("kpi_def.market_net_cash", lang=lang),
            info_source="mart.market_daily",
        ),
    ]
    render_kpi_row(kpi_specs, palette, lang=lang)

    # Perbaikan 12 butir 3: satu grafik (IHSG + order jual nasabah); kubus sektor & perbandingan panic -> tabel
    render_chart_title(t("market.chart_ihsg_sell_orders", lang=lang))
    ihsg_valid = (
        mkt_series_df.dropna(subset=["ihsg_close"]).sort_values("full_date", ascending=True).copy()
        if not mkt_series_df.empty
        else pd.DataFrame()
    )
    if ihsg_valid.empty:
        st.info(t("common.no_data", lang=lang))
    else:
        ihsg_valid["dt_x"] = to_plot_dates(ihsg_valid["full_date"])
        fig1 = go.Figure()
        fig1.add_trace(
            go.Scatter(
                name=t("market.series_ihsg_close", lang=lang),
                x=ihsg_valid["dt_x"],
                y=ihsg_valid["ihsg_close"].astype(float),
                mode="lines",
                connectgaps=True,
                line=dict(color=palette.benchmark_color, width=2.2),
                customdata=[fmt_number(v, 2, lang=lang) for v in ihsg_valid["ihsg_close"]],
                hovertemplate="%{x|%d %b %Y}: %{customdata}<extra>" + t("market.series_ihsg_close", lang=lang) + "</extra>",
            )
        )
        sell_lbls = [fmt_number(v, 0, lang=lang) for v in ihsg_valid["sell_orders"]]
        fig1.add_trace(
            go.Bar(
                name=t("market.series_sell_orders", lang=lang),
                x=ihsg_valid["dt_x"],
                y=ihsg_valid["sell_orders"].astype(float),
                yaxis="y2",
                marker_color=palette.chart_sequence[0],
                opacity=0.45,
                customdata=sell_lbls,
                hovertemplate="%{x|%d %b %Y}: %{customdata}<extra>" + t("market.series_sell_orders", lang=lang) + "</extra>",
            )
        )
        panic_pts = ihsg_valid[ihsg_valid["is_panic_day"].astype(bool)]
        if not panic_pts.empty:
            fig1.add_trace(
                go.Scatter(
                    name=t("market.series_panic_day", lang=lang),
                    x=panic_pts["dt_x"],
                    y=panic_pts["ihsg_close"].astype(float),
                    mode="markers",
                    marker=dict(color=palette.chart_sequence[1], size=9, symbol="diamond"),
                    customdata=[fmt_number(v, 2, lang=lang) for v in panic_pts["ihsg_close"]],
                    hovertemplate="%{x|%d %b %Y}: %{customdata}<extra>" + t("market.series_panic_day", lang=lang) + "</extra>",
                )
            )
        style_figure(
            fig1,
            palette,
            xaxis_title=t("col.full_date", lang=lang),
            yaxis_title=t("market.axis_ihsg", lang=lang),
            xaxis_type="date",
            legend_position="top",
            right_margin=78,
        )
        fig1.update_layout(
            yaxis2=dict(
                overlaying="y",
                side="right",
                showgrid=False,
                rangemode="tozero",
                automargin=True,
                title=dict(text=t("market.axis_sell_orders", lang=lang), font=dict(color=palette.text_muted), standoff=12),
                tickfont=dict(color=palette.text_primary),
            )
        )
        apply_compact_numeric_axis(fig1, ihsg_valid["sell_orders"].astype(float).tolist(), axis="y2", lang=lang, nticks=5, include_zero=True)
        apply_yearly_date_ticks(fig1, ihsg_valid["full_date"], lang=lang, max_ticks=6)
        st.plotly_chart(fig1, width="stretch", theme=None, config=PLOTLY_CONFIG, key="mkt_chart_main")

    if has_cube:
        render_section_table(t("market.chart_sector_cube", lang=lang), build_sector_table(cube_sec_df, lang), palette, lang=lang)
    else:
        render_section_table(t("market.chart_panic_compare", lang=lang), build_panic_table(panic_cmp_df, lang), palette, lang=lang)

    # B5: Detail tabs [Tabel detail] [Unduhan] [Tentang data]
    tab_detail, tab_dl, tab_about = st.tabs(
        [t("tab.detail_table", lang=lang), t("tab.downloads", lang=lang), t("tab.about_data", lang=lang)]
    )
    sources = {"market": "market.source_market_daily"}
    if has_cube:
        sources["cube"] = "market.source_trade_cube"

    detail_df = pd.DataFrame()
    csv_bytes: bytes | None = None
    source_choice = "market"
    with tab_detail:
        if has_cube:
            d1, d2 = st.columns([1.6, 1.4])
            with d1:
                source_choice = st.selectbox(
                    t("common.table_source", lang=lang),
                    options=list(sources.keys()),
                    format_func=lambda k, _l=lang: t(sources[k], lang=_l),
                    key="mkt_source",
                )
            with d2:
                search_q = st.text_input(
                    t("common.search", lang=lang),
                    placeholder=t("common.search_placeholder", lang=lang),
                    key="mkt_search",
                )
        else:
            source_choice = "market"
            search_q = st.text_input(
                t("common.search", lang=lang),
                placeholder=t("common.search_placeholder", lang=lang),
                key="mkt_search",
            )

        trading_days_only = True
        if source_choice == "market":
            trading_days_only = st.checkbox(
                t("market.filter_trading_days_only", lang=lang),
                value=True,
                key="mkt_trading_days_only",
            )

        eff_search = search_q.strip()
        try:
            if source_choice == "market":
                detail_df, disp = run_detail_search(
                    lambda q: fetch_market_daily(
                        session.conn,
                        session.roles,
                        start_date,
                        end_date,
                        panic_only=panic_only,
                        trading_days_only=trading_days_only,
                        search=q,
                    ),
                    _format_market_df,
                    eff_search,
                )
            else:
                detail_df, disp = run_detail_search(
                    lambda q: fetch_trade_cube_instrument_detail(
                        session.conn, session.roles, start_date, end_date, search=q, sector=None
                    ),
                    _format_cube_df,
                    eff_search,
                )
        except DataAccessError:
            st.error(t("common.db_error", lang=lang))
            return

        if detail_df.empty:
            st.info(t("common.no_data", lang=lang))
        else:
            order_kind = "top" if source_choice == "cube" else "recent"
            csv_bytes = render_paginated_table_with_csv(
                display_df=disp,
                raw_df=detail_df,
                total_db_rows=detail_total_rows(detail_df),
                palette=palette,
                table_key="mkt_tbl",
                filter_signature=(source_choice, start_date, end_date, panic_only, trading_days_only, eff_search),
                csv_filename=f"quantberg_market_{source_choice}.csv",
                csv_button_key="mkt_csv",
                lang=lang,
                order_kind=order_kind,
            )

    with tab_dl:
        render_downloads_tab_content(
            csv_bytes=csv_bytes,
            row_count=len(detail_df),
            total_db_rows=detail_total_rows(detail_df) if not detail_df.empty else 0,
            csv_filename=f"quantberg_market_{source_choice}.csv",
            download_key="mkt_csv_tab",
            date_window=(start_date, end_date),
            source_label=t(sources[source_choice], lang=lang),
            lang=lang,
        )

    with tab_about:
        marts_used = ["mart.market_daily"] + (["mart.trade_cube_daily"] if has_cube else [])
        render_about_data_card(
            marts=marts_used,
            date_window=(min_d, max_d),
            kpi_definitions=[(s.label, s.info_body) for s in kpi_specs],
            access_note=t("about.access_standard", lang=lang),
            lang=lang,
        )
