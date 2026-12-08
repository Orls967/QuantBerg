"""Halaman Pipeline & ETL / Pipeline & ETL (Perbaikan 12 butir 5).

Menggantikan halaman "Kualitas Data dan ETL". Urutan: status run terakhir, KPI bertarget, diagram
task DAG + daftar task + jadwal, riwayat 30 batch (volume fakta + karantina), kualitas data per
dimensi DAMA (batch terakhir dan 30 hari), lalu tab Tabel detail / Unduhan / Tentang data.

Sumber: audit.etl_batch, audit.dq_result, mart.pipeline_volume. Peran: khusus r_ops.
Tidak ada grafik Plotly di halaman ini; diagram memakai st.graphviz_chart (DOT statis).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from qb.app.auth import AuthSession
from qb.app.data import (
    DataAccessError,
    detail_total_rows,
    fetch_dq_results_detail,
    fetch_dq_results_for_batch,
    fetch_dq_summary_30d,
    fetch_etl_batches,
    fetch_pipeline_history_series,
    fetch_pipeline_kpis_30d,
    fetch_pipeline_status,
    fetch_pipeline_volume,
    get_date_bounds_for_dq,
    resolve_global_freshness,
)
from qb.app.i18n import fmt_date, fmt_duration, fmt_number, fmt_pct, get_lang, t, translate_columns, value_label
from qb.app.pipeline_meta import (
    CATCHUP,
    DQ_DIMENSIONS,
    MAX_ACTIVE_RUNS,
    PIPELINE_TASKS,
    RETRIES,
    RETRY_DELAY_MIN,
    SCHEDULE_CRON,
    SCHEDULE_TZ,
    STUCK_AFTER_HOURS,
    build_pipeline_dot,
    dq_dimension_for,
)
from qb.app.theme import ThemePalette, render_chart_title
from qb.app.ui import (
    KpiSpec,
    render_about_data_card,
    render_downloads_tab_content,
    render_kpi_row,
    render_page_header,
    render_paginated_table_with_csv,
    demo_frozen_lag_days,
    is_demo_frozen,
    run_detail_search,
    render_section_table,
)

_WIB = "Asia/Jakarta"
_FACT_NAMES = ("fact_order", "fact_trade", "fact_cash_movement", "fact_portfolio_monthly")


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _wib_date(value: Any) -> date | None:
    """Tanggal kalender WIB dari timestamp (tz-aware atau naif)."""
    if _is_missing(value):
        return None
    ts = pd.Timestamp(value)
    if ts.tzinfo is not None:
        ts = ts.tz_convert(_WIB)
    return ts.date()


def _fmt_window(ws: Any, we: Any, lang: str) -> str:
    """Jendela [ws, we) ditampilkan sebagai tanggal data inklusif: ws s.d. we - 1 hari."""
    d0, d1 = _wib_date(ws), _wib_date(we)
    if d0 is None or d1 is None:
        return "-"
    last = d1 - timedelta(days=1)
    if last <= d0:
        return fmt_date(d0, lang=lang)
    return f"{fmt_date(d0, lang=lang)} – {fmt_date(last, lang=lang)}"


def _fmt_ts(value: Any, lang: str) -> str:
    if _is_missing(value):
        return "-"
    ts = pd.Timestamp(value)
    if ts.tzinfo is not None:
        ts = ts.tz_convert(_WIB)
    return f"{fmt_date(ts.date(), lang=lang)} {ts.strftime('%H.%M' if lang == 'id' else '%H:%M')}"


@st.cache_data(ttl=600, show_spinner=False)
def _cached_volume(_conn: Any, roles: tuple[str, ...], batch_ids: tuple[int, ...]) -> pd.DataFrame:
    """View mart.pipeline_volume butuh ~3 detik (EXPLAIN ANALYZE); di-cache 10 menit.

    Kunci cache: peran + daftar batch, sehingga batch baru otomatis memicu query ulang.
    """
    return fetch_pipeline_volume(_conn, roles)


def _render_status_box(status: dict[str, Any], lang: str) -> None:
    render_chart_title(t("pipeline.status_title", lang=lang))
    if not status:
        st.info(t("common.no_data", lang=lang))
        return
    raw_status = str(status.get("status") or "")
    elapsed = status.get("elapsed_sec")
    finished = status.get("finished_at")
    is_running = raw_status == "RUNNING"
    end_txt = t("pipeline.still_running", lang=lang) if is_running else _fmt_ts(finished, lang)
    lines = [
        f"**{t('pipeline.lbl_batch', lang=lang)} {status.get('batch_id')}** · "
        f"{t('pipeline.lbl_status', lang=lang)}: **{value_label('batch_status', raw_status, lang)}**",
        f"{t('pipeline.lbl_time', lang=lang)}: {_fmt_ts(status.get('started_at'), lang)} – {end_txt}",
        f"{t('pipeline.lbl_duration', lang=lang)}: {fmt_duration(elapsed, lang=lang)}",
        f"{t('pipeline.lbl_data_until', lang=lang)}: **{fmt_date(status.get('data_until'), lang=lang)}**",
        f"{t('pipeline.lbl_dq_last', lang=lang)}: "
        + t(
            "pipeline.dq_last_value",
            lang=lang,
            crit=fmt_number(status.get("crit_failed_last") or 0, 0, lang=lang),
            warn=fmt_number(status.get("warn_failed_last") or 0, 0, lang=lang),
        ),
    ]
    stuck = is_running and elapsed is not None and float(elapsed) > STUCK_AFTER_HOURS * 3600
    if stuck:
        lines.append(f"**{t('pipeline.stuck', lang=lang, hours=STUCK_AFTER_HOURS)}**")
    body = "  \n".join(lines)
    if raw_status == "FAILED" or stuck:
        st.error(body)
    elif is_running:
        st.warning(body)
    else:
        st.success(body)
    st.caption(t("pipeline.data_until_note", lang=lang))


def _build_kpis(
    status: dict[str, Any],
    kpis: dict[str, Any],
    lang: str,
    demo_frozen: bool = False,
    demo_lag_days: int | None = None,
) -> list[KpiSpec]:
    """KPI Pipeline. Mode demo beku (12b butir 3): keterlambatan = tanggal run sukses terakhir
    (mart.app_freshness.last_success_at) - data_until, dengan keterangan kecil 'mode demo'."""
    rate = kpis.get("success_rate_30d")
    rate_f = float(rate) if rate is not None and not pd.isna(rate) else None
    crit = int(kpis.get("crit_failed_30d") or 0)
    lag = demo_lag_days if demo_frozen else status.get("lag_days")
    lag_f = float(lag) if lag is not None and not pd.isna(lag) else None
    runs = int(kpis.get("runs_30d") or 0)
    return [
        KpiSpec(
            key="pl_success_rate",
            label=t("pipeline.kpi_success", lang=lang),
            value=fmt_pct(rate_f, 1, lang=lang) if rate_f is not None else "-",
            icon="check",
            subtitle_text=t("pipeline.kpi_runs_sub", lang=lang, n=fmt_number(runs, 0, lang=lang)),
            target_actual=rate_f,
            info_body=t("kpi_def.pl_success", lang=lang),
            info_source="audit.etl_batch",
        ),
        KpiSpec(
            key="pl_crit_fail",
            label=t("pipeline.kpi_crit", lang=lang),
            value=fmt_number(crit, 0, lang=lang),
            icon="alert",
            target_actual=float(crit),
            info_body=t("kpi_def.pl_crit", lang=lang),
            info_source="audit.dq_result",
        ),
        KpiSpec(
            key="pl_lag_days",
            label=t("pipeline.kpi_lag", lang=lang),
            value=t("pipeline.lag_value", lang=lang, n=fmt_number(lag_f, 0, lang=lang)) if lag_f is not None else "-",
            icon="clock",
            subtitle_text=t("pipeline.lag_demo_sub", lang=lang) if demo_frozen else None,
            target_actual=lag_f,
            info_body=t("kpi_def.pl_lag", lang=lang),
            info_source="audit.etl_batch",
        ),
        KpiSpec(
            key="pl_quarantine",
            label=t("pipeline.kpi_quarantine", lang=lang),
            value=fmt_number(kpis.get("quarantine_rows_30d") or 0, 0, lang=lang),
            icon="shield",
            info_body=t("kpi_def.pl_quarantine", lang=lang),
            info_source="audit.etl_batch.row_counts",
        ),
    ]


def _render_dag_section(palette: ThemePalette, lang: str) -> None:
    render_chart_title(t("pipeline.dag_title", lang=lang))
    dot = build_pipeline_dot(
        fg=palette.text_primary,
        muted=palette.text_muted,
        border=palette.border_color,
        accent=palette.accent_primary,
        bg_node=palette.bg_card,
    )
    # 12b F-06: ukuran alami (tidak diperbesar), mengecil hanya bila lebih lebar dari wadah
    st.graphviz_chart(dot, width="content")
    st.caption(t("pipeline.dag_caption", lang=lang))

    tasks_df = pd.DataFrame(
        [
            {
                t("pipeline.col_task", lang=lang): task.full_id,
                t("pipeline.col_function", lang=lang): task.text("function", lang),
                t("pipeline.col_input", lang=lang): task.text("input", lang),
                t("pipeline.col_output", lang=lang): task.text("output", lang),
            }
            for task in PIPELINE_TASKS
        ]
    )
    render_section_table(t("pipeline.tasks_title", lang=lang), tasks_df, palette, max_height=420, lang=lang, wrap=True)

    render_chart_title(t("pipeline.schedule_title", lang=lang))
    items = [
        t("pipeline.schedule_cron", lang=lang, cron=SCHEDULE_CRON, tz=SCHEDULE_TZ),
        t("pipeline.schedule_catchup", lang=lang) if not CATCHUP else "catchup=True",
        t("pipeline.schedule_active", lang=lang, n=MAX_ACTIVE_RUNS),
        t("pipeline.schedule_retry", lang=lang, n=RETRIES, m=RETRY_DELAY_MIN),
        t("pipeline.schedule_crit", lang=lang),
    ]
    st.markdown("\n".join(f"- {it}" for it in items))


def build_history_table(history_df: pd.DataFrame, volume_df: pd.DataFrame | None, lang: str) -> pd.DataFrame:
    """Tabel riwayat run: satu baris per batch, baris fakta dijumlah dari mart.pipeline_volume."""
    if history_df is None or history_df.empty:
        return pd.DataFrame()
    vol: dict[int, int] = {}
    if volume_df is not None and not volume_df.empty:
        grouped = volume_df.groupby("batch_id")["row_count"].sum()
        vol = {int(k): int(v) for k, v in grouped.items()}
    rows = []
    for _, r in history_df.iterrows():
        bid = int(r["batch_id"])
        fact_rows = vol.get(bid)
        rows.append(
            {
                t("pipeline.col_batch", lang=lang): str(bid),
                t("pipeline.col_run_id", lang=lang): str(r.get("run_id") or "-"),
                t("pipeline.col_window", lang=lang): _fmt_window(r.get("window_start"), r.get("window_end"), lang),
                t("pipeline.col_status", lang=lang): value_label("batch_status", r.get("status"), lang),
                t("pipeline.col_started", lang=lang): _fmt_ts(r.get("started_at"), lang),
                t("pipeline.col_duration", lang=lang): fmt_duration(r.get("duration_sec"), lang=lang),
                t("pipeline.col_fact_rows", lang=lang): (
                    fmt_number(fact_rows, 0, lang=lang) if fact_rows is not None else ("-" if volume_df is None else "0")
                ),
                t("pipeline.col_quarantine", lang=lang): fmt_number(r.get("quarantine_rows") or 0, 0, lang=lang),
            }
        )
    return pd.DataFrame(rows)


def _dim_order(dim: str) -> int:
    return DQ_DIMENSIONS.index(dim) if dim in DQ_DIMENSIONS else len(DQ_DIMENSIONS)


def build_dq_dimension_table(
    dq_df: pd.DataFrame,
    lang: str,
    summary: bool = False,
    duplicate_rows: int | None = None,
) -> pd.DataFrame:
    """Hasil cek DQ dikelompokkan per dimensi DAMA. Keunikan diambil dari karantina duplikat (row_counts)."""
    records: list[tuple[int, dict[str, str]]] = []
    df = dq_df if dq_df is not None else pd.DataFrame()
    for _, r in df.iterrows():
        dim = dq_dimension_for(r["check_name"])
        if summary:
            failed_runs = int(r.get("failed_runs") or 0)
            result = t("pipeline.result_pass" if failed_runs == 0 else "pipeline.result_fail", lang=lang)
        else:
            result = t("pipeline.result_pass" if bool(r.get("passed")) else "pipeline.result_fail", lang=lang)
        row = {
            t("pipeline.col_dimension", lang=lang): t(f"dq_dim.{dim}", lang=lang),
            t("pipeline.col_check", lang=lang): f"{value_label('dq_check', r['check_name'], lang)} ({r['check_name']})",
            t("pipeline.col_table", lang=lang): str(r.get("table_name") or "-"),
            t("pipeline.col_severity", lang=lang): str(r.get("severity") or "-"),
            t("pipeline.col_failed_rows", lang=lang): fmt_number(r.get("failed_rows") or 0, 0, lang=lang),
        }
        if summary:
            row[t("pipeline.col_failed_runs", lang=lang)] = (
                f"{fmt_number(failed_runs, 0, lang=lang)} / {fmt_number(r.get('runs') or 0, 0, lang=lang)}"
            )
        row[t("pipeline.col_result", lang=lang)] = result
        records.append((_dim_order(dim), row))

    has_uniqueness = any(dq_dimension_for(c) == "uniqueness" for c in df.get("check_name", []))
    if not has_uniqueness:
        uniq = {
            t("pipeline.col_dimension", lang=lang): t("dq_dim.uniqueness", lang=lang),
            t("pipeline.col_check", lang=lang): t("pipeline.uniqueness_check", lang=lang),
            t("pipeline.col_table", lang=lang): "audit.dq_quarantine",
            t("pipeline.col_severity", lang=lang): "-",
            t("pipeline.col_failed_rows", lang=lang): (
                fmt_number(duplicate_rows, 0, lang=lang) if duplicate_rows is not None else "-"
            ),
        }
        if summary:
            uniq[t("pipeline.col_failed_runs", lang=lang)] = "-"
        uniq[t("pipeline.col_result", lang=lang)] = t("pipeline.result_logged", lang=lang)
        records.append((_dim_order("uniqueness"), uniq))

    records.sort(key=lambda x: x[0])
    return pd.DataFrame([r for _, r in records])


def _format_detail_df(df: pd.DataFrame, source_choice: str, lang: str) -> pd.DataFrame:
    """Format tampilan tabel detail Pipeline (hasil DQ / batch ETL); urutan & jumlah baris tetap."""
    disp = df.copy()
    if disp.empty:
        return translate_columns(disp, lang=lang)
    if source_choice == "results":
        disp["check_name"] = disp["check_name"].map(lambda c: f"{value_label('dq_check', c, lang)} ({c})")
        disp["failed_rows"] = disp["failed_rows"].map(lambda v: fmt_number(v, 0, lang=lang))
        disp["passed"] = disp["passed"].map(
            lambda v: t("pipeline.result_pass" if bool(v) else "pipeline.result_fail", lang=lang)
        )
        disp["checked_at"] = disp["checked_at"].map(lambda v: _fmt_ts(v, lang))
    else:
        for col in ("window_start", "window_end", "started_at", "finished_at"):
            disp[col] = disp[col].map(lambda v: _fmt_ts(v, lang))
        disp["duration_sec"] = disp["duration_sec"].map(lambda v: fmt_duration(v, lang=lang))
        if "running_age_sec" in disp.columns:
            disp["running_age_sec"] = disp["running_age_sec"].map(lambda v: fmt_duration(v, lang=lang))
        disp["status"] = disp["status"].map(lambda v: value_label("batch_status", v, lang))
    return translate_columns(disp, lang=lang)


def render(session: AuthSession, palette: ThemePalette) -> None:
    lang = get_lang()

    try:
        min_d, max_d = get_date_bounds_for_dq(session.conn, session.roles)
        status = fetch_pipeline_status(session.conn, session.roles)
        kpis = fetch_pipeline_kpis_30d(session.conn, session.roles)
        history_df = fetch_pipeline_history_series(session.conn, session.roles, limit=30)
    except DataAccessError:
        st.error(t("common.db_error", lang=lang))
        return

    render_page_header(
        "pipeline",
        session,
        palette,
        latest_date=status.get("data_until") if status else max_d,
        subtitle_key="pipeline.subtitle",
        purpose_key="pipeline",
    )

    # 1. Status run terakhir
    _render_status_box(status, lang)

    # KPI bertarget (asumsi, qb/app/kpi_targets.py)
    demo_frozen = is_demo_frozen()
    demo_lag: int | None = None
    if demo_frozen:
        fr_until, fr_last_ok = resolve_global_freshness(session.conn, session.roles)
        demo_lag = demo_frozen_lag_days(fr_until, fr_last_ok)
    kpi_specs = _build_kpis(status, kpis, lang, demo_frozen=demo_frozen, demo_lag_days=demo_lag)
    render_kpi_row(kpi_specs, palette, lang=lang)

    # 2. Diagram task DAG + daftar task + jadwal
    _render_dag_section(palette, lang)

    # 3. Riwayat run 30 batch + volume fakta (view, di-cache)
    volume_df: pd.DataFrame | None
    batch_ids = tuple(int(b) for b in history_df["batch_id"].tolist()) if not history_df.empty else ()
    try:
        volume_df = _cached_volume(session.conn, tuple(session.roles), batch_ids)
    except (DataAccessError, PermissionError):
        volume_df = None
        st.warning(t("pipeline.volume_error", lang=lang))
    render_section_table(
        t("pipeline.history_title", lang=lang),
        build_history_table(history_df, volume_df, lang),
        palette,
        caption=t("pipeline.history_caption", lang=lang),
        max_height=420,
        lang=lang,
    )

    # 4. Kualitas data per dimensi DAMA
    last_batch = status.get("batch_id") if status else None
    dup_last: int | None = None
    if last_batch is not None and not history_df.empty and "duplicate_rows" in history_df.columns:
        match = history_df[history_df["batch_id"] == last_batch]
        if not match.empty:
            dup_last = int(match["duplicate_rows"].iloc[0] or 0)
    dup_30d = int(pd.to_numeric(history_df.get("duplicate_rows", pd.Series(dtype=float))).fillna(0).sum()) if not history_df.empty else None
    try:
        dq_last_df = fetch_dq_results_for_batch(session.conn, session.roles, int(last_batch)) if last_batch is not None else pd.DataFrame()
        dq_30d_df = fetch_dq_summary_30d(session.conn, session.roles)
    except DataAccessError:
        st.error(t("common.db_error", lang=lang))
        return
    if last_batch is not None:
        render_section_table(
            t("pipeline.dq_title_last", lang=lang, batch_id=last_batch),
            build_dq_dimension_table(dq_last_df, lang, summary=False, duplicate_rows=dup_last),
            palette,
            max_height=480,
            lang=lang,
        )
    render_section_table(
        t("pipeline.dq_title_30d", lang=lang),
        build_dq_dimension_table(dq_30d_df, lang, summary=True, duplicate_rows=dup_30d),
        palette,
        caption=t("pipeline.dq_caption", lang=lang),
        max_height=520,
        lang=lang,
    )

    # 6. Tab detail / unduhan / tentang data
    tab_detail, tab_dl, tab_about = st.tabs(
        [t("tab.detail_table", lang=lang), t("tab.downloads", lang=lang), t("tab.about_data", lang=lang)]
    )
    sources = {"results": "dq.source_results", "batches": "dq.source_batches"}
    detail_df = pd.DataFrame()
    csv_bytes: bytes | None = None
    source_choice = "results"

    with tab_detail:
        d1, d2 = st.columns([1.6, 1.4])
        with d1:
            source_choice = st.selectbox(
                t("common.table_source", lang=lang),
                options=list(sources.keys()),
                format_func=lambda k, _l=lang: t(sources[k], lang=_l),
                key="pl_source",
            )
        with d2:
            search_q = st.text_input(
                t("common.search", lang=lang),
                placeholder=t("common.search_placeholder", lang=lang),
                key="pl_search",
            )
        try:
            if source_choice == "results":
                fetch_fn = lambda q: fetch_dq_results_detail(session.conn, session.roles, min_d, max_d, search=q)  # noqa: E731
            else:
                fetch_fn = lambda q: fetch_etl_batches(session.conn, session.roles, min_d, max_d, search=q)  # noqa: E731
            detail_df, disp = run_detail_search(
                fetch_fn, lambda df: _format_detail_df(df, source_choice, lang), search_q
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
                table_key="pl_tbl",
                filter_signature=(source_choice, search_q),
                csv_filename=f"quantberg_pipeline_{source_choice}.csv",
                csv_button_key="pl_csv",
                lang=lang,
            )

    with tab_dl:
        render_downloads_tab_content(
            csv_bytes=csv_bytes,
            row_count=len(detail_df),
            total_db_rows=detail_total_rows(detail_df) if not detail_df.empty else 0,
            csv_filename=f"quantberg_pipeline_{source_choice}.csv",
            download_key="pl_csv_tab",
            date_window=(min_d, max_d),
            source_label=t(sources[source_choice], lang=lang),
            lang=lang,
        )

    with tab_about:
        render_about_data_card(
            marts=["audit.etl_batch", "audit.dq_result", "mart.pipeline_volume"],
            date_window=(min_d, max_d),
            kpi_definitions=[(s.label, s.info_body) for s in kpi_specs],
            access_note=t("about.access_ops_audit", lang=lang),
            lang=lang,
        )
