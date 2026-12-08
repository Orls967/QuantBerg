"""Tes Perbaikan 9 (butir 1-9) — hanya data sintetis/mock, tidak menyentuh DW sungguhan."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import plotly.graph_objects as go
from streamlit.testing.v1 import AppTest

from qb.app.data import fetch_brokerage_detail, fetch_trade_cube_instrument_detail
from qb.app.i18n import t
from qb.app.theme import (
    PLOTLY_CONFIG,
    THEMES,
    build_control_css,
    build_input_css,
    style_figure,
)
from qb.app.ui import (
    chart_selection_value,
    clear_chart_filter_state,
    compute_period_delta,
    month_filter_window,
    resolve_chart_filter,
)
from tests.test_app_data import _make_connector

ROOT = Path(__file__).resolve().parents[1]
VIEWS = sorted((ROOT / "app" / "views").glob("*.py"))


def _login(user: str) -> AppTest:
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=30)
    at.session_state["_test_connect_fn"] = _make_connector()
    at.run()
    at.text_input(key="login_username").set_value(user)
    at.text_input(key="login_password").set_value("valid_pw")
    at.button[0].click()
    at.run()
    assert not at.exception
    return at


def _plotly_specs(at: AppTest) -> list[dict]:
    out = []
    for el in at.get("plotly_chart"):
        spec = json.loads(el.proto.spec)
        spec["_config"] = json.loads(el.proto.config or "{}")
        spec["_id"] = el.proto.id
        out.append(spec)
    return out


# ---------------------------------------------------------------------------
# Butir 1: klik grafik memfilter tabel, chip bisa dibatalkan
# ---------------------------------------------------------------------------

def _event(*customdata):
    return {"selection": {"points": [{"customdata": list(customdata)}], "point_indices": [0], "box": [], "lasso": []}}


def test_fix9_b1_resolve_chart_filter_only_reacts_to_selection_changes():
    # seleksi baru memasang filter
    assert resolve_chart_filter("FIN", None, None) == ("FIN", "FIN", True)
    # seleksi sama (state widget lama) tidak memasang ulang filter yang sudah dibatalkan chip
    assert resolve_chart_filter("FIN", "FIN", None) == (None, "FIN", False)
    # klik batang lain mengganti filter
    assert resolve_chart_filter("ENE", "FIN", "FIN") == ("ENE", "ENE", True)
    # klik ulang/klik kosong (seleksi hilang) membatalkan filter
    assert resolve_chart_filter(None, "ENE", "ENE") == (None, None, True)


def test_fix9_b1_chart_selection_value_and_clear_state():
    assert chart_selection_value(_event("FIN", "Rp 5 M")) == "FIN"
    assert chart_selection_value(_event("FIN", "Rp 5 M"), index=1) == "Rp 5 M"
    assert chart_selection_value({"selection": {"points": []}}) is None
    assert chart_selection_value(None) is None
    state = {"f": "FIN", "f__seen": "FIN"}
    clear_chart_filter_state(state, "f")
    assert state == {"f": None, "f__seen": None, "f__ver": 1}
    clear_chart_filter_state(state, "f")
    assert state["f__ver"] == 2


def test_fix9_b1_month_filter_window_clips_to_period():
    assert month_filter_window("2026-10", date(2026, 1, 1), date(2026, 11, 10)) == (date(2026, 10, 1), date(2026, 10, 31))
    assert month_filter_window("2026-11", date(2026, 1, 1), date(2026, 11, 10)) == (date(2026, 11, 1), date(2026, 11, 10))
    assert month_filter_window("2025-12", date(2026, 1, 1), date(2026, 11, 10)) is None
    assert month_filter_window("FIN", date(2026, 1, 1), date(2026, 11, 10)) is None
    assert month_filter_window(None, date(2026, 1, 1), date(2026, 11, 10)) is None


def _chip_script():
    import streamlit as st

    from qb.app.ui import chart_widget_key, render_active_filter_chip, sync_chart_filter

    # Simulasi state widget Plotly: seleksi tersimpan per KUNCI widget
    events = st.session_state.setdefault("_events_by_key", {})
    key = chart_widget_key("demo_chart", "demo_filter")
    sync_chart_filter(events.get(key), "demo_filter", allowed=["FIN", "ENE"])
    st.write(f"KEY={key}")
    render_active_filter_chip(st.session_state.get("demo_filter"), "demo_filter", "demo_chip", lang="id")


def test_fix9_b1_chip_cancels_filter_even_though_widget_kept_old_selection():
    at = AppTest.from_function(_chip_script)
    at.run()
    assert not at.button
    # Pengguna mengklik batang 'FIN' pada grafik berkunci demo_chart__v0
    at.session_state["_events_by_key"] = {"demo_chart__v0": _event("FIN")}
    at.run()
    assert at.session_state["demo_filter"] == "FIN"
    assert at.button(key="demo_chip").label == t("common.filter_chip", lang="id", val="FIN")
    # Klik chip ✕: filter batal, kunci grafik naik versi -> seleksi lama tidak memasang ulang filter
    at.button(key="demo_chip").click()
    at.run()
    assert at.session_state["demo_filter"] is None
    assert not [b for b in at.button if b.key == "demo_chip"]
    at.run()
    assert at.session_state["demo_filter"] is None
    assert any("KEY=demo_chart__v1" in m.value for m in at.markdown)
    # Nilai di luar daftar yang diizinkan diabaikan
    at.session_state["_events_by_key"] = {"demo_chart__v1": _event("XXX")}
    at.run()
    assert at.session_state["demo_filter"] is None


class _RecordingConn:
    def __init__(self):
        self.sql = ""
        self.params: dict = {}
        self.description = None

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.sql, self.params = sql, dict(params or {})

    def fetchall(self):
        return []


def test_fix9_b1_exact_sector_and_channel_filters_reach_sql():
    conn = _RecordingConn()
    fetch_trade_cube_instrument_detail(conn, ["r_exec"], date(2026, 1, 1), date(2026, 10, 31), sector="FINANCE")
    assert "sector = %(sector)s" in conn.sql and conn.params["sector"] == "FINANCE"
    fetch_trade_cube_instrument_detail(conn, ["r_exec"], date(2026, 1, 1), date(2026, 10, 31))
    assert conn.params["sector"] is None

    fetch_brokerage_detail(conn, ["r_ops"], date(2026, 1, 1), date(2026, 10, 31), channel_group="MOBILE")
    assert "channel_group = %(channel_group)s" in conn.sql and conn.params["channel_group"] == "MOBILE"


def test_fix9_b1_every_clickable_chart_is_versioned_synced_and_hinted():
    for path in VIEWS:
        src = path.read_text(encoding="utf-8")
        assert "extract_plotly_point(" not in src, path.name
        assert 'on_select="rerun"' not in src, f"{path.name}: pakai PLOTLY_CLICK_SELECTION + sync_chart_filter"
        n_click = src.count("**PLOTLY_CLICK_SELECTION")
        assert src.count("key=chart_widget_key(") == n_click, path.name
        assert src.count("sync_chart_filter(") == n_click, path.name
        assert src.count('t("common.chart_click_hint"') >= n_click, path.name
    names = {p.name: p.read_text(encoding="utf-8").count("**PLOTLY_CLICK_SELECTION") for p in VIEWS}
    # Perbaikan 12: grafik pendamping (sektor, kanal/bulan) dihapus; filter klik tetap pada grafik
    # alert Kepatuhan yang dipertahankan
    assert names["compliance.py"] == 1


# ---------------------------------------------------------------------------
# Butir 2 + 3 + 5: AUM & fee sejak awal, grafik dual-axis 1/2 lebar, toolbar hover
# ---------------------------------------------------------------------------

def test_fix9_b2_b3_b5_exec_overview_charts():
    at = _login("u_exec")
    specs = _plotly_specs(at)
    main = next(s for s in specs if any(tr.get("name") == t("overview.series_aum", lang="id") for tr in s["data"]))
    names = {tr.get("name"): tr for tr in main["data"]}
    # Butir 2: AUM (sumbu kiri) + fee (sumbu kanan) tampil tanpa menekan 'Sorot fee'
    assert t("overview.series_fee", lang="id") in names
    assert names[t("overview.series_fee", lang="id")].get("yaxis") == "y2"
    assert main["layout"]["yaxis2"]["side"] == "right"
    # Perbaikan 12: tombol 'Sorot fee' dihapus; fee tampil langsung. Hanya satu grafik di varian eksekutif.
    assert len(specs) == 1
    assert not any((b.key or "").startswith("kpi_act_") for b in at.button)
    # Legenda di atas, judul sumbu kanan dengan automargin
    assert main["layout"]["legend"]["y"] > 1 and main["layout"]["legend"]["yanchor"] == "bottom"
    assert main["layout"]["yaxis2"]["automargin"] is True
    assert main["layout"]["margin"]["r"] >= 70

    # Butir 5: semua grafik memakai toolbar hover tanpa tombol zoom/pan, margin atas cukup
    for s in specs:
        assert s["_config"].get("displayModeBar") == "hover"
        assert "zoom2d" in s["_config"].get("modeBarButtonsToRemove", [])
        assert s["layout"]["margin"]["t"] >= 30


def test_fix9_b2_chart_titles_match_content():
    for lang in ("id", "en"):
        assert "Arus Kas" not in t("overview.chart_exec_customers", lang=lang)
        assert "Cash" not in t("overview.chart_exec_customers", lang=lang)
        assert "Kelas Aset" not in t("overview.chart_brok_status", lang=lang)
        assert "Asset Class" not in t("overview.chart_brok_status", lang=lang)
        assert "Nasabah Baru" not in t("fee.chart_promo_uplift", lang=lang)
        assert "New Customers" not in t("fee.chart_promo_uplift", lang=lang)


def test_fix9_b5_plotly_config_everywhere_and_top_margin():
    assert PLOTLY_CONFIG["displayModeBar"] == "hover"
    assert PLOTLY_CONFIG["displaylogo"] is False
    for path in VIEWS:
        src = path.read_text(encoding="utf-8")
        assert src.count("st.plotly_chart(") == src.count("config=PLOTLY_CONFIG"), path.name
    fig = go.Figure([go.Bar(name="a", x=[1], y=[1]), go.Bar(name="b", x=[1], y=[2])])
    style_figure(fig, THEMES["light"], legend_position="top")
    assert fig.layout.margin.t >= 60
    assert 1.0 < fig.layout.legend.y < 1.12
    single = go.Figure([go.Bar(x=[1], y=[1])])
    style_figure(single, THEMES["light"])
    assert single.layout.margin.t >= 30


# ---------------------------------------------------------------------------
# Butir 4: tag multiselect terbaca + label bahasa
# ---------------------------------------------------------------------------

def _rel_lum(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_rel_lum(a), _rel_lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_fix9_b4_tag_contrast_and_css_override():
    for name, pal in THEMES.items():
        assert _contrast(pal.inputs.tag_text, pal.inputs.tag_bg) >= 4.5, name
        css = build_input_css(pal)
        # DOM 1.67: span[data-tag] di dalam .react-aria-ComboBox mewarisi -webkit-text-fill-color terang
        block = css[css.index('[data-testid="stMultiSelect"] .react-aria-ComboBox [data-tag],'):]
        block = block[: block.index("}")]
        assert f"-webkit-text-fill-color: {pal.inputs.tag_text} !important" in block
        assert '[data-testid="stMultiSelect"] .react-aria-ComboBox [data-tag] button svg' in css


def test_fix9_b4_alert_rule_tags_use_language_labels_with_code_values():
    at = _login("u_compliance")
    at.sidebar.button(key="nav_compliance").click()
    at.run()
    assert not at.exception
    ms = at.multiselect(key="comp_rules")
    assert set(ms.value) == {"STRUCTURING", "PASS_THROUGH", "REPEATED_MISMATCH"}
    assert set(ms.options) == {"Structuring", "Pass-through", "Repeated mismatch"}


# ---------------------------------------------------------------------------
# Butir 7: delta netral bila salah satu periode = 0
# ---------------------------------------------------------------------------

def test_fix9_b7_zero_period_delta_is_neutral_text():
    periods = ["2026-09", "2026-10"]
    until = date(2026, 11, 10)
    d = compute_period_delta(periods, [12, 0], data_until=until, lang="id", invert_good=True)
    assert d.text == "tidak ada di Okt" and d.direction == "neutral" and d.tone == "neutral"
    assert "%" not in d.text
    d_en = compute_period_delta(periods, [12, 0], data_until=until, lang="en")
    assert d_en.text == "none in Oct"
    d_new = compute_period_delta(periods, [0, 7], data_until=until, lang="id")
    assert d_new.text == "baru di Okt" and d_new.direction == "neutral"
    assert compute_period_delta(periods, [0, 7], data_until=until, lang="en").text == "new in Oct"
    # Kasus biasa tetap persen
    assert compute_period_delta(periods, [10, 12], data_until=until, lang="id").text == "+20,0%"
    # KPI persen (pp) tidak terpengaruh
    assert compute_period_delta(periods, [0.0, 0.05], data_until=until, lang="id", is_percentage=True).text == "+5,0 pp"


# ---------------------------------------------------------------------------
# Butir 8: tanpa bingkai fokus pada kontainer non-interaktif
# ---------------------------------------------------------------------------

def test_fix9_b8_no_focus_outline_on_containers_but_controls_keep_it():
    css = build_control_css(THEMES["light"])
    idx = css.index('[data-testid="stMain"]:focus-visible')
    block = css[idx: css.index("}", idx)]
    assert "outline: none !important" in block
    assert "main:focus-visible" in css
    ctrl_idx = css.index("input:focus-visible,")
    ctrl_block = css[ctrl_idx: css.index("}", ctrl_idx)]
    assert "outline: 2px solid" in ctrl_block
    # Kontainer di-reset SETELAH aturan kontrol agar menang pada spesifisitas yang sama
    assert idx > ctrl_idx


# ---------------------------------------------------------------------------
# Butir 9: label AUM membedakan AUM total vs 10 instrumen teratas
# ---------------------------------------------------------------------------

def test_fix9_b9_aum_labels_and_definitions_are_distinct():
    for lang in ("id", "en"):
        ov_lbl, pf_lbl = t("overview.kpi_aum", lang=lang), t("portfolio.kpi_total_aum", lang=lang)
        assert ov_lbl != pf_lbl
        assert "10" in pf_lbl and "10" not in ov_lbl
        ov_def, pf_def = t("kpi_def.ov_aum", lang=lang), t("kpi_def.pf_total_aum", lang=lang)
        assert "executive_monthly" in ov_def and "risk_concentration" in pf_def
        assert "10" in pf_def
    assert "reksa dana" in t("kpi_def.ov_aum", lang="id") and "kas" in t("kpi_def.ov_aum", lang="id").lower()
    assert "mutual fund" in t("kpi_def.ov_aum", lang="en")


def test_fix9_b9_about_tab_lists_new_aum_definitions():
    at = _login("u_exec")
    about = " ".join(m.value for m in at.markdown if "qb-about-card" in m.value)
    assert t("overview.kpi_aum", lang="id") in about
    assert "executive_monthly" in about


def test_fix9_data_module_still_free_of_streamlit():
    src = (ROOT / "qb/app/data.py").read_text(encoding="utf-8")
    assert "import streamlit" not in src and "from streamlit" not in src
