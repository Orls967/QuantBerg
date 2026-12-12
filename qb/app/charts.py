"""Pembangun grafik murni (tanpa streamlit) agar logika skala dapat diuji dengan pytest."""
from __future__ import annotations

import math
from datetime import date
from dataclasses import dataclass
from typing import Any, Callable, Sequence

import pandas as pd
import plotly.graph_objects as go

from qb.app.i18n import fmt_compact, fmt_month_label, fmt_number, is_partial_month, t, to_plot_dates
from qb.app.theme import ThemePalette, style_figure

FINISHED_STATUSES_EXCLUDED: tuple[str, ...] = ("RUNNING",)
OUTLIER_FACTOR = 3.0  # maks > 3x persentil-95 dianggap outlier, sumbu dipotong di P95


def build_tooltip(
    rows: Sequence[tuple[str, Sequence[Any]]],
    lang: str = "id",
    lead: Sequence[Any] | None = None,
    flag: tuple[str, Sequence[bool]] | None = None,
) -> dict[str, Any]:
    """Tooltip seragam semua grafik (Perbaikan 13 B1): satu baris "Label: nilai" per data.

    rows: (kunci i18n label, nilai yang sudah diformat per titik). lead: nilai mentah di customdata[0] untuk
    interaksi klik, tidak ditampilkan. flag: baris "Label: Ya" yang hanya muncul di titik bernilai True.
    """
    columns: list[list[Any]] = [list(lead)] if lead is not None else []
    lines: list[str] = []
    for key, values in rows:
        lines.append(f"{t(key, lang=lang)}: %{{customdata[{len(columns)}]}}")
        columns.append(list(values))
    template = "<br>".join(lines)
    if flag is not None:
        key, marks = flag
        text = f"<br>{t(key, lang=lang)}: {t('common.yes', lang=lang)}"
        template += f"%{{customdata[{len(columns)}]}}"
        columns.append([text if bool(m) else "" for m in marks])
    return {"customdata": [list(point) for point in zip(*columns)], "hovertemplate": template + "<extra></extra>"}


def fmt_signed_pp(value: Any, lang: str = "id") -> str:
    """Selisih dua rasio sebagai poin persentase bertanda: 0.0123 -> '+1,23 pp' (ID) / '+1.23 pp' (EN)."""
    if value is None or pd.isna(value):
        return "-"
    pts = round(float(value) * 100.0, 2)
    sign = "+" if pts > 0 else ("-" if pts < 0 else "")
    return f"{sign}{fmt_number(abs(pts), 2, lang=lang)} pp"


@dataclass(frozen=True)
class BatchDurationSplit:
    finished: pd.DataFrame  # batch selesai (finished_at terisi, status bukan RUNNING)
    running: pd.DataFrame  # batch belum selesai: sedang berjalan atau macet


def split_batches_by_completion(df: pd.DataFrame) -> BatchDurationSplit:
    """Pisahkan batch selesai dari batch RUNNING / finished_at kosong.

    Durasi hanya bermakna untuk batch yang sudah selesai. Batch yang belum selesai
    tidak boleh ikut grafik durasi (umur batch macet bisa berminggu-minggu).
    """
    if df.empty:
        return BatchDurationSplit(df.copy(), df.copy())
    status = df["status"].astype(str).str.upper()
    finished_at = df["finished_at"] if "finished_at" in df.columns else pd.Series([None] * len(df), index=df.index)
    is_running = status.isin(FINISHED_STATUSES_EXCLUDED) | finished_at.isna()
    finished = df[~is_running].copy()
    finished = finished[finished["duration_sec"].notna()]
    return BatchDurationSplit(finished.reset_index(drop=True), df[is_running].reset_index(drop=True))


def percentile(values: Sequence[float], pct: float) -> float:
    """Persentil dengan interpolasi linear (setara numpy 'linear')."""
    vals = sorted(float(v) for v in values if v is not None and not math.isnan(float(v)))
    if not vals:
        return 0.0
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * pct / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    if lo == hi:
        return vals[int(k)]
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


@dataclass(frozen=True)
class DurationAxis:
    unit: str  # "sec" atau "min"
    divisor: float
    y_max: float | None  # None = autoscale
    clipped_count: int


def robust_duration_axis(durations_sec: Sequence[float]) -> DurationAxis:
    """Pilih satuan (detik/menit) dan batas sumbu tahan outlier (P95)."""
    vals = [float(v) for v in durations_sec if v is not None and not math.isnan(float(v))]
    if not vals:
        return DurationAxis("sec", 1.0, None, 0)
    p95 = percentile(vals, 95)
    vmax = max(vals)
    unit, divisor = ("min", 60.0) if p95 >= 120 else ("sec", 1.0)
    if p95 > 0 and vmax > OUTLIER_FACTOR * p95:
        cap = p95 * 1.2
        clipped = sum(1 for v in vals if v > cap)
        return DurationAxis(unit, divisor, cap / divisor, clipped)
    return DurationAxis(unit, divisor, None, 0)


def build_batch_duration_figure(
    finished: pd.DataFrame,
    palette: ThemePalette,
    title: str,
    xaxis_title: str,
    yaxis_title_fn: Callable[[str], str],
    duration_label_fn: Callable[[float], str],
    status_label_fn: Callable[[str], str] = str,
    log_scale: bool = False,
) -> tuple[go.Figure, DurationAxis]:
    """Grafik durasi batch selesai berurutan numerik menurut batch_id (1..N). Batch RUNNING sudah dibuang."""
    asc = finished.copy()
    asc["batch_id"] = asc["batch_id"].astype(int)
    asc = asc.sort_values("batch_id", ascending=True)
    durations = asc["duration_sec"].astype(float).tolist()
    axis = robust_duration_axis(durations)
    if log_scale:
        axis = DurationAxis(axis.unit, axis.divisor, None, 0)
    fig = go.Figure()
    for idx, st_name in enumerate(sorted(asc["status"].astype(str).unique())):
        sub = asc[asc["status"].astype(str) == st_name]
        secs = sub["duration_sec"].astype(float)
        y_vals = (secs / axis.divisor).tolist()
        labels = [duration_label_fn(s) for s in secs]
        text = [
            (lbl if axis.y_max is not None and y > axis.y_max else "")
            for lbl, y in zip(labels, y_vals)
        ]
        fig.add_trace(
            go.Bar(
                name=status_label_fn(st_name),
                x=sub["batch_id"].astype(int).tolist(),
                y=y_vals,
                text=text,
                textposition="inside",
                insidetextanchor="end",
                customdata=labels,
                hovertemplate="Batch %{x}: %{customdata}<extra>" + status_label_fn(st_name) + "</extra>",
                marker_color=palette.chart_sequence[idx % len(palette.chart_sequence)],
            )
        )
    fig.update_layout(barmode="overlay")
    style_figure(
        fig,
        palette,
        title=title,
        xaxis_title=xaxis_title,
        yaxis_title=yaxis_title_fn(axis.unit),
        xaxis_type="linear",
        xaxis_tickformat="d",
        xaxis_tickangle=0,
        xaxis_nticks=10,
    )
    if not asc.empty:
        min_id = int(asc["batch_id"].min())
        max_id = int(asc["batch_id"].max())
        fig.update_xaxes(range=[min_id - 0.8, max_id + 0.8])
    if log_scale:
        fig.update_yaxes(type="log")
    elif axis.y_max is not None:
        fig.update_yaxes(range=[0, axis.y_max])
    return fig, axis


def _nice_step(span: float, target_ticks: int) -> float:
    """Langkah tick 'cantik' (1, 2, 2.5, 5 × 10^k) untuk sumbu numerik ringkas."""
    if span <= 0:
        return 1.0
    raw = span / max(2, target_ticks - 1)
    mag = 10.0 ** math.floor(math.log10(raw))
    norm = raw / mag
    for mult in (1.0, 2.0, 2.5, 5.0, 10.0):
        if norm <= mult:
            return mult * mag
    return 10.0 * mag


def compute_compact_ticks(
    values: Sequence[float | int | None],
    lang: str = "id",
    nticks: int = 5,
    include_zero: bool = True,
) -> tuple[list[float], list[str], tuple[float, float] | None]:
    """Bangun (tickvals, ticktext, axis_range) berformat singkat per bahasa (rb/jt/M/T atau K/M/B/T)."""
    clean: list[float] = []
    for v in values:
        if v is None:
            continue
        try:
            f = float(v)
            if not math.isnan(f) and not math.isinf(f):
                clean.append(f)
        except (TypeError, ValueError):
            continue
    if not clean:
        return [], [], None

    lo = min(clean)
    hi = max(clean)
    if include_zero:
        lo = min(0.0, lo)
        hi = max(0.0, hi)
    if lo == hi:
        hi = lo + (1.0 if lo == 0 else abs(lo) * 0.2)

    step = _nice_step(hi - lo, nticks)
    start = math.floor(lo / step) * step
    if include_zero and lo >= 0:
        start = 0.0
    end = math.ceil(hi / step) * step
    if end <= start:
        end = start + step

    vals: list[float] = []
    cur = start
    # Batasi iterasi untuk keamanan
    for _ in range(20):
        vals.append(round(cur, 10))
        if cur >= end - step * 1e-6:
            break
        cur += step

    labels = [fmt_compact(v, lang=lang) for v in vals]
    pad_top = (end - start) * 0.06
    pad_bot = 0.0 if (include_zero and start == 0.0) else (end - start) * 0.04
    return vals, labels, (start - pad_bot, end + pad_top)


def apply_compact_numeric_axis(
    fig: go.Figure,
    values: Sequence[float | int | None],
    axis: str = "y",
    lang: str = "id",
    nticks: int = 5,
    include_zero: bool = True,
) -> go.Figure:
    """Terapkan tickvals/ticktext angka singkat per bahasa pada sumbu x, y, atau y2 (bebas '~s' / '500G')."""
    vals, labels, rng = compute_compact_ticks(values, lang=lang, nticks=nticks, include_zero=include_zero)
    if not vals:
        return fig
    axis_cfg: dict[str, Any] = dict(tickmode="array", tickvals=vals, ticktext=labels)
    if rng is not None:
        axis_cfg["range"] = list(rng)
    if axis == "x":
        existing_x = fig.layout.xaxis.to_plotly_json() if getattr(fig.layout, "xaxis", None) is not None else {}
        fig.update_layout(xaxis={**existing_x, **axis_cfg})
    elif axis == "y2":
        existing_y2 = fig.layout.yaxis2.to_plotly_json() if getattr(fig.layout, "yaxis2", None) is not None else {}
        fig.update_layout(yaxis2={**existing_y2, **axis_cfg})
    else:
        existing_y = fig.layout.yaxis.to_plotly_json() if getattr(fig.layout, "yaxis", None) is not None else {}
        fig.update_layout(yaxis={**existing_y, **axis_cfg})
    return fig


def compute_monthly_axis_ticks(
    periods: Sequence[Any],
    data_until: date | None = None,
    lang: str = "id",
    max_ticks: int = 6,
) -> tuple[list[pd.Timestamp], list[str], tuple[pd.Timestamp, str] | None]:
    """Hitung (tickvals, ticktext, ongoing_marker) untuk sumbu X bulanan tanpa bertumpuk.

    - Rentang > 15 bulan: tampilkan hanya tick tiap Januari (atau tiap 12 bulan bila tanpa Januari),
      dibatasi <= max_ticks agar tetap lega di 1280 maupun 1024 px.
    - Rentang <= 15 bulan: tampilkan <= max_ticks bulan merata tanpa akhiran '(berjalan)'.
    - Bulan berjalan parsial dikembalikan sebagai `ongoing_marker` terpisah untuk anotasi,
      tidak pernah menempel sebagai teks panjang di sumbu X.
    """
    if periods is None or len(periods) == 0:
        return [], [], None
    ser = pd.Series(list(periods)).dropna().drop_duplicates().reset_index(drop=True)
    if ser.empty:
        return [], [], None
    dts = to_plot_dates(ser)
    valid = [(p, dt) for p, dt in zip(ser.tolist(), dts.tolist()) if pd.notna(dt)]
    if not valid:
        return [], [], None
    valid.sort(key=lambda item: item[1])

    last_p, last_dt = valid[-1]
    ongoing_marker: tuple[pd.Timestamp, str] | None = None
    if data_until is not None and is_partial_month(last_p, data_until):
        ongoing_marker = (last_dt, fmt_month_label(last_p, data_until=data_until, lang=lang))

    min_dt = valid[0][1]
    max_dt = valid[-1][1]
    span_months = (max_dt.year - min_dt.year) * 12 + (max_dt.month - min_dt.month) + 1
    cap = max(2, int(max_ticks))

    if span_months > 15:
        jan_items = [item for item in valid if item[1].month == 1]
        if jan_items:
            chosen = jan_items
        else:
            chosen = [valid[i] for i in range(0, len(valid), 12)]
        if len(chosen) > cap:
            step = max(2, math.ceil(len(chosen) / cap))
            chosen = [chosen[i] for i in range(0, len(chosen), step)]
    else:
        n = len(valid)
        if n <= cap:
            chosen = valid
        else:
            step = max(1, math.ceil((n - 1) / (cap - 1)))
            idxs = list(range(0, n, step))
            if idxs[-1] != n - 1 and (n - 1) - idxs[-1] >= max(1, step // 2):
                idxs.append(n - 1)
            chosen = [valid[i] for i in idxs]

    tickvals = [dt for _, dt in chosen]
    # Jangan pernah menaruh "(berjalan)"/"(ongoing)" pada ticktext sumbu X.
    # Format dua baris "Jan<br>2021" menjaga lebar tick ~28 px agar bebas tumpuk bahkan di 1024 px.
    ticktext = [
        fmt_month_label(p, data_until=None, lang=lang).replace(" ", "<br>", 1)
        for p, _ in chosen
    ]
    return tickvals, ticktext, ongoing_marker


def apply_monthly_axis_labels(
    fig: go.Figure,
    periods: Sequence[Any],
    data_until: date | None = None,
    lang: str = "id",
    max_ticks: int = 6,
    palette: ThemePalette | None = None,
) -> go.Figure:
    """Terapkan tick tahunan/ringkas bebas tumpuk + penanda anotasi kecil bila bulan terakhir berjalan."""
    tickvals, ticktext, ongoing_marker = compute_monthly_axis_ticks(
        periods,
        data_until=data_until,
        lang=lang,
        max_ticks=max_ticks,
    )
    if not tickvals:
        return fig
    existing_x = fig.layout.xaxis.to_plotly_json() if getattr(fig.layout, "xaxis", None) is not None else {}
    existing_tf = dict(existing_x.get("tickfont") or {})
    existing_tf.setdefault("size", 11)
    fig.update_layout(
        xaxis={
            **existing_x,
            "tickmode": "array",
            "tickvals": tickvals,
            "ticktext": ticktext,
            "tickangle": 0,
            "tickfont": existing_tf,
        }
    )

    if ongoing_marker is not None:
        last_dt, ongoing_lbl = ongoing_marker
        note_color = palette.text_muted if palette is not None else "#6B7280"
        line_color = palette.accent_primary if palette is not None else "#6B7280"
        fig.add_shape(
            type="line",
            x0=last_dt,
            x1=last_dt,
            y0=0,
            y1=1,
            xref="x",
            yref="paper",
            line=dict(color=line_color, width=1.2, dash="dot"),
            opacity=0.65,
        )
        fig.add_annotation(
            x=1.0,
            y=1.02,
            xref="paper",
            yref="paper",
            xanchor="right",
            yanchor="bottom",
            text=f"• {ongoing_lbl}",
            showarrow=False,
            font=dict(size=10, color=note_color),
        )
        cur_m = fig.layout.margin.to_plotly_json() if getattr(fig.layout, "margin", None) is not None else {}
        if int(cur_m.get("t") or 0) < 30:
            fig.update_layout(margin={**cur_m, "t": 30})
    return fig


def apply_yearly_date_ticks(
    fig: go.Figure,
    dates: Sequence[Any],
    lang: str = "id",
    max_ticks: int = 6,
) -> go.Figure:
    """Terapkan tick tahunan (Jan YYYY) pada grafik harian multi-tahun agar label sumbu X tidak bertabrakan."""
    if dates is None or len(dates) == 0:
        return fig
    dts = to_plot_dates(pd.Series(list(dates))).dropna().sort_values()
    if dts.empty:
        return fig
    min_dt, max_dt = dts.iloc[0], dts.iloc[-1]
    span_days = (max_dt - min_dt).days
    cap = max(2, int(max_ticks))

    if span_days > 450:
        jan_dates = [pd.Timestamp(year=y, month=1, day=1) for y in range(min_dt.year, max_dt.year + 1)]
        jan_dates = [d for d in jan_dates if min_dt - pd.Timedelta(days=15) <= d <= max_dt + pd.Timedelta(days=15)]
        if not jan_dates:
            jan_dates = [min_dt, max_dt]
        if len(jan_dates) > cap:
            step = max(2, math.ceil(len(jan_dates) / cap))
            jan_dates = [jan_dates[i] for i in range(0, len(jan_dates), step)]
        tickvals = jan_dates
        ticktext = [
            fmt_month_label(d.date(), data_until=None, lang=lang).replace(" ", "<br>", 1)
            for d in tickvals
        ]
    else:
        n = len(dts)
        if n <= cap:
            chosen = dts.tolist()
        else:
            step = max(1, math.ceil((n - 1) / (cap - 1)))
            idxs = list(range(0, n, step))
            chosen = [dts.iloc[i] for i in idxs]
        tickvals = chosen
        ticktext = [
            fmt_month_label(d.date(), data_until=None, lang=lang).replace(" ", "<br>", 1)
            for d in tickvals
        ]

    existing_x = fig.layout.xaxis.to_plotly_json() if getattr(fig.layout, "xaxis", None) is not None else {}
    existing_tf = dict(existing_x.get("tickfont") or {})
    existing_tf.setdefault("size", 11)
    fig.update_layout(
        xaxis={
            **existing_x,
            "tickmode": "array",
            "tickvals": tickvals,
            "ticktext": ticktext,
            "tickangle": 0,
            "tickfont": existing_tf,
        }
    )
    return fig


def format_axis_category_label(label: str, lang: str = "id") -> str:
    """Ringkas dan bungkus (<br>) label kategori panjang pada sumbu X agar tidak saling menimpa."""
    text = str(label or "").strip()
    if not text:
        return "-"
    special: dict[str, str] = {
        "Tidak diketahui": "Tak<br>diketahui",
        "Sistem (otomatis)": "Sistem<br>(otomatis)",
        "System (automated)": "System<br>(auto)",
        "Hari Panic Sell": "Hari<br>Panic Sell",
        "Hari Normal": "Hari<br>Normal",
        "Panic Sell Day": "Panic<br>Sell Day",
        "Normal Day": "Normal<br>Day",
    }
    if text in special:
        return special[text]
    if len(text) > 11 and " " in text:
        mid = len(text) // 2
        spaces = [i for i, ch in enumerate(text) if ch == " "]
        split_at = min(spaces, key=lambda idx: abs(idx - mid))
        return f"{text[:split_at]}<br>{text[split_at + 1:]}"
    return text
