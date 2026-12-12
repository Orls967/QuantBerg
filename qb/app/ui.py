"""Komponen UI terpadu QuantBerg: paginasi tabel A5, kerangka halaman B5, kartu KPI B6,
dan interaksi grafik B7.

Fungsi pembangun HTML/data murni dipisahkan dari pemanggilan Streamlit agar mudah diuji dengan pytest.
"""
from __future__ import annotations

import html
import math
import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Callable, Sequence
from zoneinfo import ZoneInfo

import pandas as pd

from qb.app.data import (
    MAX_DETAIL_ROWS,
    detail_total_rows,
    resolve_global_data_until,
    resolve_global_freshness,
)
from qb.app.i18n import (
    MONTH_ABBR,
    TRANSLATIONS,
    _parse_date_like,
    fmt_compact,
    fmt_date,
    fmt_month_label,
    fmt_number,
    format_row_count_note,
    get_lang,
    is_partial_month,
    role_label,
    t,
    translate_columns,
)
from qb.app.glossary import glossary_sections, search_column_labels
from qb.app.kpi_targets import KPI_TARGETS, target_met
from qb.app.pages_registry import purpose_tables
from qb.app.table_catalog import KIND_KEYS, find_table_names, get_table_info, reader_roles, resolve_table_name
from qb.app.theme import ThemePalette, build_themed_table_html, get_palette, render_themed_table

PAGE_SIZE = 100
QUICK_PRESETS: tuple[str, ...] = ("1M", "6M", "1Y", "ALL")
DEFAULT_PERIOD_PRESET = "1Y"  # Perbaikan 12 butir 3: periode bawaan semua halaman = 12 bulan terakhir


# =========================================================================
# A5: Paginasi murni (100 baris per halaman)
# =========================================================================

@dataclass(frozen=True)
class PageSlice:
    df: pd.DataFrame
    page: int
    total_pages: int
    start_row: int
    end_row: int
    total_rows: int


def paginate_dataframe(df: pd.DataFrame, page: int = 1, page_size: int = PAGE_SIZE) -> PageSlice:
    """Potong DataFrame ke halaman aktif (1-based) tanpa mengubah urutan baris."""
    size = max(1, int(page_size))
    total = len(df)
    if total == 0:
        return PageSlice(df=df.iloc[0:0].copy(), page=1, total_pages=1, start_row=0, end_row=0, total_rows=0)
    total_pages = max(1, math.ceil(total / size))
    clamped = max(1, min(int(page), total_pages))
    start_idx = (clamped - 1) * size
    end_idx = min(start_idx + size, total)
    return PageSlice(
        df=df.iloc[start_idx:end_idx].copy(),
        page=clamped,
        total_pages=total_pages,
        start_row=start_idx + 1,
        end_row=end_idx,
        total_rows=total,
    )


# =========================================================================
# Perbaikan 12b butir 1: pencarian tabel detail pada teks yang tampil
# =========================================================================

_SEARCH_TAG_RE = re.compile(r"<[^>]+>")


def normalize_search_text(value: Any) -> str:
    """Teks sel/kueri untuk pencocokan: tanpa tag HTML, spasi dirapatkan, huruf kecil (casefold)."""
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    text = html.unescape(_SEARCH_TAG_RE.sub(" ", str(value)))
    return " ".join(text.split()).casefold()


def display_search_mask(display_df: pd.DataFrame, raw_df: pd.DataFrame | None, query: str | None) -> list[bool]:
    """Mask posisi baris: cocok bila teks TAMPIL atau nilai mentah (sebagai string) memuat kueri.

    Tidak peka huruf besar/kecil; spasi awal/akhir kueri diabaikan. display_df dan raw_df harus
    sejajar per posisi baris (formatter tabel detail tidak mengubah urutan/jumlah baris).
    """
    n = len(display_df)
    q = normalize_search_text(query)
    if not q:
        return [True] * n
    mask = [False] * n
    frames = [display_df]
    if raw_df is not None and len(raw_df) == n:
        frames.append(raw_df)
    for frame in frames:
        for col in frame.columns:
            for i, val in enumerate(frame[col].tolist()):
                if not mask[i] and q in normalize_search_text(val):
                    mask[i] = True
    return mask


def filter_by_display_text(
    display_df: pd.DataFrame, raw_df: pd.DataFrame, query: str | None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Saring pasangan (tampil, mentah) dengan display_search_mask; urutan baris dipertahankan."""
    mask = display_search_mask(display_df, raw_df, query)
    disp = display_df[mask].reset_index(drop=True)
    raw = raw_df[mask].reset_index(drop=True)
    raw.attrs = dict(raw_df.attrs)
    raw.attrs["total_rows"] = len(raw)
    return disp, raw


def run_detail_search(
    fetch: Callable[[str | None], pd.DataFrame],
    formatter: Callable[[pd.DataFrame], pd.DataFrame],
    query: str | None,
    limit: int = MAX_DETAIL_ROWS,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Satu implementasi pencarian untuk SEMUA tabel detail. Mengembalikan (raw_df, display_df).

    - Tanpa kueri: fetch(None) apa adanya.
    - Dengan kueri: baris jendela filter diambil tanpa pencarian SQL lalu disaring pada teks yang
      tampil (tanggal/bulan/angka/label terformat) ATAU nilai mentahnya. Bila jendela terpotong
      LIMIT, hasil ditambah pencarian SQL lama (nilai mentah, cakupan penuh) agar baris lama tetap
      ditemukan. Duplikat dibuang; urutan mengikuti urutan sumber.
    """
    q = (query or "").strip()
    if not q:
        raw = fetch(None)
        return raw, (formatter(raw) if not raw.empty else pd.DataFrame())

    base = fetch(None)
    parts: list[pd.DataFrame] = []
    base_complete = True
    if not base.empty:
        _, base_hit = filter_by_display_text(formatter(base), base, q)
        parts.append(base_hit)
        base_complete = detail_total_rows(base) <= len(base)
    server_total = 0
    if not base_complete:
        server = fetch(q)
        server_total = detail_total_rows(server)
        parts.append(server)
    parts = [p for p in parts if not p.empty]
    if not parts:
        empty = base.iloc[0:0].copy()
        empty.attrs["total_rows"] = 0
        return empty, pd.DataFrame()
    combined = pd.concat(parts, ignore_index=True)
    combined = combined[~combined.astype(str).duplicated()].reset_index(drop=True)
    total = len(combined) if base_complete else max(server_total, len(combined))
    combined = combined.head(max(1, int(limit))).copy()
    combined.attrs["total_rows"] = total
    if not base_complete:
        # Teks tampil hanya diperiksa pada baris yang terambil (LIMIT); beri tahu pengguna cakupannya.
        combined.attrs["search_scanned_rows"] = len(base)
    return combined, formatter(combined)


# =========================================================================
# B5: Lencana kesegaran data, sapaan waktu, dan rentang cepat
# =========================================================================

@dataclass(frozen=True)
class FreshnessStatus:
    level: str  # "fresh" (<=2h), "warn" (3-7h), "crit" (>7h), "unknown"
    days_old: int | None
    latest_date: date | None


def compute_freshness_status(latest_date: date | None, today: date | None = None) -> FreshnessStatus:
    """Hitung status kesegaran data dari tanggal terakhir mart yang boleh dibaca peran aktif."""
    if latest_date is None:
        return FreshnessStatus(level="unknown", days_old=None, latest_date=None)
    if isinstance(latest_date, datetime):
        latest_date = latest_date.date()
    ref_today = today or date.today()
    days_old = max(0, (ref_today - latest_date).days)
    if days_old <= 2:
        level = "fresh"
    elif days_old <= 7:
        level = "warn"
    else:
        level = "crit"
    return FreshnessStatus(level=level, days_old=days_old, latest_date=latest_date)


JAKARTA_TZ = ZoneInfo("Asia/Jakarta")

# Perbaikan 12b butir 3: mode demo beku (ETL harian sengaja dimatikan menjelang presentasi)
DEMO_FROZEN_ENV = "QB_APP_DEMO_FROZEN"


def is_demo_frozen(env: Any = None) -> bool:
    """True hanya bila env QB_APP_DEMO_FROZEN bernilai persis '1' (bawaan: mati)."""
    source = os.environ if env is None else env
    return str(source.get(DEMO_FROZEN_ENV, "") or "").strip() == "1"


def demo_frozen_lag_days(data_until: date | None, last_success_at: datetime | None) -> int | None:
    """Keterlambatan data dihitung terhadap tanggal run sukses terakhir (WIB), bukan hari ini."""
    if data_until is None or last_success_at is None:
        return None
    if isinstance(data_until, datetime):
        data_until = data_until.date()
    local = last_success_at.astimezone(JAKARTA_TZ) if last_success_at.tzinfo else last_success_at
    return max(0, (local.date() - data_until).days)


def format_jakarta_timestamp(dt: datetime | None, lang: str | None = None) -> str | None:
    """Format timestamp batch ETL terakhir ke zona Asia/Jakarta ('01 Des 2026 02:58' / 'Dec 01, 2026 02:58')."""
    if dt is None or not isinstance(dt, datetime):
        return None
    active = lang or get_lang()
    local_dt = dt.astimezone(JAKARTA_TZ) if dt.tzinfo is not None else dt.replace(tzinfo=JAKARTA_TZ)
    return f"{fmt_date(local_dt.date(), lang=active)} {local_dt.strftime('%H:%M')}"


def build_freshness_badge_html(
    latest_date: date | None,
    palette: ThemePalette,
    lang: str | None = None,
    today: date | None = None,
    last_success_at: datetime | None = None,
    demo_frozen: bool | None = None,
) -> str:
    """Bangun HTML lencana kesegaran data dengan titik berdenyut (hijau/kuning/merah).

    Perbaikan 12b butir 3: bila mode demo beku aktif (env QB_APP_DEMO_FROZEN=1), lencana netral
    'Data s.d. {tanggal} · dibekukan untuk demo' menggantikan status merah 'Terlambat N hari'.

    Perbaikan 10 butir 10: menampilkan tanggal cakupan data (data_until apa adanya, tanpa -1 hari)
    dan waktu pembaruan terakhir (last_success_at, zona Asia/Jakarta) di tooltip & teks kecil.
    """
    active = lang or get_lang()
    st_info = compute_freshness_status(latest_date, today=today)
    fr = palette.freshness
    frozen = is_demo_frozen() if demo_frozen is None else bool(demo_frozen)
    level_attr = st_info.level
    if frozen and st_info.latest_date is not None:
        date_text = fmt_date(st_info.latest_date, lang=active)
        css_cls = "qb-freshness-neutral"
        dot_color = palette.text_muted
        label = t("freshness.frozen_demo", lang=active, date=date_text)
        level_attr = "frozen"
    elif st_info.level == "unknown" or st_info.latest_date is None:
        date_text = "-"
        css_cls = "qb-freshness-warn"
        dot_color = fr.warn_dot
        label = t("freshness.updated", lang=active, date=date_text)
    else:
        date_text = fmt_date(st_info.latest_date, lang=active)
        if st_info.level == "fresh":
            css_cls = "qb-freshness-fresh"
            dot_color = fr.fresh_dot
            label = t("freshness.updated", lang=active, date=date_text)
        elif st_info.level == "warn":
            css_cls = "qb-freshness-warn"
            dot_color = fr.warn_dot
            label = t(
                "freshness.updated_age",
                lang=active,
                date=date_text,
                days=fmt_number(st_info.days_old, 0, lang=active),
            )
        else:
            css_cls = "qb-freshness-crit"
            dot_color = fr.crit_dot
            label = t(
                "freshness.delayed",
                lang=active,
                date=date_text,
                days=fmt_number(st_info.days_old, 0, lang=active),
            )

    ts_text = format_jakarta_timestamp(last_success_at, lang=active)
    sub_label = t("freshness.refreshed_sub", lang=active, ts=ts_text) if ts_text else ""
    title_attr = f' title="{html.escape(f"{label} · {sub_label}" if sub_label else label)}"'
    sub_html = f'<span class="qb-freshness-sub">· {html.escape(sub_label)}</span>' if sub_label else ""
    return (
        f'<div class="qb-freshness-badge {css_cls}" data-freshness-level="{level_attr}"{title_attr}>'
        f'<span class="qb-pulse-dot" style="background-color:{dot_color};"></span>'
        f"<span>{html.escape(label)}</span>"
        f"{sub_html}"
        "</div>"
    )


def greeting_key_for_hour(hour: int) -> str:
    if 5 <= hour < 11:
        return "greeting.morning"
    if 11 <= hour < 15:
        return "greeting.afternoon"
    if 15 <= hour < 19:
        return "greeting.evening"
    return "greeting.night"


def compute_quick_range(min_d: date, max_d: date, preset: str) -> tuple[date, date]:
    """Hitung batas tanggal (start, end) dari chip periode cepat 1M/6M/1Y/ALL."""
    if preset == "1M":
        start = max(min_d, max_d - timedelta(days=30))
        return start, max_d
    if preset == "6M":
        start = max(min_d, max_d - timedelta(days=182))
        return start, max_d
    if preset == "1Y":
        # Perbaikan 12: tepat 12 bulan terakhir (mis. 01 Des 2025 – 30 Nov 2026), bukan 13 kunci akhir bulan
        start = max(min_d, max_d - timedelta(days=364))
        return start, max_d
    return min_d, max_d


def detect_active_preset(
    start_d: date,
    end_d: date,
    min_d: date,
    max_d: date,
    preferred: str | None = None,
) -> str | None:
    """Tentukan chip periode yang aktif. Bila rentang mencakup seluruh data, 'ALL' selalu aktif."""
    if isinstance(start_d, datetime):
        start_d = start_d.date()
    if isinstance(end_d, datetime):
        end_d = end_d.date()
    if isinstance(min_d, datetime):
        min_d = min_d.date()
    if isinstance(max_d, datetime):
        max_d = max_d.date()

    # Rentang penuh selalu menandai chip 'ALL' aktif (kecuali pengguna baru memilih preset pendek yang kebetulan sama)
    if start_d <= min_d and end_d >= max_d:
        if preferred in ("1M", "6M", "1Y"):
            ps, pe = compute_quick_range(min_d, max_d, preferred)
            if start_d == ps and end_d == pe:
                return preferred
        return "ALL"

    for p in ("1M", "6M", "1Y"):
        ps, pe = compute_quick_range(min_d, max_d, p)
        if start_d == ps and end_d == pe:
            return p
    return None


# =========================================================================
# B6: Sparkline SVG, parser hitung-naik, ikon SVG, dan kartu KPI HTML
# =========================================================================

_KPI_ICONS: dict[str, str] = {
    "wallet": '<path d="M3 7a2 2 0 0 1 2-2h13a1 1 0 0 1 1 1v3h-4a3 3 0 0 0 0 6h4v3a1 1 0 0 1-1 1H5a2 2 0 0 1-2-2V7z" stroke-width="1.8"/><circle cx="15" cy="12" r="1.2" fill="currentColor"/>',
    "users": '<circle cx="9" cy="8" r="3" stroke-width="1.8"/><path d="M3.5 18a5.5 5.5 0 0 1 11 0" stroke-width="1.8"/><circle cx="16.5" cy="9" r="2.2" stroke-width="1.6"/><path d="M15.5 17.5a4.5 4.5 0 0 1 5 0" stroke-width="1.6"/>',
    "coins": '<ellipse cx="10" cy="7" rx="6" ry="2.5" stroke-width="1.8"/><path d="M4 7v5c0 1.4 2.7 2.5 6 2.5s6-1.1 6-2.5V7" stroke-width="1.8"/><path d="M4 12v5c0 1.4 2.7 2.5 6 2.5s6-1.1 6-2.5v-5" stroke-width="1.8"/>',
    "activity": '<polyline points="3 12 7 12 10 5 14 19 17 12 21 12" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>',
    "orders": '<rect x="4" y="4" width="16" height="16" rx="2.5" stroke-width="1.8"/><line x1="8" y1="9" x2="16" y2="9" stroke-width="1.8"/><line x1="8" y1="13" x2="14" y2="13" stroke-width="1.8"/><line x1="8" y1="17" x2="12" y2="17" stroke-width="1.8"/>',
    "check": '<circle cx="12" cy="12" r="8.5" stroke-width="1.8"/><polyline points="8.5 12.5 11 15 15.8 9.5" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>',
    "clock": '<circle cx="12" cy="12" r="8.5" stroke-width="1.8"/><polyline points="12 7.5 12 12 15.5 14" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>',
    "chart": '<line x1="4" y1="19" x2="20" y2="19" stroke-width="1.8"/><polyline points="5 15 9.5 10.5 13 13.5 19 7" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>',
    "shield": '<path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6l7-3z" stroke-width="1.8" stroke-linejoin="round"/>',
    "alert": '<path d="M12 4L3.5 19h17L12 4z" stroke-width="1.8" stroke-linejoin="round"/><line x1="12" y1="10" x2="12" y2="14" stroke-width="1.8"/><circle cx="12" cy="16.8" r="0.9" fill="currentColor"/>',
    "flame": '<path d="M12 3c2.5 3 5 5.4 5 9a5 5 0 0 1-10 0c0-2.1 1-3.8 2.2-5.1.3 1.4 1.1 2.2 2 2.2.3-2.2.3-4.2.8-6.1z" stroke-width="1.8" stroke-linejoin="round"/>',
    "layers": '<polygon points="12 4 3 9 12 14 21 9 12 4" stroke-width="1.8" stroke-linejoin="round"/><polyline points="3 13 12 18 21 13" stroke-width="1.8" stroke-linejoin="round"/>',
    "percent": '<line x1="18" y1="6" x2="6" y2="18" stroke-width="1.9" stroke-linecap="round"/><circle cx="7.5" cy="7.5" r="2" stroke-width="1.8"/><circle cx="16.5" cy="16.5" r="2" stroke-width="1.8"/>',
    "database": '<ellipse cx="12" cy="6" rx="7" ry="2.6" stroke-width="1.8"/><path d="M5 6v6c0 1.4 3.1 2.6 7 2.6s7-1.2 7-2.6V6" stroke-width="1.8"/><path d="M5 12v6c0 1.4 3.1 2.6 7 2.6s7-1.2 7-2.6v-6" stroke-width="1.8"/>',
}


def build_sparkline_svg(
    values: Sequence[float | int | None] | None,
    color: str,
    width: int = 78,
    height: int = 24,
) -> str:
    """Bangun sparkline SVG inline dari maksimal 12 titik terakhir (tanpa kueri tambahan)."""
    if not values:
        return ""
    clean: list[float] = []
    for v in values:
        if v is None:
            continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if not math.isnan(f) and not math.isinf(f):
            clean.append(f)
    if len(clean) < 2:
        return ""
    pts = clean[-12:]
    lo, hi = min(pts), max(pts)
    span = hi - lo
    pad = 2.5
    inner_w = width - 2 * pad
    inner_h = height - 2 * pad
    coords: list[str] = []
    n = len(pts)
    for i, val in enumerate(pts):
        x = pad + (inner_w * i / (n - 1))
        y = (height / 2.0) if span == 0 else (pad + inner_h * (1.0 - (val - lo) / span))
        coords.append(f"{'M' if i == 0 else 'L'}{x:.1f} {y:.1f}")
    path_d = " ".join(coords)
    return (
        f'<svg class="qb-sparkline-svg" viewBox="0 0 {width} {height}" aria-hidden="true">'
        f'<path class="qb-sparkline-path" d="{path_d}" stroke="{html.escape(color)}"/>'
        "</svg>"
    )


@dataclass(frozen=True)
class SeriesDelta:
    text: str | None
    direction: str = "neutral"  # "up", "down", "neutral"
    tone: str = "neutral"  # "pos", "neg", "neutral"
    period_label: str | None = None  # mis. "vs Okt 2026" / "vs Oct 2026"


@dataclass(frozen=True)
class KpiSpec:
    key: str
    label: str
    value: str
    icon: str = "chart"
    subtitle_text: str | None = None
    delta_text: str | None = None
    delta_direction: str = "neutral"  # "up", "down", "neutral"
    delta_tone: str = "neutral"  # "pos", "neg", "neutral"
    delta_period: str | None = None
    sparkline: Sequence[float | int | None] | None = None
    info_body: str = ""
    info_source: str = ""
    action_label: str | None = None
    action_active: bool = False
    on_action: Callable[[], None] | None = None
    # Perbaikan 12 butir 4: target KPI (qb/app/kpi_targets.py); nilai aktual dipakai untuk warna lulus/tidak
    target_actual: float | None = None


def compute_series_delta(
    values: Sequence[float | int | None] | None,
    lang: str | None = None,
    invert_good: bool = False,
    is_percentage: bool = False,
    is_ratio: bool = True,
) -> tuple[str | None, str, str]:
    """Hitung delta antara dua titik terakhir seri untuk kartu KPI (teks, arah, nada)."""
    if not values:
        return None, "neutral", "neutral"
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
    if len(clean) < 2:
        return None, "neutral", "neutral"
    prev_v, last_v = clean[-2], clean[-1]
    active = lang or get_lang()
    if is_percentage:
        diff_pp = (last_v - prev_v) * (100.0 if is_ratio else 1.0)
        if abs(diff_pp) < 0.05:
            return ("0,0 pp" if active == "id" else "0.0 pp"), "neutral", "neutral"
        num_s = fmt_number(abs(diff_pp), 1, lang=active)
        if diff_pp > 0:
            tone = "neg" if invert_good else "pos"
            return f"+{num_s} pp", "up", tone
        tone = "pos" if invert_good else "neg"
        return f"-{num_s} pp", "down", tone

    if prev_v == 0:
        return None, "neutral", "neutral"
    pct = ((last_v - prev_v) / abs(prev_v)) * 100.0
    if abs(pct) < 0.05:
        return ("0,0%" if active == "id" else "0.0%"), "neutral", "neutral"
    num_s = fmt_number(abs(pct), 1, lang=active)
    if pct > 0:
        tone = "neg" if invert_good else "pos"
        return f"+{num_s}%", "up", tone
    tone = "pos" if invert_good else "neg"
    return f"-{num_s}%", "down", tone


def compute_period_delta(
    periods: Sequence[Any] | None,
    values: Sequence[float | int | None] | None,
    data_until: date | None = None,
    lang: str | None = None,
    invert_good: bool = False,
    is_percentage: bool = False,
    is_ratio: bool = True,
    period_granularity: str = "month",
) -> SeriesDelta:
    """Hitung delta KPI antar dua periode LENGKAP terakhir (lewati bulan berjalan yang parsial).

    - Untuk KPI persen (`is_percentage=True`), kembalikan selisih poin persentase ('-0,7 pp' / '-0.7 pp').
    - Mengembalikan `period_label` seperti 'vs Okt 2026' / 'vs Oct 2026'.
    """
    if not periods or not values:
        return SeriesDelta(None)
    pairs: list[tuple[Any, float]] = []
    for p, v in zip(periods, values):
        if p is None or v is None:
            continue
        try:
            f = float(v)
            if not math.isnan(f) and not math.isinf(f):
                pairs.append((p, f))
        except (TypeError, ValueError):
            continue
    if len(pairs) < 2:
        return SeriesDelta(None)

    # Tugas 6: Lewati bulan berjalan yang parsial agar tidak membandingkan bulan parsial vs bulan penuh
    if period_granularity == "month" and data_until is not None:
        while len(pairs) >= 2 and is_partial_month(pairs[-1][0], data_until):
            pairs.pop()
    if len(pairs) < 2:
        return SeriesDelta(None)

    prev_p, prev_v = pairs[-2]
    last_p, last_v = pairs[-1]
    active = lang or get_lang()
    period_label_full = format_delta_period_pair(last_p, prev_p, granularity=period_granularity, lang=active)

    # Perbaikan 9 butir 7: hindari persen ekstrem (-100%) bila salah satu periode bernilai 0.
    if not is_percentage and (last_v == 0 or prev_v == 0):
        zero_text = format_zero_period_delta(last_p, last_v, prev_v, granularity=period_granularity, lang=active)
        if zero_text is None:
            return SeriesDelta(None)
        return SeriesDelta(text=zero_text, direction="neutral", tone="neutral", period_label=period_label_full)

    d_text, d_dir, d_tone = compute_series_delta(
        [prev_v, last_v],
        lang=active,
        invert_good=invert_good,
        is_percentage=is_percentage,
        is_ratio=is_ratio,
    )
    if d_text is None:
        return SeriesDelta(None)

    return SeriesDelta(text=d_text, direction=d_dir, tone=d_tone, period_label=period_label_full)


def compute_signed_idr_period_delta(
    periods: Sequence[Any] | None,
    values: Sequence[float | int | None] | None,
    data_until: date | None = None,
    lang: str | None = None,
    period_granularity: str = "month",
) -> SeriesDelta:
    """Delta absolut IDR bertanda (tanpa persen, nada selalu netral) antar 2 periode lengkap terakhir.

    Perbaikan 10 butir 7: untuk KPI bertanda seperti Total Varians Fee.
    - nilai periode sekarang == 0 -> format_zero_period_delta(...) ('tidak ada di Nov' / 'none in Nov')
    - selain itu -> '+Rp 1,2 jt' / '−Rp 350 rb' / 'Rp 0' dengan nada selalu netral.
    """
    if not periods or not values:
        return SeriesDelta(None)
    pairs: list[tuple[Any, float]] = []
    for p, v in zip(periods, values):
        if p is None or v is None:
            continue
        try:
            f = float(v)
            if not math.isnan(f) and not math.isinf(f):
                pairs.append((p, f))
        except (TypeError, ValueError):
            continue
    if len(pairs) < 2:
        return SeriesDelta(None)

    if period_granularity == "month" and data_until is not None:
        while len(pairs) >= 2 and is_partial_month(pairs[-1][0], data_until):
            pairs.pop()
    if len(pairs) < 2:
        return SeriesDelta(None)

    prev_p, prev_v = pairs[-2]
    last_p, last_v = pairs[-1]
    active = lang or get_lang()
    period_label_full = format_delta_period_pair(last_p, prev_p, granularity=period_granularity, lang=active)

    if last_v == 0:
        zero_text = format_zero_period_delta(last_p, last_v, prev_v, granularity=period_granularity, lang=active)
        if zero_text is None:
            return SeriesDelta(None)
        return SeriesDelta(text=zero_text, direction="neutral", tone="neutral", period_label=period_label_full)

    diff = last_v - prev_v
    if abs(diff) < 0.5:
        return SeriesDelta(text="Rp 0", direction="neutral", tone="neutral", period_label=period_label_full)
    mag = fmt_compact(abs(diff), lang=active)
    if diff > 0:
        return SeriesDelta(text=f"+Rp {mag}", direction="up", tone="neutral", period_label=period_label_full)
    return SeriesDelta(text=f"\u2212Rp {mag}", direction="down", tone="neutral", period_label=period_label_full)


def format_zero_period_delta(
    curr_period: Any,
    curr_value: float,
    prev_value: float,
    granularity: str = "month",
    lang: str | None = None,
) -> str | None:
    """Teks delta netral saat periode sekarang/sebelumnya = 0.

    - sekarang 0 (sebelumnya > 0 atau juga 0): 'tidak ada di Okt' / 'none in Oct'
    - sebelumnya 0, sekarang > 0: 'baru di Okt' / 'new in Oct'
    """
    active = lang or get_lang()
    curr_d, _ = _parse_date_like(curr_period)
    if curr_d is None:
        when = str(curr_period)
    elif granularity == "day":
        when = fmt_date(curr_d, lang=active)
    else:
        when = MONTH_ABBR[active][curr_d.month - 1]
    if curr_value == 0:
        return t("delta.none_in", lang=active, period=when)
    if prev_value == 0:
        return t("delta.new_in", lang=active, period=when)
    return None


def format_delta_period_pair(
    curr_period: Any,
    prev_period: Any,
    granularity: str = "month",
    lang: str | None = None,
) -> str:
    """Format pasangan periode delta yang eksplisit: 'Okt vs Sep 2026' / 'Oct vs Sep 2026'."""
    active = lang or get_lang()
    curr_d, _ = _parse_date_like(curr_period)
    prev_d, _ = _parse_date_like(prev_period)
    if granularity == "month" and curr_d is not None and prev_d is not None:
        curr_m = MONTH_ABBR[active][curr_d.month - 1]
        prev_m = MONTH_ABBR[active][prev_d.month - 1]
        if curr_d.year == prev_d.year:
            return f"{curr_m} vs {prev_m} {curr_d.year}"
        return f"{curr_m} {curr_d.year} vs {prev_m} {prev_d.year}"
    if granularity == "day" and curr_d is not None and prev_d is not None:
        if curr_d.year == prev_d.year and curr_d.month == prev_d.month:
            m_abbr = MONTH_ABBR[active][curr_d.month - 1]
            if active == "id":
                return f"{curr_d.day:02d} vs {prev_d.day:02d} {m_abbr} {curr_d.year}"
            return f"{m_abbr} {curr_d.day:02d} vs {prev_d.day:02d}, {curr_d.year}"
        return f"{fmt_date(curr_d, lang=active)} vs {fmt_date(prev_d, lang=active)}"
    curr_lbl = fmt_month_label(curr_period, lang=active) if granularity == "month" else fmt_date(curr_period, lang=active)
    prev_lbl = fmt_month_label(prev_period, lang=active) if granularity == "month" else fmt_date(prev_period, lang=active)
    return f"{curr_lbl} vs {prev_lbl}"


def build_scroll_top_html(page_key: str, seq: int = 0) -> str:
    """Skrip gulir-ke-atas dengan nonce halaman aktif agar selalu dijalankan ulang pada setiap pindah halaman."""
    safe_page = html.escape(str(page_key))
    nonce = f"{safe_page}:{int(seq)}"
    return (
        f'<span class="qb-scroll-nonce" data-qb-scroll-page="{safe_page}" '
        f'data-qb-scroll-nonce="{nonce}" style="display:none;"></span>'
        "<script>\n"
        "(function(){\n"
        f'  var nonce = "{nonce}";\n'
        "  var w = window.parent || window;\n"
        "  var d = w.document || document;\n"
        "  function goTop(){\n"
        "    try { w.scrollTo({ top: 0, left: 0, behavior: 'instant' }); } catch(e) {\n"
        "      try { w.scrollTo(0, 0); } catch(e2) {}\n"
        "    }\n"
        "    var sels = ['[data-testid=\"stMain\"]', 'section[data-testid=\"stMain\"]', "
        "'[data-testid=\"stAppViewContainer\"]', 'section.main', '.main'];\n"
        "    for (var i = 0; i < sels.length; i++) {\n"
        "      var nodes = d.querySelectorAll(sels[i]);\n"
        "      for (var j = 0; j < nodes.length; j++) {\n"
        "        nodes[j].scrollTop = 0;\n"
        "      }\n"
        "    }\n"
        "    if (d.documentElement) { d.documentElement.scrollTop = 0; }\n"
        "    if (d.body) { d.body.scrollTop = 0; }\n"
        "  }\n"
        "  goTop();\n"
        "  if (w.requestAnimationFrame) {\n"
        "    w.requestAnimationFrame(function() {\n"
        "      w.requestAnimationFrame(goTop);\n"
        "    });\n"
        "  }\n"
        "  w.setTimeout(goTop, 80);\n"
        "  w.setTimeout(goTop, 180);\n"
        "  w.setTimeout(goTop, 420);\n"
        "})();\n"
        "</script>"
    )


def build_kpi_target_html(kpi_key: str, actual: float | None = None, lang: str = "id") -> str:
    """Baris kecil 'Target: … (asumsi)' untuk KPI yang punya target; kosong bila tidak ada target."""
    tgt = KPI_TARGETS.get(kpi_key)
    if tgt is None:
        return ""
    met = target_met(kpi_key, actual)
    cls = "qb-kpi-target" + ("" if met is None else (" qb-kpi-target-met" if met else " qb-kpi-target-miss"))
    text = t("kpi_target.line", lang=lang, value=t(tgt.value_key, lang=lang))
    reason = t(tgt.reason_key, lang=lang)
    return f'<div class="{cls}" title="{html.escape(reason)}">{html.escape(text)}</div>'


def build_kpi_snapshot_note(
    snapshot_month: Any,
    end_date: date | None = None,
    lang: str | None = None,
) -> str:
    """Perbaikan 12b butir 5: keterangan KPI snapshot akhir periode.

    Bulan = bulan snapshot nyata (month_end_date_key terakhir <= tanggal akhir filter); bila tidak
    ada data, dipakai bulan dari tanggal akhir filter.
    """
    active = lang or get_lang()
    source = snapshot_month
    if source is None or (not isinstance(source, (date, datetime)) and pd.isna(source)):
        source = end_date
    elif hasattr(source, "item") and not isinstance(source, (date, datetime)):
        source = str(source.item())  # numpy int64 dari pandas (mis. month_end_date_key 20261130)
    month = fmt_month_label(source, lang=active) if source is not None else "-"
    return t("common.kpi_snapshot_note", lang=active, month=month)


def build_page_purpose_html(purpose_key: str, lang: str = "id") -> str:
    """Baris "Untuk" dan label "Sumber data" kotak konteks (Perbaikan 13 A1); nama tabel menyusul sebagai tombol."""
    label_for = html.escape(t("purpose.label_for", lang=lang))
    body = html.escape(t(f"purpose.{purpose_key}.for", lang=lang))
    return (
        f'<div class="qb-purpose-box" data-purpose="{html.escape(purpose_key)}">'
        f'<div class="qb-purpose-for"><strong>{label_for}:</strong> {body}</div></div>'
    )


def build_glossary_html(
    page: str,
    date_window: tuple[date, date] | None,
    lang: str = "id",
    extra_note: str | None = None,
) -> str:
    """Isi tab Tentang data (Perbaikan 13 C): jendela data, lalu istilah KPI, kolom tabel, dan istilah grafik."""
    parts = [f'<h4>{html.escape(t("glossary.title", lang=lang))}</h4>']
    if date_window is not None:
        win_str = f"{fmt_date(date_window[0], lang=lang)} – {fmt_date(date_window[1], lang=lang)}"
        parts.append(f'<p><strong>{html.escape(t("about.window_label", lang=lang))}:</strong> {html.escape(win_str)}</p>')
    if extra_note:
        parts.append(f'<p><strong>{html.escape(t("about.notes_label", lang=lang))}:</strong> {html.escape(extra_note)}</p>')
    for title_key, entries in glossary_sections(page, lang):
        rows = "".join(
            f"<div><dt>{html.escape(e.label)}</dt><dd>{html.escape(e.definition)}</dd></div>" for e in entries
        )
        parts.append(f'<h5>{html.escape(t(title_key, lang=lang))}</h5><dl class="qb-glossary">{rows}</dl>')
    return f'<div class="qb-about-card">{"".join(parts)}</div>'


def build_table_info_html(name: str, palette: ThemePalette, lang: str = "id") -> str:
    """Isi popup info tabel dari qb/app/table_catalog.py (tanpa baris tabel asal, yang berupa tombol)."""
    info = get_table_info(name)
    idx = 1 if lang == "en" else 0
    roles = reader_roles(info.name)
    readers = ", ".join(role_label(r, lang=lang) for r in roles) if roles else t("tableinfo.readers_none", lang=lang)
    facts = (
        ("tableinfo.grain", info.grain[idx]),
        ("tableinfo.kind", t(KIND_KEYS[info.kind], lang=lang)),
        ("tableinfo.refresh", info.refresh[idx]),
        ("tableinfo.readers", readers),
    )
    rows = "".join(
        f"<p><strong>{html.escape(t(k, lang=lang))}:</strong> {html.escape(v)}</p>" for k, v in facts
    )
    cols_df = pd.DataFrame(
        {
            t("tableinfo.col_name", lang=lang): [c.name for c in info.columns],
            t("tableinfo.col_meaning", lang=lang): [c.meaning[idx] for c in info.columns],
        }
    )
    return (
        f'<div class="qb-table-info" data-table="{html.escape(info.name)}">'
        f"<h4><code>{html.escape(info.name)}</code></h4>{rows}"
        f'<p><strong>{html.escape(t("tableinfo.columns", lang=lang))}:</strong></p>'
        f"{build_themed_table_html(cols_df, palette, max_height=420, wrap=True)}</div>"
    )


def build_kpi_card_html(spec: KpiSpec, palette: ThemePalette, lang: str = "id") -> str:
    """Bangun markup kartu KPI interaktif dengan ikon bundar, target hitung-naik, subteks, delta, dan sparkline."""
    icon_svg = _KPI_ICONS.get(spec.icon, _KPI_ICONS["chart"])

    subtext_html = ""
    if spec.subtitle_text:
        subtext_html = f'<div class="qb-kpi-subtext">{html.escape(spec.subtitle_text)}</div>'
    target_html = build_kpi_target_html(spec.key, spec.target_actual, lang=lang)

    delta_html = ""
    if spec.delta_text:
        arrow = "▲" if spec.delta_direction == "up" else ("▼" if spec.delta_direction == "down" else "•")
        tone_cls = (
            "qb-delta-pos"
            if spec.delta_tone == "pos"
            else ("qb-delta-neg" if spec.delta_tone == "neg" else "qb-delta-neu")
        )
        period_html = (
            f'<span class="qb-kpi-delta-period">{html.escape(spec.delta_period)}</span>'
            if spec.delta_period
            else ""
        )
        delta_html = (
            '<div class="qb-kpi-delta-wrap">'
            f'<span class="qb-kpi-delta {tone_cls}">'
            f'<span aria-hidden="true">{arrow}</span>'
            f"<span>{html.escape(spec.delta_text)}</span>"
            "</span>"
            f"{period_html}"
            "</div>"
        )

    spark_color = (
        palette.deltas.pos_text
        if spec.delta_tone == "pos"
        else (palette.deltas.neg_text if spec.delta_tone == "neg" else palette.accent_primary)
    )
    spark_svg = build_sparkline_svg(spec.sparkline, spark_color)
    spark_html = f'<div class="qb-sparkline-wrap">{spark_svg}</div>' if spark_svg else ""
    active_cls = " qb-kpi-card-active" if spec.action_active else ""

    return (
        f'<div class="qb-kpi-card{active_cls}" data-kpi-key="{html.escape(spec.key)}">'
        '<div class="qb-kpi-head">'
        f'<span class="qb-kpi-icon" aria-hidden="true"><svg viewBox="0 0 24 24">{icon_svg}</svg></span>'
        f'<div class="qb-kpi-label">{html.escape(spec.label)}</div>'
        "</div>"
        f'<div class="qb-kpi-value">{html.escape(spec.value)}</div>'
        f"{subtext_html}"
        f"{target_html}"
        f'<div class="qb-kpi-foot">{delta_html}{spark_html}</div>'
        "</div>"
    )


# =========================================================================
# Pembantu Streamlit (B5, B6, B7, B8, A5)
# =========================================================================

TABLE_INFO_PENDING = "_tblinfo_pending"
TABLE_INFO_STACK = "_tblinfo_stack"


def _request_table_info(name: str) -> None:
    """Callback tombol: catat tabel yang diminta; popup dibuka render_pending_table_info() di awal run."""
    import streamlit as st

    st.session_state[TABLE_INFO_PENDING] = name
    st.session_state["_show_logout_dialog"] = False  # Streamlit hanya mengizinkan satu dialog per run


def _push_table_info(name: str) -> None:
    import streamlit as st

    st.session_state[TABLE_INFO_STACK] = [*st.session_state.get(TABLE_INFO_STACK, []), name]


def _pop_table_info() -> None:
    import streamlit as st

    st.session_state[TABLE_INFO_STACK] = st.session_state.get(TABLE_INFO_STACK, [])[:-1]


def show_table_info(name: str) -> None:
    """Satu-satunya popup info tabel (Perbaikan 13 A2), dipakai semua titik yang menyebut nama tabel.

    Tabel asal di dalam popup juga tombol: isinya berganti di popup yang sama, dengan tombol kembali.
    """
    import streamlit as st

    lang = get_lang()
    st.session_state[TABLE_INFO_STACK] = [get_table_info(name).name]

    @st.dialog(t("tableinfo.title", lang=lang), width="large")
    def _dialog() -> None:
        stack = st.session_state.get(TABLE_INFO_STACK) or [get_table_info(name).name]
        info = get_table_info(stack[-1])
        if len(stack) > 1:
            st.button(
                t("tableinfo.back", lang=lang, name=stack[-2]),
                icon=":material/arrow_back:",
                key="tblinfo_dlg_back",
                type="tertiary",
                on_click=_pop_table_info,
            )
        palette = get_palette(st.session_state.get("theme"))
        st.markdown(build_table_info_html(info.name, palette, lang=lang), unsafe_allow_html=True)
        linked = [src for src in info.sources if resolve_table_name(src)]
        external = [src for src in info.sources if not resolve_table_name(src)]
        st.markdown(f"**{t('tableinfo.sources', lang=lang)}:**")
        if info.name == "mart.etl_layer_counts":
            st.markdown(t("tableinfo.sources_all_dw", lang=lang))
        elif not info.sources:
            st.markdown(t("tableinfo.sources_none", lang=lang))
        if external:
            st.markdown(", ".join(external))
        if linked:
            with st.container(horizontal=True, key="qb_tbllinks_dlg"):
                for src in linked:
                    st.button(
                        src, key=f"tblinfo_dlg_{len(stack)}_{src}", type="tertiary", on_click=_push_table_info, args=(src,)
                    )

    _dialog()


def render_pending_table_info() -> None:
    """Buka popup yang diminta klik terakhir. Dipanggil sekali per run sebelum isi halaman dirender."""
    import streamlit as st

    name = st.session_state.pop(TABLE_INFO_PENDING, None)
    if name and resolve_table_name(name):
        show_table_info(name)


def table_info_button(name: str, scope: str, label: str | None = None, icon: str | None = None) -> None:
    """Satu tombol bergaya tautan untuk satu tabel katalog. scope membuat kunci widget unik per titik."""
    import streamlit as st

    full = get_table_info(name).name
    st.button(
        label if label is not None else full,
        key=f"tblinfo_{scope}_{full}",
        type="tertiary",
        icon=icon,
        on_click=_request_table_info,
        args=(full,),
    )


def render_table_links(names: Sequence[str], scope: str, label: str | None = None, note: str | None = None) -> None:
    """Deretan tombol info tabel: "Label: nama · nama (catatan)"."""
    import streamlit as st

    if not names:
        return
    lead = label if label is not None else t("tableinfo.links_label")
    with st.container(horizontal=True, vertical_alignment="center", key=f"qb_tbllinks_{scope}"):
        if lead:
            st.markdown(f'<span class="qb-links-label">{html.escape(lead)}:</span>', unsafe_allow_html=True, width="content")
        for name in names:
            table_info_button(name, scope)
        if note:
            st.markdown(f'<span class="qb-links-note">({html.escape(note)})</span>', unsafe_allow_html=True, width="content")


def _render_purpose_box(purpose_key: str, roles: tuple[str, ...], lang: str) -> None:
    """Kotak konteks: Untuk + Sumber data, dengan satu tombol info per tabel sumber (Perbaikan 13 A1, A2)."""
    import streamlit as st

    note_key = f"purpose.{purpose_key}.source_note"
    note = t(note_key, lang=lang) if note_key in TRANSLATIONS[lang] else None
    with st.container(key="qb_purpose_box"):
        st.markdown(build_page_purpose_html(purpose_key, lang=lang), unsafe_allow_html=True)
        render_table_links(
            purpose_tables(purpose_key, roles), "purpose", label=t("purpose.label_source", lang=lang), note=note
        )


def render_detail_controls(
    sources: dict[str, tuple[str, str]],
    source_key: str,
    search_key: str,
    lang: str,
) -> tuple[str, str]:
    """Kontrol tab Tabel detail: pilihan sumber + tombol info tabel, kotak pencarian + kolom yang dicari.

    sources: kode -> (kunci i18n label, nama tabel di katalog[, tabel untuk daftar kolom pencarian]).
    """
    import streamlit as st

    codes = list(sources)
    if len(codes) > 1:
        c_src, c_info, c_search = st.columns([1.5, 0.14, 1.4])
        with c_src:
            choice = st.selectbox(
                t("common.table_source", lang=lang),
                options=codes,
                format_func=lambda k, _l=lang: t(sources[k][0], lang=_l),
                key=source_key,
            )
        with c_info:
            with st.container(key=f"qb_srcinfo_{source_key}"):
                full = get_table_info(sources[choice][1]).name
                st.button(
                    "",
                    icon=":material/info:",
                    key=f"tblinfo_{source_key}_{full}",
                    type="tertiary",
                    help=t("tableinfo.button_help", lang=lang, name=full),
                    on_click=_request_table_info,
                    args=(full,),
                )
        search_col = c_search
    else:
        choice = codes[0]
        render_table_links([sources[choice][1]], source_key, label=t("common.table_source", lang=lang))
        search_col = st.container()
    with search_col:
        query = st.text_input(
            t("common.search", lang=lang),
            placeholder=t("common.search_placeholder", lang=lang),
            key=search_key,
        )
        cols_table = sources[choice][-1]
        st.caption(t("common.search_columns", lang=lang, cols=", ".join(search_column_labels(cols_table, lang))))
    return choice, (query or "").strip()


def render_page_header(
    page_key: str,
    session: Any,
    palette: ThemePalette,
    latest_date: date | None,
    subtitle_key: str,
    global_latest_date: date | None = None,
    purpose_key: str | None = None,
) -> date | None:
    """Bar atas seragam (B5 + Tugas 5): sapaan + peran, lencana kesegaran GLOBAL, judul, dan keterangan data halaman.

    Mengembalikan tanggal kesegaran global (`data_until`) yang dipakai halaman untuk mendeteksi bulan berjalan parsial.
    """
    import streamlit as st

    lang = get_lang()
    hour = datetime.now().hour
    # Perbaikan 12 butir 1: sapaan memakai label peran manusiawi, bukan kode r_* atau username u_*
    roles = tuple(getattr(session, "roles", ()) or ())
    primary = getattr(session, "primary_role", None) or (roles[0] if roles else "")
    greeting = t(greeting_key_for_hour(hour), lang=lang, user=role_label(primary, lang=lang))
    role_labels = ", ".join(role_label(r, lang=lang) for r in session.roles)

    eff_global = global_latest_date
    last_success_at: datetime | None = None
    if eff_global is None and getattr(session, "conn", None) is not None:
        eff_global, last_success_at = resolve_global_freshness(session.conn, session.roles, fallback_date=latest_date)
    if eff_global is None:
        eff_global = latest_date

    badge_html = build_freshness_badge_html(eff_global, palette, lang=lang, last_success_at=last_success_at)

    st.markdown(
        '<div class="qb-page-marker">'
        '<div class="qb-topbar">'
        '<div class="qb-topbar-left">'
        f'<span class="qb-greeting-title">{html.escape(greeting)}</span>'
        f'<span class="qb-role-pill">{html.escape(role_labels)}</span>'
        "</div>"
        f"{badge_html}"
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )
    st.title(t(f"page.{page_key}", lang=lang))
    st.caption(t(subtitle_key, lang=lang))
    if purpose_key:
        _render_purpose_box(purpose_key, tuple(session.roles), lang)
    if latest_date is not None:
        page_note = t("freshness.page_data_until", lang=lang, date=fmt_date(latest_date, lang=lang))
        st.markdown(f'<div class="qb-page-data-note">{html.escape(page_note)}</div>', unsafe_allow_html=True)
    return eff_global


def _apply_preset_callback(
    start_key: str,
    end_key: str,
    preset_key: str,
    preset: str,
    min_d: date,
    max_d: date,
    lang: str,
) -> None:
    import streamlit as st

    s, e = compute_quick_range(min_d, max_d, preset)
    st.session_state[start_key] = s
    st.session_state[end_key] = e
    st.session_state[preset_key] = preset
    st.toast(t("toast.filter_applied", lang=lang, label=t(f"chip.{preset}", lang=lang)))


def render_period_filter_bar(
    prefix: str,
    min_d: date,
    max_d: date,
    start_key: str,
    end_key: str,
    lang: str | None = None,
    extra_cols_spec: Sequence[float] | None = None,
) -> tuple[date, date, list[Any]]:
    """Baris 1: chip cepat [1B][6B][1T][Semua] + Dari/Sampai; Baris 2: slot filter khusus halaman (Tugas 7)."""
    import streamlit as st

    active = lang or get_lang()
    preset_key = f"{prefix}_active_preset"

    # Pastikan nilai awal state valid dan berada dalam batas min_d..max_d.
    # Perbaikan 12 butir 3: nilai awal = 12 bulan terakhir sampai data_until (chip 1T aktif).
    default_s, default_e = compute_quick_range(min_d, max_d, DEFAULT_PERIOD_PRESET)
    cur_s = st.session_state.get(start_key)
    cur_e = st.session_state.get(end_key)
    if not isinstance(cur_s, date) or cur_s < min_d or cur_s > max_d:
        st.session_state[start_key] = default_s
    if not isinstance(cur_e, date) or cur_e < min_d or cur_e > max_d:
        st.session_state[end_key] = default_e
    if preset_key not in st.session_state:
        st.session_state[preset_key] = DEFAULT_PERIOD_PRESET

    eff_s = st.session_state[start_key]
    eff_e = st.session_state[end_key]
    matched_preset = detect_active_preset(
        eff_s,
        eff_e,
        min_d,
        max_d,
        preferred=st.session_state.get(preset_key),
    )

    # Baris 1: Chip periode cepat + Dari Tanggal + Sampai Tanggal (tanpa desak-desakan)
    row1 = st.columns([2.2, 1.0, 1.0])
    with row1[0]:
        st.caption(t("common.quick_range", lang=active))
        with st.container(key=f"qb_chips_{prefix}"):
            chip_cols = st.columns(len(QUICK_PRESETS))
            for idx, preset in enumerate(QUICK_PRESETS):
                with chip_cols[idx]:
                    st.button(
                        t(f"chip.{preset}", lang=active),
                        key=f"{prefix}_chip_{preset}",
                        type="primary" if matched_preset == preset else "secondary",
                        width="stretch",
                        on_click=_apply_preset_callback,
                        args=(start_key, end_key, preset_key, preset, min_d, max_d, active),
                    )

    with row1[1]:
        start_date = st.date_input(
            t("common.start_date", lang=active),
            min_value=min_d,
            max_value=max_d,
            key=start_key,
        )
    with row1[2]:
        end_date = st.date_input(
            t("common.end_date", lang=active),
            min_value=min_d,
            max_value=max_d,
            key=end_key,
        )

    if start_date > end_date:
        start_date, end_date = end_date, start_date

    # Baris 2: filter khusus halaman agar chip di baris 1 tidak pernah terpotong
    extra_cols: list[Any] = []
    if extra_cols_spec:
        extra_cols = list(st.columns(list(extra_cols_spec)))
    return start_date, end_date, extra_cols


def render_kpi_row(
    specs: Sequence[KpiSpec],
    palette: ThemePalette,
    lang: str | None = None,
) -> None:
    """Render kartu KPI seragam: popover ⓘ di pojok kanan atas kartu, tombol aksi lebar penuh di bawah kartu."""
    import streamlit as st

    active = lang or get_lang()
    cols = st.columns(len(specs))
    for col, spec in zip(cols, specs):
        with col:
            with st.container(key=f"qb_kpi_box_{spec.key}"):
                st.markdown(build_kpi_card_html(spec, palette, lang=active), unsafe_allow_html=True)
                with st.popover("i", width="content"):
                    st.markdown(f"**{spec.label}**")
                    if spec.info_body:
                        st.write(spec.info_body)
                    if spec.info_source:
                        render_table_links(
                            [get_table_info(spec.info_source).name],
                            f"kpi_{spec.key}",
                            label=t("common.data_source_label", lang=active),
                        )
            if spec.action_label and spec.on_action is not None:
                st.button(
                    spec.action_label,
                    key=f"kpi_act_{spec.key}",
                    type="primary" if spec.action_active else "secondary",
                    width="stretch",
                    on_click=spec.on_action,
                )


def render_loading_skeleton(placeholder: Any, kind: str = "kpi") -> None:
    """Tampilkan placeholder skeleton sementara data dimuat (tanpa penundaan buatan)."""
    if kind == "kpi":
        placeholder.markdown(
            '<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:0.75rem;margin:0.5rem 0;">'
            '<div class="qb-skeleton-box" style="height:108px;"></div>'
            '<div class="qb-skeleton-box" style="height:108px;"></div>'
            '<div class="qb-skeleton-box" style="height:108px;"></div>'
            '<div class="qb-skeleton-box" style="height:108px;"></div>'
            "</div>",
            unsafe_allow_html=True,
        )
    else:
        placeholder.markdown(
            '<div style="display:grid;grid-template-columns:2fr 1fr;gap:0.75rem;margin:0.5rem 0;">'
            '<div class="qb-skeleton-box" style="height:320px;"></div>'
            '<div class="qb-skeleton-box" style="height:320px;"></div>'
            "</div>",
            unsafe_allow_html=True,
        )


def extract_plotly_point(event: Any) -> dict[str, Any] | None:
    """Ekstrak titik pertama yang dipilih dari st.plotly_chart(..., on_select='rerun')."""
    if event is None:
        return None
    sel = event.get("selection") if isinstance(event, dict) else getattr(event, "selection", None)
    if not sel:
        return None
    points = sel.get("points") if isinstance(sel, dict) else getattr(sel, "points", None)
    if not points:
        return None
    first = points[0]
    return dict(first) if isinstance(first, dict) else None


# =========================================================================
# Perbaikan 9 butir 1: filter klik grafik yang stabil dan bisa dibatalkan
# =========================================================================
# Seleksi Plotly tersimpan di state widget. Tanpa pelacakan, nilai lama terus
# memasang ulang filter setiap rerun sehingga chip ✕ tidak bisa membatalkan.
# Solusi: filter hanya berubah saat seleksi BERUBAH, dan pembatalan chip
# menaikkan versi kunci grafik agar widget dipasang ulang dengan seleksi kosong.

PLOTLY_CLICK_SELECTION: dict[str, Any] = {"on_select": "rerun", "selection_mode": ("points",)}


def chart_selection_value(event: Any, index: int = 0) -> str | None:
    """Nilai customdata[index] dari titik pertama yang dipilih, atau None bila tidak ada seleksi."""
    pt = extract_plotly_point(event)
    if not pt:
        return None
    cd = pt.get("customdata")
    if isinstance(cd, (list, tuple)) and len(cd) > index and cd[index] not in (None, ""):
        return str(cd[index])
    return None


def resolve_chart_filter(
    selected: str | None,
    last_seen: str | None,
    current: str | None,
) -> tuple[str | None, str | None, bool]:
    """Logika murni: kembalikan (filter_baru, seleksi_terakhir, berubah).

    - Seleksi sama dengan yang terakhir diproses: filter tidak disentuh (chip ✕ tetap berlaku).
    - Seleksi baru: filter mengikuti seleksi (None = klik ulang/klik kosong membatalkan).
    """
    if selected == last_seen:
        return current, last_seen, False
    return selected, selected, True


def chart_widget_key(base_key: str, state_key: str) -> str:
    """Kunci st.plotly_chart berversi; versi naik saat chip filter dibatalkan."""
    import streamlit as st

    ver = int(st.session_state.get(f"{state_key}__ver", 0) or 0)
    return f"{base_key}__v{ver}"


def chart_filter_toast_message(
    prev_val: str | None,
    new_val: str | None,
    *,
    label_fn: Callable[[str], str] | None = None,
    lang: str | None = None,
) -> str | None:
    """Pesan toast filter grafik HANYA saat nilai berubah (None bila tetap agar tidak berulang tiap rerun)."""
    if prev_val == new_val:
        return None
    active = lang or get_lang()
    if new_val:
        lbl = label_fn(new_val) if label_fn is not None else str(new_val)
        return t("toast.filter_applied", lang=active, label=lbl)
    if prev_val:
        return t("toast.filter_cleared", lang=active)
    return None


def sync_chart_filter(
    event: Any,
    state_key: str,
    index: int = 0,
    allowed: Sequence[str] | None = None,
    *,
    label_fn: Callable[[str], str] | None = None,
    lang: str | None = None,
    notify: bool = False,
) -> bool:
    """Sinkronkan seleksi grafik ke st.session_state[state_key]; True bila filter berubah."""
    import streamlit as st

    prev_val = st.session_state.get(state_key)
    selected = chart_selection_value(event, index=index)
    if selected is not None and allowed is not None and selected not in allowed:
        selected = None
    new_val, seen, changed = resolve_chart_filter(
        selected,
        st.session_state.get(f"{state_key}__seen"),
        prev_val,
    )
    if changed:
        st.session_state[f"{state_key}__seen"] = seen
        st.session_state[state_key] = new_val
        if notify:
            msg = chart_filter_toast_message(prev_val, new_val, label_fn=label_fn, lang=lang)
            if msg:
                st.toast(msg)
    return changed


def clear_chart_filter_state(state: Any, state_key: str) -> None:
    """Batalkan filter klik grafik: kosongkan nilai, lupakan seleksi, dan naikkan versi kunci grafik."""
    state[state_key] = None
    state[f"{state_key}__seen"] = None
    state[f"{state_key}__ver"] = int(state.get(f"{state_key}__ver", 0) or 0) + 1


def month_filter_window(year_month: str | None, start: date, end: date) -> tuple[date, date] | None:
    """Rentang tanggal bulan 'YYYY-MM' yang diklik, dipotong ke [start, end]; None bila tidak valid/di luar."""
    text = str(year_month or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})", text)
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    if not 1 <= mo <= 12:
        return None
    m_start = date(y, mo, 1)
    m_end = (date(y + 1, 1, 1) if mo == 12 else date(y, mo + 1, 1)) - timedelta(days=1)
    lo, hi = max(start, m_start), min(end, m_end)
    if lo > hi:
        return None
    return lo, hi


def render_active_filter_chip(
    filter_value: str | None,
    state_key: str,
    chip_key: str,
    lang: str | None = None,
) -> None:
    """Render chip 'Filter: <nilai> ✕' untuk membatalkan filter klik grafik/KPI."""
    if not filter_value:
        return
    import streamlit as st

    active = lang or get_lang()

    def _clear() -> None:
        clear_chart_filter_state(st.session_state, state_key)
        st.toast(t("toast.filter_cleared", lang=active))

    st.button(
        t("common.filter_chip", lang=active, val=filter_value),
        key=chip_key,
        type="primary",
        on_click=_clear,
    )


def _page_delta_callback(page_key: str, delta: int, total_pages: int) -> None:
    import streamlit as st

    cur = int(st.session_state.get(page_key, 1))
    st.session_state[page_key] = max(1, min(cur + delta, total_pages))


def _download_toast_callback(lang: str) -> None:
    import streamlit as st

    st.toast(t("toast.csv_downloaded", lang=lang))


def dataframe_csv_bytes(raw_df: pd.DataFrame, lang: str) -> bytes:
    """CSV nilai asli dengan judul kolom sesuai bahasa aktif."""
    return translate_columns(raw_df, lang=lang).to_csv(index=False).encode("utf-8")


def render_paginated_table_with_csv(
    display_df: pd.DataFrame,
    raw_df: pd.DataFrame,
    total_db_rows: int,
    palette: ThemePalette,
    table_key: str,
    filter_signature: tuple[Any, ...],
    csv_filename: str,
    csv_button_key: str,
    lang: str | None = None,
    order_kind: str = "recent",
    page_size: int = PAGE_SIZE,
    show_inline_csv: bool = True,
) -> bytes:
    """Render tabel HTML berpaginasi 100 baris/halaman + tombol Unduh CSV seluruh baris hasil."""
    import streamlit as st

    active = lang or get_lang()
    page_key = f"{table_key}_page"
    sig_key = f"{table_key}_sig"

    full_sig = (filter_signature, len(display_df))
    if st.session_state.get(sig_key) != full_sig:
        st.session_state[sig_key] = full_sig
        st.session_state[page_key] = 1

    current_page = int(st.session_state.get(page_key, 1))
    sliced = paginate_dataframe(display_df, page=current_page, page_size=page_size)
    st.session_state[page_key] = sliced.page

    count_note = format_row_count_note(len(display_df), total_db_rows, lang=active, order=order_kind)
    page_range_note = t(
        "table.page_range",
        lang=active,
        start=fmt_number(sliced.start_row, 0, lang=active),
        end=fmt_number(sliced.end_row, 0, lang=active),
        page=fmt_number(sliced.page, 0, lang=active),
        pages=fmt_number(sliced.total_pages, 0, lang=active),
    )
    scanned = raw_df.attrs.get("search_scanned_rows")
    scope_note = (
        " " + t("common.search_scope_capped", lang=active, scanned=fmt_number(scanned, 0, lang=active))
        if scanned
        else ""
    )
    st.caption(f"{count_note} {page_range_note}{scope_note}")
    render_themed_table(sliced.df, palette)
    render_table_links(_tables_in_frame(sliced.df), table_key)

    if sliced.total_pages > 1:
        p1, p2, p3 = st.columns([1.2, 2.0, 1.2])
        with p1:
            st.button(
                t("table.prev_page", lang=active),
                key=f"{table_key}_prev",
                disabled=(sliced.page <= 1),
                width="stretch",
                on_click=_page_delta_callback,
                args=(page_key, -1, sliced.total_pages),
            )
        with p2:
            st.markdown(
                f'<div class="qb-page-info">{html.escape(t("table.page_indicator", lang=active, page=sliced.page, pages=sliced.total_pages))}</div>',
                unsafe_allow_html=True,
            )
        with p3:
            st.button(
                t("table.next_page", lang=active),
                key=f"{table_key}_next",
                disabled=(sliced.page >= sliced.total_pages),
                width="stretch",
                on_click=_page_delta_callback,
                args=(page_key, 1, sliced.total_pages),
            )

    csv_bytes = dataframe_csv_bytes(raw_df, active)
    if show_inline_csv:
        st.download_button(
            label=t("common.download_csv", lang=active),
            data=csv_bytes,
            file_name=csv_filename,
            mime="text/csv",
            key=csv_button_key,
            on_click=_download_toast_callback,
            args=(active,),
        )
    return csv_bytes


def _tables_in_frame(df: pd.DataFrame, caption: str | None = None) -> list[str]:
    """Nama tabel katalog yang tampil di sel tabel atau keterangannya."""
    cells = [v for col in df.columns for v in df[col].unique() if isinstance(v, str)]
    return find_table_names(*cells, caption)


def render_section_table(
    title: str,
    display_df: pd.DataFrame,
    palette: ThemePalette,
    caption: str | None = None,
    max_height: int = 360,
    lang: str | None = None,
    wrap: bool = False,
) -> None:
    """Perbaikan 12 butir 3: tabel ringkas pengganti grafik pendamping (judul + tabel HTML bertema).

    wrap=True (12b F-05) hanya untuk tabel metadata agar teks membungkus tanpa scroll horizontal.
    """
    import streamlit as st

    from qb.app.theme import render_chart_title

    active = lang or get_lang()
    render_chart_title(title)
    if display_df is None or display_df.empty:
        st.info(t("common.no_data", lang=active))
        return
    render_themed_table(display_df, palette, max_height=max_height, wrap=wrap)
    if caption:
        st.caption(caption)
    # Perbaikan 13 A2: sel tabel HTML tidak bisa berisi tombol, jadi tombol info ditaruh tepat di bawahnya
    render_table_links(_tables_in_frame(display_df, caption), re.sub(r"\W+", "_", title.lower()))


def _wbr(value: Any) -> str:
    """Nama kolom panjang boleh patah setelah garis bawah, bukan di tengah kata."""
    return html.escape(str(value)).replace("_", "_<wbr>")


def render_link_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    widths: Sequence[float],
    scope: str,
) -> None:
    """Tabel yang selnya bisa berisi tombol info tabel (Perbaikan 13 D).

    Sel berupa teks, atau tuple nama tabel katalog yang dirender sebagai tombol.
    """
    import streamlit as st

    with st.container(key=f"qb_linktable_{scope}", gap=None):
        with st.container(key=f"qb_linkrow_{scope}_head"):
            for col, head in zip(st.columns(widths, gap="xsmall"), headers):
                col.markdown(f'<div class="qb-link-head">{html.escape(head)}</div>', unsafe_allow_html=True)
        for i, row in enumerate(rows):
            with st.container(key=f"qb_linkrow_{scope}_{i}"):
                for col, cell in zip(st.columns(widths, gap="xsmall"), row):
                    with col:
                        if isinstance(cell, tuple):
                            for name in cell:
                                table_info_button(name, f"{scope}{i}", label=name.removeprefix("edw.") if len(cell) > 1 else None)
                        else:
                            st.markdown(f'<div class="qb-link-cell">{_wbr(cell)}</div>', unsafe_allow_html=True)


def render_glossary_tab(
    page: str,
    tables: Sequence[str],
    date_window: tuple[date, date] | None,
    lang: str | None = None,
    extra_note: str | None = None,
) -> None:
    """Tab 'Tentang data': glosarium semua istilah di halaman, lalu nama tabel dengan tombol info (Perbaikan 13 C)."""
    import streamlit as st

    active = lang or get_lang()
    idx = 1 if active == "en" else 0
    st.markdown(build_glossary_html(page, date_window, lang=active, extra_note=extra_note), unsafe_allow_html=True)
    if not tables:
        return
    st.markdown(f"**{t('glossary.group_tables', lang=active)}**")
    with st.container(key="qb_glossary_tables"):
        for name in tables:
            info = get_table_info(name)
            with st.container(horizontal=True, vertical_alignment="center", key=f"qb_tbllinks_gloss_{info.short_name}"):
                table_info_button(name, "gloss")
                st.markdown(
                    f'<span class="qb-links-note">{html.escape(info.grain[idx])}</span>',
                    unsafe_allow_html=True,
                    width="content",
                )


def render_downloads_tab_content(
    csv_bytes: bytes | None,
    row_count: int,
    total_db_rows: int,
    csv_filename: str,
    download_key: str,
    date_window: tuple[date, date],
    source_label: str,
    lang: str | None = None,
    table: str | None = None,
) -> None:
    """Tab 'Unduhan': ringkasan dataset lengkap dan tombol unduh CSV seluruh baris."""
    import streamlit as st

    active = lang or get_lang()
    if csv_bytes is None or row_count == 0:
        st.info(t("common.no_data", lang=active))
        return
    win_str = f"{fmt_date(date_window[0], lang=active)} – {fmt_date(date_window[1], lang=active)}"
    st.markdown(
        '<div class="qb-about-card">'
        f'<h4>{html.escape(t("downloads.title", lang=active))}</h4>'
        f'<p><strong>{html.escape(t("common.table_source", lang=active))}:</strong> {html.escape(source_label)}</p>'
        f'<p><strong>{html.escape(t("about.window_label", lang=active))}:</strong> {html.escape(win_str)}</p>'
        f'<p><strong>{html.escape(t("downloads.rows_label", lang=active))}:</strong> '
        f'{html.escape(t("downloads.rows_value", lang=active, count=fmt_number(row_count, 0, lang=active), total=fmt_number(total_db_rows, 0, lang=active)))}</p>'
        "</div>",
        unsafe_allow_html=True,
    )
    if table:
        render_table_links([get_table_info(table).name], download_key)
    st.download_button(
        label=t("downloads.cta", lang=active),
        data=csv_bytes,
        file_name=csv_filename,
        mime="text/csv",
        type="primary",
        key=download_key,
        on_click=_download_toast_callback,
        args=(active,),
    )
