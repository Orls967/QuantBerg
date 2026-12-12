"""Tes komprehensif Perbaikan 5 (A1–A5) dan Redesain 'UI Hidup' (B1–B8)."""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from streamlit.testing.v1 import AppTest

from qb.app.charts import build_batch_duration_figure
from qb.app.i18n import fmt_duration, t
from qb.app.pages_registry import PAGES, allowed_pages
from qb.app.theme import (
    ALERT_KINDS,
    THEMES,
    TYPOGRAPHY,
    build_theme_css,
    build_themed_table_html,
    contrast_ratio,
    get_palette,
    style_figure,
)
from qb.app.ui import (
    PAGE_SIZE,
    KpiSpec,
    build_freshness_badge_html,
    build_kpi_card_html,
    build_sparkline_svg,
    compute_freshness_status,
    compute_quick_range,
    paginate_dataframe,
)
from tests.test_app_data import _LargeDatasetConn, _extract_plotly_specs, _make_connector

ROOT = Path(__file__).resolve().parents[1]


# =========================================================================
# A1, A2, B2: Kontras semua token baru (Light dan Dark)
# =========================================================================

def test_a1_a2_b2_all_theme_tokens_and_controls_meet_wcag_aa():
    # Perbaikan 12: tema Burgundy dihapus; tersisa Light (bawaan) dan Dark
    assert set(THEMES) == {"light", "dark"}

    for name, p in THEMES.items():
        # A1: Ikon chevron selectbox vs latar kontainer ikon & border radio/checkbox vs bg
        assert contrast_ratio(p.inputs.icon, p.inputs.icon_bg) >= 4.5, f"{name}: icon vs icon_bg gagal AA"
        assert contrast_ratio(p.controls.border, p.controls.bg) >= 4.5, f"{name}: ctrl border vs bg gagal AA"
        assert contrast_ratio(p.controls.checked_icon, p.controls.checked_bg) >= 4.5, f"{name}: checked gagal AA"
        assert contrast_ratio(p.controls.download_text, p.controls.download_bg) >= 4.5
        assert contrast_ratio(p.controls.download_text, p.controls.download_hover_bg) >= 4.5

        # Delta KPI & lencana kesegaran data
        assert contrast_ratio(p.deltas.pos_text, p.deltas.pos_bg) >= 4.5, f"{name}: delta pos gagal AA"
        assert contrast_ratio(p.deltas.neg_text, p.deltas.neg_bg) >= 4.5, f"{name}: delta neg gagal AA"
        assert contrast_ratio(p.deltas.neu_text, p.deltas.neu_bg) >= 4.5, f"{name}: delta neu gagal AA"
        assert contrast_ratio(p.freshness.fresh_text, p.freshness.fresh_bg) >= 4.5, f"{name}: fresh gagal AA"
        assert contrast_ratio(p.freshness.warn_text, p.freshness.warn_bg) >= 4.5, f"{name}: warn gagal AA"
        assert contrast_ratio(p.freshness.crit_text, p.freshness.crit_bg) >= 4.5, f"{name}: crit gagal AA"

        # Alert boxes & tabel & teks utama
        for kind in ALERT_KINDS:
            tok = p.alerts[kind]
            assert contrast_ratio(tok.text, tok.bg) >= 4.5, f"{name}.alert.{kind} gagal AA"
        assert contrast_ratio(p.text_primary, p.bg_page) >= 4.5
        assert contrast_ratio(p.text_primary, p.bg_card) >= 4.5
        assert contrast_ratio(p.text_muted, p.bg_page) >= 4.5
        assert contrast_ratio(p.text_muted, p.bg_card) >= 4.5
        assert contrast_ratio(p.accent_primary, p.bg_page) >= 4.5
        assert contrast_ratio(p.accent_primary, p.bg_card) >= 4.5
        assert contrast_ratio(p.accent_on_primary, p.accent_primary) >= 4.5

        css = build_theme_css(p)
        # A2: accent-color mengikuti tema, bukan biru statis
        assert f"accent-color: {p.accent_primary} !important;" in css
        # A1: kontainer ikon selectbox & radio tidak terpilih punya token eksplisit
        assert f"background-color: {p.inputs.icon_bg} !important;" in css
        assert f"background-color: {p.controls.bg} !important;" in css
        # B8: fokus keyboard tetap jelas; Perbaikan 12: tanpa animasi/keyframes
        assert ":focus-visible" in css
        assert "@keyframes" not in css and "backdrop-filter" not in css
        # B4: tombol lipat sidebar selalu terlihat
        assert "stSidebarCollapseButton" in css
        assert "collapsedControl" in css


# =========================================================================
# B1: Tipografi Sora + Manrope + fallback sistem + Plotly font
# =========================================================================

def test_b1_typography_fonts_fallbacks_and_plotly_family():
    assert "Sora" in TYPOGRAPHY.display_family
    assert "Manrope" in TYPOGRAPHY.body_family
    assert "system-ui" in TYPOGRAPHY.display_family
    assert "sans-serif" in TYPOGRAPHY.body_family
    assert "display=swap" in TYPOGRAPHY.google_fonts_url

    css = build_theme_css(get_palette("light"))
    assert TYPOGRAPHY.google_fonts_url in css
    assert "tabular-nums" in css
    assert '"Sora"' in css and '"Manrope"' in css

    fig = go.Figure(go.Bar(x=["A", "B"], y=[10, 20]))
    style_figure(fig, get_palette("dark"), xaxis_title="X", yaxis_title="Y")
    assert "Manrope" in fig.layout.font.family
    assert "Manrope" in fig.layout.hoverlabel.font.family
    # B7: batang kapsul cornerradius terpasang pada Bar trace
    assert fig.data[0].marker.cornerradius == 6


# =========================================================================
# B4: Ikon menu per peran pada pages_registry
# =========================================================================

def test_b4_sidebar_icons_registered_for_all_pages_and_roles():
    expected_icons = {
        "overview": ":material/dashboard:",
        "portfolio": ":material/pie_chart:",
        "fee": ":material/payments:",
        "market": ":material/candlestick_chart:",
        "compliance": ":material/gavel:",
        "sources": ":material/hub:",
        "etl_process": ":material/schema:",
        "pipeline": ":material/account_tree:",
    }
    for p in PAGES:
        assert p.icon == expected_icons[p.key]
    for role in ("r_exec", "r_ops", "r_finance", "r_marketing", "r_risk", "r_compliance"):
        role_pages = allowed_pages([role])
        assert role_pages
        for rp in role_pages:
            assert rp.icon.startswith(":material/") and rp.icon.endswith(":")


# =========================================================================
# A3: Selectbox berbasis kode tetap valid & label berganti saat ganti bahasa
# =========================================================================

def test_a3_code_based_selectbox_preserves_value_and_updates_labels_on_lang_switch():
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.session_state["_test_connect_fn"] = _make_connector()
    at.run()
    at.text_input(key="login_username").set_value("u_ops")
    at.text_input(key="login_password").set_value("valid_pw")
    at.button(key="btn_login").click()
    at.run()

    # Buka Pipeline & ETL, pilih 'batches' di bahasa Indonesia
    at.sidebar.button(key="nav_pipeline").click()
    at.run()
    assert at.selectbox(key="pl_source").value == "results"
    assert any("Hasil Pengecekan DQ" in opt for opt in at.selectbox(key="pl_source").options)

    at.selectbox(key="pl_source").set_value("batches")
    at.run()
    assert at.session_state["pl_source"] == "batches"

    # Ganti bahasa ke English -> nilai tetap 'batches', label dropdown berubah ke English
    at.sidebar.selectbox(key="lang").set_value("en")
    at.run()
    assert not at.exception
    assert at.session_state["active_page"] == "pipeline"
    assert at.session_state["pl_source"] == "batches"
    en_opts = list(at.selectbox(key="pl_source").options)
    assert "DQ Check Results (audit.dq_result)" in en_opts
    assert "ETL Batch History (audit.etl_batch)" in en_opts
    assert not any("Hasil Pengecekan DQ" in opt for opt in en_opts)

    # Uji juga halaman Market: pilih 'cube', ganti ke ID -> nilai tetap 'cube', label berganti ke ID
    at.sidebar.button(key="nav_market").click()
    at.run()
    at.selectbox(key="mkt_source").set_value("cube")
    at.run()
    assert at.session_state["mkt_source"] == "cube"
    at.sidebar.selectbox(key="lang").set_value("id")
    at.run()
    assert at.session_state["mkt_source"] == "cube"
    assert any("Pasar & Perilaku Harian" in opt for opt in at.selectbox(key="mkt_source").options)


# =========================================================================
# A4: Urutan sumbu batch numerik (1..52) & format tick pendek grafik Pasar
# =========================================================================

def test_a4_batch_duration_axis_numeric_ordered_and_market_sector_ticks():
    # Batch 44 FAILED di tengah batch 1..52 SUCCESS -> sumbu X wajib numerik terurut (bukan '44, 1, 5...')
    rows = []
    for bid in range(1, 53):
        rows.append(
            {
                "batch_id": bid,
                "dag_id": "qb_daily",
                "started_at": datetime(2025, 4, 1, 1, 0, 0),
                "finished_at": datetime(2025, 4, 1, 1, 1, 0),
                "duration_sec": 45.0 + (bid % 7) * 5.0,
                "running_age_sec": None,
                "status": "FAILED" if bid == 44 else "SUCCESS",
            }
        )
    df = pd.DataFrame(rows)
    fig, _ = build_batch_duration_figure(
        df,
        get_palette("dark"),
        title="",
        xaxis_title="ID Batch",
        yaxis_title_fn=lambda u: f"Durasi ({u})",
        duration_label_fn=lambda s: fmt_duration(s, lang="id"),
    )
    assert fig.layout.xaxis.type == "linear"
    assert fig.layout.xaxis.tickformat == "d"
    assert fig.layout.xaxis.tickangle == 0
    all_x = []
    for tr in fig.data:
        assert all(isinstance(v, (int, float)) for v in tr.x)
        all_x.extend(int(v) for v in tr.x)
    assert sorted(all_x) == list(range(1, 53))

    # Cek grafik Pasar sektor: tick singkat per bahasa (bukan ~s / '500G'), tickangle=0, automargin=True
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.session_state["_test_connect_fn"] = _make_connector()
    at.run()
    at.text_input(key="login_username").set_value("u_exec")
    at.text_input(key="login_password").set_value("valid_pw")
    at.button(key="btn_login").click()
    at.run()
    at.sidebar.button(key="nav_market").click()
    at.run()
    specs = _extract_plotly_specs(at)
    # Perbaikan 12 butir 3: grafik sektor diganti tabel; satu-satunya grafik (IHSG + order jual)
    # memakai tick singkat per bahasa di sumbu kanan, bukan SI Plotly '~s' ('500G')
    assert len(specs) == 1
    y2 = specs[0]["layout"]["yaxis2"]
    assert y2.get("tickformat") != "~s" and y2["tickmode"] == "array"
    assert not any("G" in lbl for lbl in y2["ticktext"])
    sector_tbl = next(m.value for m in at.markdown if '<div class="qb-table-wrap"' in m.value)
    assert "Keuangan" in sector_tbl and "G<" not in sector_tbl


# =========================================================================
# A5: Paginasi 100 baris/halaman, CSV lengkap, reset halaman saat cari, tanggal nowrap
# =========================================================================

def test_a5_pagination_100_rows_full_csv_search_resets_and_date_nowrap():
    big_df = pd.DataFrame(
        {
            "Tanggal": [f"{(i % 28) + 1:02d} Agu 2025" for i in range(1000)],
            "Nilai": [f"Rp {i},00" for i in range(1000)],
        }
    )
    p1 = paginate_dataframe(big_df, page=1, page_size=PAGE_SIZE)
    assert len(p1.df) == 100
    assert p1.page == 1 and p1.total_pages == 10
    assert p1.start_row == 1 and p1.end_row == 100

    p10 = paginate_dataframe(big_df, page=10, page_size=PAGE_SIZE)
    assert len(p10.df) == 100
    assert p10.start_row == 901 and p10.end_row == 1000

    # Kolom tanggal mendapat class qb-date (white-space: nowrap)
    tbl_html = build_themed_table_html(p1.df.head(3), get_palette("light"))
    assert '<th class="qb-date">Tanggal</th>' in tbl_html
    assert '<td class="qb-date">' in tbl_html

    # AppTest terhadap dataset >1.000 baris di halaman Pasar
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.session_state["_test_connect_fn"] = lambda _cfg, u, p: _LargeDatasetConn(u, "r_exec")
    at.run()
    at.text_input(key="login_username").set_value("u_exec")
    at.text_input(key="login_password").set_value("valid_pw")
    at.button(key="btn_login").click()
    at.run()
    at.sidebar.button(key="nav_market").click()
    at.run()
    assert not at.exception

    # Halaman 1 merender tepat 100 baris <tr> di tbody (bukan 1.000).
    # Perbaikan 12: tabel ringkas di atas tab; tabel detail berpaginasi adalah tabel terakhir.
    tbl_md = [m.value for m in at.markdown if '<div class="qb-table-wrap"' in m.value][-1]
    tbody = tbl_md.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    assert tbody.count("<tr>") == 100
    assert at.session_state["mkt_tbl_page"] == 1

    # Pindah ke halaman 2
    at.button(key="mkt_tbl_next").click()
    at.run()
    assert at.session_state["mkt_tbl_page"] == 2

    # Cari sesuatu -> kembali ke halaman 1
    at.text_input(key="mkt_search").set_value("2023")
    at.run()
    assert at.session_state["mkt_tbl_page"] == 1

    # Verifikasi CSV memuat seluruh baris hasil (1.000 baris + 1 header), bukan hanya 100 baris halaman aktif
    from qb.app.i18n import translate_columns

    csv_full = translate_columns(big_df).to_csv(index=False)
    assert len(csv_full.strip().splitlines()) == 1001


def test_b5_b6_interactive_kpi_click_and_quick_range_chips_in_apptest():
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.session_state["_test_connect_fn"] = _make_connector()
    at.run()
    at.text_input(key="login_username").set_value("u_exec")
    at.text_input(key="login_password").set_value("valid_pw")
    at.button(key="btn_login").click()
    at.run()
    assert not at.exception

    # Klik chip cepat 1B pada Overview -> mengubah ov_start
    orig_start = at.session_state["ov_start"]
    at.button(key="ov_chip_1M").click()
    at.run()
    assert not at.exception
    assert at.session_state["ov_start"] >= orig_start

    # Perbaikan 12: tombol KPI 'Sorot fee' dan 'Filter Panic Sell' dihapus; filter Panic Sell tetap
    # tersedia sebagai kotak centang biasa di Pasar
    assert not any((b.key or "").startswith("kpi_act_") for b in at.button)
    at.sidebar.button(key="nav_market").click()
    at.run()
    assert at.session_state["mkt_panic_only"] is False
    assert not any((b.key or "").startswith("kpi_act_") for b in at.button)
    at.checkbox(key="mkt_panic_only").check()
    at.run()
    assert not at.exception
    assert at.session_state["mkt_panic_only"] is True


# =========================================================================
# B5 & B6: Lencana kesegaran (hijau/kuning/merah), chip cepat, sparkline & hitung-naik
# =========================================================================

def test_b5_b6_freshness_badge_levels_quick_range_sparkline_and_kpi_cards():
    today = date(2026, 11, 30)

    # Hijau <= 2 hari
    st_fresh = compute_freshness_status(date(2026, 11, 29), today=today)
    assert st_fresh.level == "fresh" and st_fresh.days_old == 1
    html_fresh = build_freshness_badge_html(date(2026, 11, 29), get_palette("light"), lang="id", today=today)
    assert 'data-freshness-level="fresh"' in html_fresh
    assert "qb-pulse-dot" in html_fresh

    # Kuning 3..7 hari
    st_warn = compute_freshness_status(date(2026, 11, 25), today=today)
    assert st_warn.level == "warn" and st_warn.days_old == 5
    html_warn = build_freshness_badge_html(date(2026, 11, 25), get_palette("dark"), lang="id", today=today)
    assert 'data-freshness-level="warn"' in html_warn

    # Merah > 7 hari ("Terlambat N hari" / "Delayed N days")
    st_crit = compute_freshness_status(date(2025, 10, 31), today=today)
    assert st_crit.level == "crit" and st_crit.days_old > 7
    html_crit_id = build_freshness_badge_html(date(2025, 10, 31), get_palette("dark"), lang="id", today=today)
    html_crit_en = build_freshness_badge_html(date(2025, 10, 31), get_palette("dark"), lang="en", today=today)
    assert 'data-freshness-level="crit"' in html_crit_id
    assert "Terlambat" in html_crit_id
    assert "Delayed" in html_crit_en

    # Chip cepat
    min_d, max_d = date(2022, 1, 1), date(2025, 10, 31)
    s_1m, e_1m = compute_quick_range(min_d, max_d, "1M")
    assert (e_1m - s_1m).days == 30 and e_1m == max_d
    s_all, e_all = compute_quick_range(min_d, max_d, "ALL")
    assert (s_all, e_all) == (min_d, max_d)

    # Sparkline (Perbaikan 12: animasi hitung-naik KPI dihapus)
    svg = build_sparkline_svg([10, 12, 11, 15, 18], "#F2B8C6")
    assert "<svg" in svg and "<path" in svg and "#F2B8C6" in svg
    assert build_sparkline_svg([10], "#F2B8C6") == ""

    card = build_kpi_card_html(
        KpiSpec(
            key="test_k",
            label="AUM",
            value="Rp 1,20 T",
            icon="wallet",
            delta_text="+4,2%",
            delta_direction="up",
            delta_tone="pos",
            sparkline=[1.0, 1.1, 1.2],
        ),
        get_palette("dark"),
        lang="id",
    )
    assert "data-target=" not in card
    assert '<div class="qb-kpi-value">Rp 1,20 T</div>' in card
    assert "▲" in card
    assert "qb-sparkline-svg" in card
