"""Unit & AppTest untuk Perbaikan 7 (Tugas 1 s.d. Tugas 10)."""
from __future__ import annotations

import ast
import math
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import plotly.graph_objects as go
from streamlit.testing.v1 import AppTest

from qb.app.charts import apply_compact_numeric_axis, apply_monthly_axis_labels, compute_compact_ticks
from qb.app.data import (
    clamp_monthly_end_date,
    fetch_app_freshness,
    resolve_global_data_until,
)
from qb.app.i18n import fmt_compact, fmt_month_label, is_partial_month, value_label
from qb.app.theme import THEMES, build_theme_css, contrast_ratio, get_palette
from qb.app.ui import (
    KpiSpec,
    build_kpi_card_html,
    compute_period_delta,
    detect_active_preset,
)
from tests.test_app_data import _extract_plotly_specs, _make_connector

ROOT = Path(__file__).resolve().parents[1]


# =========================================================================
# Tugas 1: Ikon Material Symbols tidak ditimpa font body
# =========================================================================

def test_tugas1_material_icons_excluded_from_body_font_and_restored():
    for name, palette in THEMES.items():
        css = build_theme_css(palette)
        assert '.stApp span:not([data-testid="stIconMaterial"])' in css, f"{name}: span body tidak mengecualikan ikon"
        assert '[data-testid="stIconMaterial"]' in css
        assert 'font-family: "Material Symbols Rounded" !important;' in css
        assert 'font-feature-settings: "liga" !important;' in css
        # Pastikan tidak ada aturan polos ".stApp span," yang menimpa ikon
        assert ".stApp span," not in css


# =========================================================================
# Tugas 2: Selectbox & MultiSelect react-aria (Streamlit 1.67) bertema di 3 tema
# =========================================================================

def test_tugas2_selectbox_and_multiselect_react_aria_selectors_all_themes():
    required_selectors = (
        '[data-testid="stSelectbox"] .react-aria-ComboBox > div',
        '[data-testid="stMultiSelect"] .react-aria-ComboBox > div',
        '[data-testid="stSelectbox"] .react-aria-ComboBox button[aria-label="Open"]',
        '[data-testid="stMultiSelect"] .react-aria-ComboBox button[aria-label="Open"]',
        ".react-aria-Popover",
        ".react-aria-ListBox",
        ".react-aria-ListBoxItem",
    )
    for name, palette in THEMES.items():
        css = build_theme_css(palette)
        for sel in required_selectors:
            assert sel in css, f"{name}: selektor {sel} tidak ada di CSS"
        assert f"background-color: {palette.inputs.bg} !important;" in css
        assert f"background-color: {palette.inputs.icon_bg} !important;" in css
        assert f"background-color: {palette.inputs.popover_bg} !important;" in css


# =========================================================================
# Tugas 3: Aksen toggle/tag/chip aktif, ikon '?', dan kontras tombol primer >= 3:1
# =========================================================================

def test_tugas3_control_accents_active_chip_help_icon_and_primary_button_contrast():
    # Kontras tombol primer terhadap wadah (bg_card & bg_page) >= 3:1 dan teks >= 4.5:1 di 3 tema
    for name, p in THEMES.items():
        btn_vs_card = contrast_ratio(p.controls.download_bg, p.bg_card)
        btn_vs_page = contrast_ratio(p.controls.download_bg, p.bg_page)
        txt_vs_btn = contrast_ratio(p.controls.download_text, p.controls.download_bg)
        assert btn_vs_card >= 3.0, f"{name}: kontras tombol primer vs kartu {btn_vs_card:.2f} < 3.0"
        assert btn_vs_page >= 3.0, f"{name}: kontras tombol primer vs halaman {btn_vs_page:.2f} < 3.0"
        assert txt_vs_btn >= 4.5, f"{name}: kontras teks tombol primer {txt_vs_btn:.2f} < 4.5"

        css = build_theme_css(p)
        # Toggle & Checkbox Streamlit 1.67 (input[role="switch"] + react-aria)
        assert 'label:has(input[role="switch"])' in css
        assert 'label:has(input[role="switch"]:checked)' in css
        assert "react-aria-CheckboxButton" in css
        # Tag multiselect membungkus & tidak memotong label
        assert '[data-testid="stMultiSelect"] [data-tag]' in css
        assert "flex-wrap: wrap !important;" in css
        assert "text-overflow: ellipsis" not in css
        # Ikon bantuan '?' memakai stroke = text_muted & fill: none
        assert '[data-testid="stTooltipHoverTarget"] svg' in css
        assert f"stroke: {p.text_muted} !important;" in css

    # Chip 'Semua/All' selalu aktif ketika rentang mencakup seluruh data
    min_d, max_d = date(2021, 1, 1), date(2026, 11, 9)
    assert detect_active_preset(min_d, max_d, min_d, max_d) == "ALL"
    assert detect_active_preset(date(2026, 10, 10), max_d, min_d, max_d) == "1M"
    assert detect_active_preset(date(2025, 1, 1), date(2025, 6, 1), min_d, max_d) is None


# =========================================================================
# Tugas 4: Tidak ada help= pada tombol navigasi & tooltip bertema
# =========================================================================

def test_tugas4_nav_buttons_have_no_help_tooltip_and_tooltips_are_themed():
    src = (ROOT / "app/streamlit_app.py").read_text()
    tree = ast.parse(src)
    found_nav_btn = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "button":
            kw = {k.arg: k.value for k in node.keywords if k.arg}
            key_node = kw.get("key")
            if isinstance(key_node, ast.JoinedStr) and any(
                isinstance(v, ast.Constant) and "nav_" in str(v.value) for v in key_node.values
            ):
                found_nav_btn = True
                assert "help" not in kw, "Tombol navigasi sidebar tidak boleh memakai help= (tooltip menutupi menu)"
    assert found_nav_btn

    for name, p in THEMES.items():
        css = build_theme_css(p)
        assert '[data-testid="stTooltipContent"]' in css
        assert ".stTooltipContent" in css


# =========================================================================
# Tugas 5: sql/dw/72_app_freshness.sql, clamp bulan parsial, dan fallback aman
# =========================================================================

class _FreshnessMockConn:
    def __init__(self, view_row=None, raise_on_view=False, etl_date=None):
        self.view_row = view_row
        self.raise_on_view = raise_on_view
        self.etl_date = etl_date
        self.autocommit = True
        self._rows = []
        self._cols = []

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    @property
    def description(self):
        return [SimpleNamespace(name=c) for c in self._cols]

    def execute(self, sql, params=None):
        if "mart.app_freshness" in sql:
            if self.raise_on_view:
                raise RuntimeError("relation mart.app_freshness does not exist")
            self._cols = ["last_success_at", "data_until"]
            self._rows = [self.view_row] if self.view_row else []
        elif "audit.etl_batch" in sql:
            self._cols = ["d"]
            self._rows = [(self.etl_date,)] if self.etl_date else []
        else:
            self._cols = ["d"]
            self._rows = []

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


def test_tugas5_freshness_sql_clamping_partial_month_and_fallback_without_view():
    sql_path = ROOT / "sql/dw/72_app_freshness.sql"
    assert sql_path.exists()
    sql_text = sql_path.read_text()
    assert "CREATE OR REPLACE VIEW mart.app_freshness" in sql_text
    assert "audit.etl_batch" in sql_text
    assert "status = 'SUCCESS'" in sql_text
    assert "last_success_at" in sql_text
    assert "data_until" in sql_text
    for role in ("r_exec", "r_ops", "r_finance", "r_marketing", "r_risk", "r_compliance"):
        assert role in sql_text
    assert "GRANT SELECT ON audit" not in sql_text

    # Kunci akhir bulan parsial (30 Nov) dijepit ke data_until (9 Nov), tidak pernah 30 Nov palsu
    assert clamp_monthly_end_date(date(2026, 11, 30), date(2026, 11, 9)) == date(2026, 11, 9)
    assert clamp_monthly_end_date(date(2026, 9, 30), date(2026, 11, 9)) == date(2026, 9, 30)

    # Label bulan berjalan parsial
    assert is_partial_month("2026-11", date(2026, 11, 9)) is True
    assert is_partial_month(20261130, date(2026, 11, 9)) is True
    assert is_partial_month("2026-10", date(2026, 11, 9)) is False
    assert fmt_month_label("2026-11", data_until=date(2026, 11, 9), lang="id") == "Nov 2026 (berjalan)"
    assert fmt_month_label("2026-11", data_until=date(2026, 11, 9), lang="en") == "Nov 2026 (ongoing)"
    assert fmt_month_label("2026-10", data_until=date(2026, 11, 9), lang="id") == "Okt 2026"

    # Dengan view mart.app_freshness
    conn_ok = _FreshnessMockConn(view_row=(datetime(2026, 11, 9, 16, 44), date(2026, 11, 9)))
    fresh = fetch_app_freshness(conn_ok)
    assert fresh is not None and fresh["data_until"] == date(2026, 11, 9)
    assert resolve_global_data_until(conn_ok, ["r_finance"], fallback_date=date(2026, 11, 30)) == date(2026, 11, 9)

    # Fallback tanpa view -> tidak melempar exception
    conn_missing = _FreshnessMockConn(raise_on_view=True, etl_date=date(2026, 11, 9))
    assert fetch_app_freshness(conn_missing) is None
    assert resolve_global_data_until(conn_missing, ["r_ops"], fallback_date=date(2026, 11, 6)) == date(2026, 11, 9)
    assert resolve_global_data_until(conn_missing, ["r_finance"], fallback_date=date(2026, 10, 31)) == date(2026, 10, 31)


# =========================================================================
# Tugas 6: Delta periode lengkap (lewati bulan parsial) dan label pp
# =========================================================================

def test_tugas6_period_delta_skips_partial_month_and_uses_percentage_points():
    # Data sintetis: Sep=1000, Okt=1100, Nov (parsial 9 hari)=240 -> bukan -78,2%, melainkan +10,0% (Okt vs Sep 2026)
    periods = ["2026-09", "2026-10", "2026-11"]
    vals = [1000.0, 1100.0, 240.0]
    d_id = compute_period_delta(periods, vals, data_until=date(2026, 11, 9), lang="id")
    assert d_id.text == "+10,0%"
    assert d_id.direction == "up"
    assert d_id.tone == "pos"
    assert d_id.period_label == "Okt vs Sep 2026"

    # Bila Nov sudah lengkap (30 Nov) -> bandingkan Nov vs Okt 2026
    d_full_id = compute_period_delta(periods, [1000.0, 1100.0, 1210.0], data_until=date(2026, 11, 30), lang="id")
    d_full_en = compute_period_delta(periods, [1000.0, 1100.0, 1210.0], data_until=date(2026, 11, 30), lang="en")
    assert d_full_id.text == "+10,0%" and d_full_id.period_label == "Nov vs Okt 2026"
    assert d_full_en.text == "+10.0%" and d_full_en.period_label == "Nov vs Oct 2026"

    # KPI persen memakai poin persentase (pp), bukan persen relatif
    d_pp_id = compute_period_delta(
        ["2026-09", "2026-10", "2026-11"],
        [0.859, 0.852, 0.800],
        data_until=date(2026, 11, 9),
        lang="id",
        is_percentage=True,
    )
    d_pp_en = compute_period_delta(
        ["2026-09", "2026-10", "2026-11"],
        [0.859, 0.852, 0.800],
        data_until=date(2026, 11, 9),
        lang="en",
        is_percentage=True,
    )
    assert d_pp_id.text == "-0,7 pp" and d_pp_id.direction == "down" and d_pp_id.tone == "neg"
    assert d_pp_en.text == "-0.7 pp" and d_pp_en.direction == "down" and d_pp_en.tone == "neg"


# =========================================================================
# Tugas 7: Kartu KPI seragam, subteks terpisah, sparkline terkungkung, chip nowrap
# =========================================================================

def test_tugas7_kpi_grid_corner_popover_subtext_sparkline_and_chip_nowrap():
    css = build_theme_css(get_palette("dark"))
    assert "grid-template-columns: repeat(4, minmax(0, 1fr))" in css
    assert "@media (max-width: 1100px)" in css
    assert "grid-template-columns: repeat(2, minmax(0, 1fr))" in css
    assert '[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"]' in css
    assert '[class*="st-key-qb_chips_"] button' in css
    assert "white-space: nowrap !important;" in css
    assert ".qb-sparkline-wrap" in css
    assert "overflow: hidden;" in css

    # Subteks Overrides dirender pada .qb-kpi-subtext, terpisah dari .qb-kpi-foot & sparkline
    card_html = build_kpi_card_html(
        KpiSpec(
            key="comp_mismatch",
            label="Order Tidak Sesuai",
            value="61.705",
            icon="alert",
            subtitle_text="Override: 61.705",
            delta_text="-2,1%",
            delta_direction="down",
            delta_tone="pos",
            delta_period="vs Sep 2026",
            sparkline=[100, 95, 93],
        ),
        get_palette("dark"),
        lang="id",
    )
    assert '<div class="qb-kpi-subtext">Override: 61.705</div>' in card_html
    assert "qb-kpi-delta-period" in card_html and "vs Sep 2026" in card_html
    assert "qb-sparkline-wrap" in card_html


# =========================================================================
# Tugas 8: Format angka per bahasa, warna seri terpisah, grafik Ringkasan & Kepatuhan, tabel IDR bulat
# =========================================================================

def _rgb_to_lab(hex_c: str) -> tuple[float, float, float]:
    h = hex_c.lstrip("#")
    r, g, b = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    x = (lin[0] * 0.4124 + lin[1] * 0.3576 + lin[2] * 0.1805) / 0.95047
    y = (lin[0] * 0.2126 + lin[1] * 0.7152 + lin[2] * 0.0722) / 1.00000
    z = (lin[0] * 0.0193 + lin[1] * 0.1192 + lin[2] * 0.9505) / 1.08883
    f = lambda v: v ** (1 / 3) if v > 0.008856 else 7.787 * v + 16 / 116
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def _delta_e(c1: str, c2: str) -> float:
    l1, a1, b1 = _rgb_to_lab(c1)
    l2, a2, b2 = _rgb_to_lab(c2)
    return math.sqrt((l1 - l2) ** 2 + (a1 - a2) ** 2 + (b1 - b2) ** 2)


def test_tugas8_compact_format_color_distance_dual_axis_and_integer_idr_tables():
    # Format angka singkat ID (rb/jt/M/T) & EN (K/M/B/T) tanpa 'G' SI Plotly
    assert fmt_compact(200_000_000_000, lang="id") == "200 M"
    assert fmt_compact(500_000, lang="id") == "500 rb"
    assert fmt_compact(1_500_000, lang="id") == "1,5 jt"
    assert fmt_compact(2_400_000_000_000, lang="id") == "2,4 T"
    assert fmt_compact(200_000_000_000, lang="en") == "200B"
    assert fmt_compact(1_500_000, lang="en") == "1.5M"
    assert fmt_compact(25_000, lang="en") == "25K"
    assert fmt_compact(2_400_000_000_000, lang="en") == "2.4T"

    # Pastikan tidak ada '~s' di seluruh view
    for p in (ROOT / "app/views").glob("*.py"):
        assert '"~s"' not in p.read_text(), f"Format SI '~s' masih ditemukan di {p.name}"

    # Jarak warna antar 3 seri utama jelas berbeda (Delta-E >= 35) di semua tema
    for name, pal in THEMES.items():
        top3 = pal.chart_sequence[:3]
        for i in range(3):
            for j in range(i + 1, 3):
                de = _delta_e(top3[i], top3[j])
                assert de >= 35.0, f"{name}: seri {top3[i]} vs {top3[j]} terlalu mirip (Delta-E={de:.1f})"

    # Legenda aturan alert memakai nama berlabel, bukan kode mentah
    assert value_label("alert_rule_short", "STRUCTURING", "id") == "Structuring"
    assert value_label("alert_rule_short", "PASS_THROUGH", "id") == "Pass-through"
    assert value_label("alert_rule_short", "REPEATED_MISMATCH", "en") == "Repeated mismatch"

    # AppTest u_ops: Ringkasan (grafik harian) langsung menampilkan 2 trace (batang nilai + garis order) & sumbu kanan mulai dari 0
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.session_state["_test_connect_fn"] = _make_connector()
    at.run()
    at.text_input(key="login_username").set_value("u_ops")
    at.text_input(key="login_password").set_value("valid_pw")
    at.button(key="btn_login").click()
    at.run()
    assert not at.exception
    specs = _extract_plotly_specs(at)
    main_chart = specs[0]
    assert len(main_chart["data"]) == 2
    assert main_chart["layout"]["yaxis"]["title"]["text"] == "Nilai order terpenuhi (IDR)"
    assert main_chart["layout"]["yaxis2"]["title"]["text"] == "Jumlah order"
    assert main_chart["layout"]["yaxis2"]["range"][0] >= 0
    # Perbaikan 12: satu grafik per varian; tombol 'Sorot order' dihapus
    assert len(specs) == 1
    assert not any((b.key or "").startswith("kpi_act_") for b in at.button)

    # Tabel IDR tanpa desimal (tidak ada 'Rp ...,00'); tabel detail = tabel terakhir
    import re

    tbl_md = [m.value for m in at.markdown if '<div class="qb-table-wrap"' in m.value][-1]
    assert "Rp " in tbl_md
    assert re.search(r"Rp\s[\d.,]+,\d{2}</td>", tbl_md) is None


# =========================================================================
# Tugas 9: toolbarMode minimal & gulir ke atas saat pindah halaman
# =========================================================================

def test_tugas9_config_toolbar_minimal_and_scroll_reset():
    cfg = (ROOT / ".streamlit/config.toml").read_text()
    assert "[client]" in cfg
    assert 'toolbarMode = "minimal"' in cfg

    app_src = (ROOT / "app/streamlit_app.py").read_text()
    assert "_last_rendered_page" in app_src
    assert "build_scroll_top_html" in app_src


# =========================================================================
# Tugas 10: Meteor lebih tebal/banyak, glow, dan skrip pointer interaktif
# =========================================================================
