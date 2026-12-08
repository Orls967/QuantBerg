"""Unit test untuk Perbaikan 8 (Tugas 1 s.d. Tugas 4)."""
from __future__ import annotations

from datetime import date

import plotly.graph_objects as go

from qb.app.charts import (
    apply_monthly_axis_labels,
    apply_yearly_date_ticks,
    compute_monthly_axis_ticks,
    format_axis_category_label,
)
from qb.app.theme import THEMES, build_theme_css, contrast_ratio, get_palette
from qb.app.ui import build_scroll_top_html, compute_period_delta, format_delta_period_pair


# =========================================================================
# Tugas 1: Skrip gulir-ke-atas memuat nonce halaman aktif dan menyasar stMain
# =========================================================================

def test_fix8_tugas1_scroll_top_html_has_page_nonce_and_stmain_target():
    h1 = build_scroll_top_html("data_quality", seq=3)
    h2 = build_scroll_top_html("market", seq=4)
    assert 'data-qb-scroll-page="data_quality"' in h1
    assert 'data-qb-scroll-nonce="data_quality:3"' in h1
    assert h1 != h2
    assert '[data-testid="stMain"]' in h1
    assert '[data-testid="stAppViewContainer"]' in h1
    assert "section.main" in h1
    assert "requestAnimationFrame" in h1
    assert "setTimeout(goTop, 80)" in h1
    assert "setTimeout(goTop, 420)" in h1
    # Tidak boleh memakai guard "sekali pasang" agar berjalan di setiap pindah halaman
    assert "__qbScrollInstalled" not in h1


# =========================================================================
# Tugas 2: Ikon tombol lipat/buka sidebar & header kontras >= 3:1 di 3 tema
# =========================================================================

def test_fix8_tugas2_sidebar_collapse_expand_and_header_icon_css_contrast():
    required_selectors = (
        '[data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"]',
        '[data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"]',
        '[data-testid="collapsedControl"] [data-testid="stIconMaterial"]',
        '[data-testid="stHeader"] button [data-testid="stIconMaterial"]',
    )
    for name, pal in THEMES.items():
        css = build_theme_css(pal)
        for sel in required_selectors:
            assert sel in css, f"{name}: selektor {sel} tidak ada di CSS"
        # Kontras ikon (text_primary) vs tombol (bg_card) dan vs latar halaman >= 3:1
        assert contrast_ratio(pal.text_primary, pal.bg_card) >= 3.0, f"{name}: ikon tombol lipat kurang kontras"
        assert contrast_ratio(pal.text_primary, pal.bg_page) >= 3.0, f"{name}: ikon header kurang kontras"
        assert contrast_ratio(pal.accent_primary, pal.bg_hover) >= 3.0, f"{name}: ikon hover kurang kontras"


# =========================================================================
# Tugas 3: Tick tahunan Januari, bebas '(berjalan)' di sumbu X, label kategori <br>
# =========================================================================

def test_fix8_tugas3_yearly_january_ticks_no_ongoing_on_axis_and_wrapped_categories():
    # Seri bulanan 6 tahun (Jan 2021 .. Nov 2026 parsial sampai 9 Nov)
    months = [f"{y:04d}-{m:02d}" for y in range(2021, 2027) for m in range(1, 13) if (y, m) <= (2026, 11)]
    tickvals, ticktext, ongoing = compute_monthly_axis_ticks(
        months, data_until=date(2026, 11, 9), lang="id", max_ticks=6
    )
    assert len(tickvals) == 6
    assert ticktext == ["Jan<br>2021", "Jan<br>2022", "Jan<br>2023", "Jan<br>2024", "Jan<br>2025", "Jan<br>2026"]
    assert all("(berjalan)" not in lbl and "(ongoing)" not in lbl for lbl in ticktext)
    assert ongoing is not None and ongoing[1] == "Nov 2026 (berjalan)"

    # Uji juga mode EN + apply_monthly_axis_labels menambah anotasi, bukan teks panjang di sumbu
    fig = go.Figure(go.Bar(x=[f"{m}-01" for m in months], y=list(range(len(months)))))
    apply_monthly_axis_labels(
        fig, months, data_until=date(2026, 11, 9), lang="en", max_ticks=6, palette=get_palette("dark")
    )
    assert fig.layout.xaxis.tickangle == 0
    assert list(fig.layout.xaxis.ticktext) == ["Jan<br>2021", "Jan<br>2022", "Jan<br>2023", "Jan<br>2024", "Jan<br>2025", "Jan<br>2026"]
    assert all("(ongoing)" not in lbl for lbl in fig.layout.xaxis.ticktext)
    assert any("Nov 2026 (ongoing)" in (ann.text or "") for ann in fig.layout.annotations)

    # Uji grafik harian multi-tahun
    fig_d = go.Figure(go.Scatter(x=["2021-01-04", "2023-06-15", "2026-11-08"], y=[6000, 6800, 7200]))
    apply_yearly_date_ticks(fig_d, ["2021-01-04", "2023-06-15", "2026-11-08"], lang="id", max_ticks=6)
    assert fig_d.layout.xaxis.tickangle == 0
    assert list(fig_d.layout.xaxis.ticktext) == ["Jan<br>2021", "Jan<br>2022", "Jan<br>2023", "Jan<br>2024", "Jan<br>2025", "Jan<br>2026"]

    # Label kategori panjang diringkas & dibungkus dengan <br>
    assert format_axis_category_label("Tidak diketahui", "id") == "Tak<br>diketahui"
    assert format_axis_category_label("Sistem (otomatis)", "id") == "Sistem<br>(otomatis)"
    assert format_axis_category_label("System (automated)", "en") == "System<br>(auto)"
    assert format_axis_category_label("Mobile", "id") == "Mobile"


# =========================================================================
# Tugas 4: Label delta KPI menyebut kedua periode ('Okt vs Sep 2026' / 'Oct vs Sep 2026')
# =========================================================================

def test_fix8_tugas4_delta_label_names_both_periods_bilingual():
    periods = ["2026-09", "2026-10", "2026-11"]
    values = [1000.0, 1085.0, 220.0]

    d_id = compute_period_delta(periods, values, data_until=date(2026, 11, 9), lang="id")
    d_en = compute_period_delta(periods, values, data_until=date(2026, 11, 9), lang="en")
    assert d_id.text == "+8,5%"
    assert d_id.period_label == "Okt vs Sep 2026"
    assert d_en.text == "+8.5%"
    assert d_en.period_label == "Oct vs Sep 2026"

    # Lintas tahun: Jan 2026 vs Des 2025 / Dec 2025
    assert format_delta_period_pair("2026-01", "2025-12", granularity="month", lang="id") == "Jan 2026 vs Des 2025"
    assert format_delta_period_pair("2026-01", "2025-12", granularity="month", lang="en") == "Jan 2026 vs Dec 2025"

    # Granularitas harian (Pasar)
    assert format_delta_period_pair(date(2026, 11, 6), date(2026, 11, 5), granularity="day", lang="id") == "06 vs 05 Nov 2026"
    assert format_delta_period_pair(date(2026, 11, 6), date(2026, 11, 5), granularity="day", lang="en") == "Nov 06 vs 05, 2026"
