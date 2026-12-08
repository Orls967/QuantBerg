"""Tes Perbaikan 10 (butir 1-11) — hanya data sintetis/mock, tidak menyentuh DW sungguhan."""
from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from qb.app.i18n import t, value_label
from qb.app.theme import (
    THEME_COOKIE_NAME,
    THEMES,
    build_control_css,
    build_early_theme_bg_css,
    build_theme_cookie_script,
    build_theme_css,
    contrast_ratio,
)
from qb.app.ui import chart_filter_toast_message

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Butir 1: Tombol "Masuk" (primaryFormSubmit) mengikuti aksen tema
# ---------------------------------------------------------------------------

def test_fix10_b1_primary_form_submit_button_themed_all_palettes():
    for name, pal in THEMES.items():
        css = build_control_css(pal)
        full_css = build_theme_css(pal)
        sel = 'button[data-testid="stBaseButton-primaryFormSubmit"]'
        assert sel in css, name
        assert f"{sel} *" in css, name
        assert f"{sel}:hover" in css, name
        assert f"{sel}:focus-visible" in css, name
        assert f"{sel}:disabled" in css, name

        idx = css.index(sel)
        block = css[idx : css.index("}", idx)]
        assert f"background-color: {pal.accent_primary} !important;" in block, name
        assert f"color: {pal.accent_on_primary} !important;" in block, name
        assert f"background-color: {pal.accent_primary} !important;" in full_css

        assert contrast_ratio(pal.accent_on_primary, pal.accent_primary) >= 4.5, name
        assert contrast_ratio(pal.accent_on_primary, pal.controls.download_hover_bg) >= 4.5, name

    # Perbaikan 12: Burgundy dihapus; hanya Light (bawaan) dan Dark
    assert set(THEMES) == {"light", "dark"}


# ---------------------------------------------------------------------------
# Butir 2: Sembunyikan "Press Enter to submit form" ([data-testid="InputInstructions"])
# ---------------------------------------------------------------------------

def test_fix10_b2_input_instructions_hidden_in_all_themes():
    for name, pal in THEMES.items():
        css = build_theme_css(pal)
        idx = css.index('[data-testid="InputInstructions"]')
        block = css[idx : css.index("}", idx)]
        assert "display: none !important;" in block, name


# ---------------------------------------------------------------------------
# Butir 3: Spasi sidebar bebas tumpang tindih (netralisir margin-bottom negatif Streamlit)
# ---------------------------------------------------------------------------

def test_fix10_b3_sidebar_resets_negative_markdown_margin_and_sets_spacing():
    for name, pal in THEMES.items():
        css = build_theme_css(pal)
        assert '[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],' in css, name
        assert '[data-testid="stSidebar"] [data-testid="stCaptionContainer"]' in css, name
        assert '[data-testid="stSidebar"] [data-testid="stMarkdownContainer"]:has(> hr)' in css, name
        md_idx = css.index('[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],')
        md_block = css[md_idx : css.index("}", md_idx)]
        assert "margin-bottom: 0 !important;" in md_block, name
        idx = css.index('[data-testid="stSidebar"] [data-testid="stVerticalBlock"]')
        block = css[idx : css.index("}", idx)]
        assert "gap: 0.5rem !important;" in block, name


# ---------------------------------------------------------------------------
# Butir 4: CSS latar awal disuntik pertama & tema dibaca dari cookie/query param
# ---------------------------------------------------------------------------

def test_fix10_b4_early_theme_bg_css_and_cookie_restore(monkeypatch):
    for name, pal in THEMES.items():
        early = build_early_theme_bg_css(pal)
        assert "@import" not in early
        assert ".stApp" in early and "body" in early
        assert '[data-testid="stSidebar"]' in early
        assert '[data-testid="stHeader"]' in early
        assert f"background-color: {pal.bg_page} !important;" in early
        assert f"background-color: {pal.bg_card} !important;" in early

    js = build_theme_cookie_script("dark")
    assert f"{THEME_COOKIE_NAME}=dark" in js and "SameSite=Strict" in js
    # Perbaikan 12: nilai lama 'burgundy' jatuh ke Light
    assert f"{THEME_COOKIE_NAME}=light" in build_theme_cookie_script("burgundy")
    # Nilai tak valid kembali ke default 'light'
    assert f"{THEME_COOKIE_NAME}=light" in build_theme_cookie_script('bad";alert(1)')

    # Urutan di streamlit_app.py: apply_early_theme_bg sebelum get_valid_session dan apply_theme
    app_src = (ROOT / "app/streamlit_app.py").read_text(encoding="utf-8")
    main_body = app_src[app_src.index("def main()") :]
    assert main_body.index("apply_early_theme_bg(") < main_body.index("apply_theme(")
    assert main_body.index("apply_early_theme_bg(") < main_body.index("get_valid_session(")
    assert main_body.index("_init_preferences()") < main_body.index("st.set_page_config(")

    # Refresh halaman login dengan cookie qb_theme=dark langsung memakai Dark
    import streamlit as st

    class _Ctx:
        cookies = {THEME_COOKIE_NAME: "dark"}

    monkeypatch.setattr(st, "context", _Ctx())
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.run()
    assert not at.exception
    assert at.session_state["theme"] == "dark"
    assert any('id="qb-early-theme-bg"' in m.value and "#0E1117" in m.value for m in at.markdown)


# ---------------------------------------------------------------------------
# Butir 5: Notifikasi toast saat filter grafik diterapkan (sekali saat berubah)
# ---------------------------------------------------------------------------

def _toast_chart_script():
    import streamlit as st

    from qb.app.i18n import value_label
    from qb.app.ui import chart_widget_key, render_active_filter_chip, sync_chart_filter

    events = st.session_state.setdefault("_events_by_key", {})
    key = chart_widget_key("demo_mkt", "demo_sec")
    sync_chart_filter(
        events.get(key),
        "demo_sec",
        allowed=["Keuangan", "Energi"],
        label_fn=lambda code: value_label("sector", code, "id"),
        lang="id",
        notify=True,
    )
    render_active_filter_chip(st.session_state.get("demo_sec"), "demo_sec", "demo_sec_chip", lang="id")


def test_fix10_b5_chart_filter_toast_only_on_change_unit_and_apptest():
    # Unit test fungsi pembanding
    assert chart_filter_toast_message(None, None, lang="id") is None
    assert chart_filter_toast_message("Keuangan", "Keuangan", lang="id") is None
    assert (
        chart_filter_toast_message(
            None, "REPEATED_MISMATCH", label_fn=lambda c: value_label("alert_rule_short", c, "id"), lang="id"
        )
        == t("toast.filter_applied", lang="id", label="Repeated mismatch")
    )
    assert (
        chart_filter_toast_message(
            "Keuangan", "Energi", label_fn=lambda c: value_label("sector", c, "en"), lang="en"
        )
        == t("toast.filter_applied", lang="en", label="Energy")
    )
    assert chart_filter_toast_message("Keuangan", None, lang="id") == t("toast.filter_cleared", lang="id")

    # Pastikan seluruh view dengan grafik klik mengaktifkan notify=True
    for name in ("market.py", "compliance.py", "fee.py", "pipeline.py", "overview.py", "portfolio.py"):
        src = (ROOT / "app/views" / name).read_text(encoding="utf-8")
        assert src.count("sync_chart_filter(") == src.count("notify=True"), name

    # AppTest: toast muncul sekali saat berubah, tidak berulang pada rerun biasa
    at = AppTest.from_function(_toast_chart_script)
    at.run()
    assert len(at.toast) == 0

    at.session_state["_events_by_key"] = {"demo_mkt__v0": {"selection": {"points": [{"customdata": ["Keuangan"]}]}}}
    at.run()
    assert len(at.toast) == 1
    assert at.toast[0].value == t("toast.filter_applied", lang="id", label="Keuangan")

    # Rerun ulang dengan seleksi sama -> tidak boleh memunculkan toast lagi
    at.run()
    assert len(at.toast) == 0

    # Ganti ke batang lain -> toast muncul sekali dengan label baru
    at.session_state["_events_by_key"] = {"demo_mkt__v0": {"selection": {"points": [{"customdata": ["Energi"]}]}}}
    at.run()
    assert len(at.toast) == 1
    assert at.toast[0].value == t("toast.filter_applied", lang="id", label="Energi")

    # Hapus via chip -> hanya satu toast filter_cleared (tidak dobel)
    at.button(key="demo_sec_chip").click()
    at.run()
    assert len(at.toast) == 1
    assert at.toast[0].value == t("toast.filter_cleared", lang="id")
    at.run()
    assert len(at.toast) == 0


# ---------------------------------------------------------------------------
# Butir 6: Konfirmasi dialog sebelum keluar
# ---------------------------------------------------------------------------

def test_fix10_b6_logout_dialog_cancel_keeps_session_and_confirm_signs_out():
    from qb.app.auth import resume_session
    from tests.test_app_data import _make_connector

    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.session_state["_test_connect_fn"] = _make_connector()
    at.run()
    at.text_input(key="login_username").set_value("u_exec")
    at.text_input(key="login_password").set_value("valid_pw")
    at.button(key="btn_login").click()
    at.run()
    assert not at.exception
    token = at.session_state["_sid"]
    assert at.session_state["auth_session"].username == "u_exec"

    # 1) Klik Keluar -> dialog muncul, sesi masih aktif
    at.sidebar.button(key="btn_logout").click()
    at.run()
    assert not at.exception
    assert "auth_session" in at.session_state
    assert resume_session(token) is not None
    btn_yes = at.button(key="btn_logout_confirm")
    btn_no = at.button(key="btn_logout_cancel")
    assert btn_yes.label == t("auth.logout_confirm", lang="id")
    assert btn_no.label == t("auth.logout_cancel", lang="id")

    # 2) Klik Batal -> tetap masuk, sesi utuh
    btn_no.click()
    at.run()
    assert not at.exception
    assert "auth_session" in at.session_state
    assert resume_session(token) is not None
    assert not [b for b in at.button if b.key == "btn_logout_confirm"]

    # 3) Klik Keluar lalu "Ya, keluar" -> kembali ke halaman login, sesi & token dicabut
    at.sidebar.button(key="btn_logout").click()
    at.run()
    at.button(key="btn_logout_confirm").click()
    at.run()
    assert not at.exception
    assert "auth_session" not in at.session_state
    assert resume_session(token) is None
    assert at.session_state.get("_sid_cookie_clear") is True
    assert at.subheader[0].value == t("auth.title", lang="id")

    # Cek juga teks ID dan EN ada di i18n
    assert t("auth.logout_dialog_title", lang="id") == "Keluar dari portal?"
    assert t("auth.logout_dialog_title", lang="en") == "Sign out?"
    assert t("auth.logout_confirm", lang="id") == "Ya, keluar"
    assert t("auth.logout_cancel", lang="id") == "Batal"


# ---------------------------------------------------------------------------
# Butir 7: Kartu "Total Varians Fee" memakai delta Rupiah bertanda (netral)
# ---------------------------------------------------------------------------

def test_fix10_b7_signed_idr_period_delta_zero_pos_neg_bilingual():
    from datetime import date

    from qb.app.ui import compute_period_delta, compute_signed_idr_period_delta

    periods = ["2026-10", "2026-11"]
    until = date(2026, 11, 30)

    # 1) Nilai bulan sekarang = 0 -> format_zero_period_delta
    d0_id = compute_signed_idr_period_delta(periods, [500_000, 0], data_until=until, lang="id")
    d0_en = compute_signed_idr_period_delta(periods, [500_000, 0], data_until=until, lang="en")
    assert d0_id.text == "tidak ada di Nov" and d0_id.tone == "neutral" and d0_id.period_label == "Nov vs Okt 2026"
    assert d0_en.text == "none in Nov" and d0_en.tone == "neutral" and d0_en.period_label == "Nov vs Oct 2026"
    assert "%" not in d0_id.text and "%" not in d0_en.text

    # 2) Selisih positif -> +Rp ringkas, nada netral
    dp_id = compute_signed_idr_period_delta(periods, [300_000, 1_500_000], data_until=until, lang="id")
    dp_en = compute_signed_idr_period_delta(periods, [300_000, 1_500_000], data_until=until, lang="en")
    assert dp_id.text == "+Rp 1,2 jt" and dp_id.direction == "up" and dp_id.tone == "neutral"
    assert dp_id.period_label == "Nov vs Okt 2026"
    assert dp_en.text == "+Rp 1.2M" and dp_en.direction == "up" and dp_en.tone == "neutral"
    assert dp_en.period_label == "Nov vs Oct 2026"
    assert "%" not in dp_id.text and "%" not in dp_en.text

    # 3) Selisih negatif -> −Rp ringkas, nada netral
    dn_id = compute_signed_idr_period_delta(periods, [1_000_000, 650_000], data_until=until, lang="id")
    dn_en = compute_signed_idr_period_delta(periods, [1_000_000, 650_000], data_until=until, lang="en")
    assert dn_id.text == "\u2212Rp 350 rb" and dn_id.direction == "down" and dn_id.tone == "neutral"
    assert dn_en.text == "\u2212Rp 350K" and dn_en.direction == "down" and dn_en.tone == "neutral"
    assert dn_id.period_label == "Nov vs Okt 2026" and dn_en.period_label == "Nov vs Oct 2026"

    # Periode identik dengan vt_delta (termasuk saat bulan berjalan parsial dilewati)
    p3 = ["2026-09", "2026-10", "2026-11"]
    vt_d = compute_period_delta(p3, [10, 12, 2], data_until=date(2026, 11, 10), lang="id", invert_good=True)
    var_d = compute_signed_idr_period_delta(p3, [-100_000, 250_000, 50_000], data_until=date(2026, 11, 10), lang="id")
    assert var_d.period_label == vt_d.period_label == "Okt vs Sep 2026"
    assert var_d.text == "+Rp 350 rb" and var_d.tone == "neutral"


# ---------------------------------------------------------------------------
# Butir 8: Kosmetik kecil (a: No results dropdown, b: caption Kepatuhan, c: ikon 'i' KPI)
# ---------------------------------------------------------------------------

def test_fix10_b8_cosmetics_dropdown_empty_compliance_caption_and_kpi_info_icon():
    from app.views.compliance import format_alert_rules_help
    from qb.app.theme import build_input_css, build_ui_components_css

    # 8a: Panel "No results" multiselect memakai text_muted dengan kontras >= 4.5:1 di semua tema
    for name, pal in THEMES.items():
        inp_css = build_input_css(pal)
        assert '[role="listbox"][data-empty="true"]' in inp_css, name
        idx = inp_css.index('[role="listbox"][data-empty="true"]')
        block = inp_css[idx : inp_css.index("}", idx)]
        assert f"color: {pal.text_muted} !important;" in block, name
        assert f"-webkit-text-fill-color: {pal.text_muted} !important;" in block, name
        assert contrast_ratio(pal.text_muted, pal.inputs.popover_bg) >= 4.5, name

    # 8b: Keterangan Kepatuhan tidak lagi memuat kode mentah (STRUCTURING/PASS_THROUGH/REPEATED_MISMATCH)
    for lang in ("id", "en"):
        for key in ("compliance.rules_help", "compliance.rules_help_risk"):
            txt = t(key, lang=lang)
            for raw in ("STRUCTURING", "PASS_THROUGH", "REPEATED_MISMATCH"):
                assert raw not in txt, (lang, key, txt)
        cap_all = format_alert_rules_help(["STRUCTURING", "PASS_THROUGH", "REPEATED_MISMATCH"], lang)
        cap_risk = format_alert_rules_help(["REPEATED_MISMATCH"], lang)
        assert "Structuring:" in cap_all and "Pass-through:" in cap_all and "Repeated mismatch:" in cap_all
        assert "Repeated mismatch:" in cap_risk
        for raw in ("STRUCTURING", "PASS_THROUGH", "REPEATED_MISMATCH"):
            assert raw not in cap_all and raw not in cap_risk

    # 8c: Ikon 'i' kartu KPI punya kontras sekunder -> primer saat hover, dan area klik >= 24x24 px
    for name, pal in THEMES.items():
        ui_css = build_ui_components_css(pal)
        idx = ui_css.index('[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button {')
        btn_block = ui_css[idx : ui_css.index("}", idx)]
        assert "width: 28px !important;" in btn_block and "height: 28px !important;" in btn_block
        assert f"border: 1.5px solid {pal.text_muted} !important;" in btn_block, name
        assert f"color: {pal.text_muted} !important;" in btn_block, name
        h_idx = ui_css.index('[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button:hover {')
        hover_block = ui_css[h_idx : ui_css.index("}", h_idx)]
        assert f"color: {pal.text_primary} !important;" in hover_block, name
        assert contrast_ratio(pal.text_muted, pal.bg_page) >= 4.5, name
        assert contrast_ratio(pal.text_primary, pal.bg_hover) >= 4.5, name


# ---------------------------------------------------------------------------
# Butir 9: Batas tanggal Kepatuhan gabungan + padding 0 alert + caption & Tentang data
# ---------------------------------------------------------------------------

def test_fix10_b9_compliance_bounds_union_zero_padding_and_caption():
    from datetime import date
    from types import SimpleNamespace

    from app.views.compliance import build_no_recent_alerts_caption, pad_monthly_series_to_date
    from qb.app.data import get_date_bounds_for_compliance
    from qb.app.ui import compute_period_delta

    class _ComplianceUnionConn:
        autocommit = True

        def __init__(self):
            self._cols: list[str] = []
            self._rows: list[tuple] = []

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
                self._cols = ["last_success_at", "data_until"]
                self._rows = [(None, date(2026, 11, 30))]
            elif "mart.compliance_alerts" in sql:
                self._cols = ["min_d", "max_d"]
                # Alert berhenti 2 bulan lebih awal (30 Sep 2026)
                self._rows = [(date(2021, 1, 15), date(2026, 9, 30))]
            elif "mart.suitability_mismatch" in sql:
                self._cols = ["min_ym", "max_ym"]
                # Suitability mismatch ada sampai Nov 2026
                self._rows = [("2021-01", "2026-11")]
            else:
                self._cols = []
                self._rows = []

        def fetchone(self):
            return self._rows[0] if self._rows else None

        def fetchall(self):
            return list(self._rows)

    conn = _ComplianceUnionConn()
    for role in ("r_compliance", "r_risk"):
        lo, hi = get_date_bounds_for_compliance(conn, [role])
        assert lo == date(2021, 1, 1), role
        assert hi == date(2026, 11, 30), role

    # Deret alert berhenti di Sep 2026, data_until = 30 Nov 2026 (2 bulan sesudahnya)
    data_until = date(2026, 11, 30)
    pad_yms, pad_vals = pad_monthly_series_to_date(["2026-08", "2026-09"], [14, 9], data_until)
    assert pad_yms == ["2026-08", "2026-09", "2026-10", "2026-11"]
    assert pad_vals == [14.0, 9.0, 0.0, 0.0]

    d_id = compute_period_delta(pad_yms, pad_vals, data_until=data_until, lang="id", invert_good=True)
    d_en = compute_period_delta(pad_yms, pad_vals, data_until=data_until, lang="en", invert_good=True)
    assert d_id.text == "tidak ada di Nov" and d_id.period_label == "Nov vs Okt 2026" and d_id.tone == "neutral"
    assert d_en.text == "none in Nov" and d_en.period_label == "Nov vs Oct 2026" and d_en.tone == "neutral"

    # Caption dinamis dari data (bukan tanggal tetap)
    cap_id = build_no_recent_alerts_caption(date(2026, 9, 30), "2026-09", data_until, lang="id")
    cap_en = build_no_recent_alerts_caption(date(2026, 9, 30), "2026-09", data_until, lang="en")
    assert cap_id == "Alert terakhir: 30 Sep 2026. Tidak ada transaksi yang memenuhi aturan pada Okt–Nov 2026 (lihat Tentang data)."
    assert cap_en == "Latest alert: Sep 30, 2026. No transactions matched the rules in Oct–Nov 2026 (see About Data)."

    # Bila tanggal alert terakhir berubah secara sintetis -> caption ikut berubah
    cap_alt = build_no_recent_alerts_caption(date(2026, 7, 15), "2026-07", date(2026, 8, 31), lang="id")
    assert cap_alt is not None and "15 Jul 2026" in cap_alt and "Agu 2026" in cap_alt
    # Bila bulan terakhir sudah punya alert -> tidak ada caption
    assert build_no_recent_alerts_caption(date(2026, 11, 20), "2026-11", data_until, lang="id") is None

    # Catatan Tentang data tersedia dalam 2 bahasa
    assert "riwayat" in t("compliance.about_alerts_note", lang="id").lower()
    assert "historical" in t("compliance.about_alerts_note", lang="en").lower()

    # qb/app/data.py tetap tanpa streamlit
    data_src = (ROOT / "qb/app/data.py").read_text(encoding="utf-8")
    assert "import streamlit" not in data_src and "from streamlit" not in data_src


# ---------------------------------------------------------------------------
# Butir 10: Lencana kesegaran menampilkan data_until (tanpa -1 hari) + waktu Jakarta
# ---------------------------------------------------------------------------

def test_fix10_b10_freshness_badge_bilingual_with_jakarta_timestamp():
    from datetime import date, datetime, timezone

    from qb.app.theme import get_palette
    from qb.app.ui import build_freshness_badge_html, format_jakarta_timestamp

    # 2026-11-30 19:58 UTC == 2026-12-01 02:58 Asia/Jakarta (WIB)
    ts_utc = datetime(2026, 11, 30, 19, 58, tzinfo=timezone.utc)
    assert format_jakarta_timestamp(ts_utc, lang="id") == "01 Des 2026 02:58"
    assert format_jakarta_timestamp(ts_utc, lang="en") == "Dec 01, 2026 02:58"

    data_until = date(2026, 11, 30)
    today = date(2026, 12, 1)

    badge_id = build_freshness_badge_html(
        data_until, get_palette("light"), lang="id", today=today, last_success_at=ts_utc
    )
    badge_en = build_freshness_badge_html(
        data_until, get_palette("dark"), lang="en", today=today, last_success_at=ts_utc
    )

    # Tidak mengurangi 1 hari di aplikasi (30 Nov tetap 30 Nov, bukan 29 Nov)
    assert "Data s.d. 30 Nov 2026" in badge_id
    assert "diperbarui 01 Des 2026 02:58" in badge_id
    assert 'data-freshness-level="fresh"' in badge_id
    assert 'title="Data s.d. 30 Nov 2026 · diperbarui 01 Des 2026 02:58"' in badge_id

    assert "Data through Nov 30, 2026" in badge_en
    assert "updated Dec 01, 2026 02:58" in badge_en
    assert 'data-freshness-level="fresh"' in badge_en
    assert 'title="Data through Nov 30, 2026 · updated Dec 01, 2026 02:58"' in badge_en

    # Status warna tetap dari data_until (bukan last_success_at)
    stale_badge = build_freshness_badge_html(
        date(2026, 11, 15), get_palette("light"), lang="id", today=today, last_success_at=ts_utc
    )
    assert 'data-freshness-level="crit"' in stale_badge
    assert "Data s.d. 15 Nov 2026" in stale_badge and "Terlambat" in stale_badge


# ---------------------------------------------------------------------------
# Butir 11: sql/dw/72_app_freshness.sql mengoreksi window_end eksklusif (-1 day)
# ---------------------------------------------------------------------------

def test_fix10_b11_freshness_sql_subtracts_one_day_and_keeps_grants():
    sql = (ROOT / "sql/dw/72_app_freshness.sql").read_text(encoding="utf-8")
    assert "CREATE OR REPLACE VIEW mart.app_freshness AS" in sql
    assert "max(finished_at)" in sql and "AS last_success_at" in sql
    assert "(max(window_end) - interval '1 day')::date" in sql and "AS data_until" in sql
    assert "GRANT SELECT ON mart.app_freshness" in sql
    for role in ("r_exec", "r_ops", "r_finance", "r_marketing", "r_risk", "r_compliance"):
        assert role in sql
    assert "-- ===== sql/dw/72_app_freshness.sql" in sql
