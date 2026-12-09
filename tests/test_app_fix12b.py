"""Perbaikan 12b: temuan uji browser setelah Perbaikan 12 (butir 1–5)."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pytest

from qb.app.i18n import fmt_date, fmt_month_label
from qb.app.ui import display_search_mask, filter_by_display_text, run_detail_search


# =========================================================================
# Butir 1: pencarian mencocokkan teks yang TAMPIL (tanggal/bulan terformat)
# =========================================================================

def _raw_dates_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "trade_date": [date(2026, 11, 27), date(2026, 10, 3), date(2025, 11, 14)],
            "ts": [datetime(2026, 11, 27, 9, 0), datetime(2026, 10, 3, 9, 0), datetime(2025, 11, 14, 9, 0)],
            "month_end_date_key": [20261130, 20261031, 20251130],
            "year_month": ["2026-11", "2026-10", "2025-11"],
            "channel": ["mobile", "web", "mobile"],
        }
    )


def _display(raw: pd.DataFrame, lang: str = "id") -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Tanggal": [fmt_date(v, lang=lang) for v in raw["trade_date"]],
            "Waktu": [fmt_date(v, lang=lang) for v in raw["ts"]],
            "Bulan": [fmt_month_label(v, lang=lang) for v in raw["year_month"]],
            "Kanal": raw["channel"].str.title(),
        }
    )


@pytest.mark.parametrize(
    "query, expected",
    [
        ("2026", [0, 1]),
        ("Nov 2026", [0]),
        ("nov", [0, 2]),
        ("  NOV 2026  ", [0]),
        ("27 nov", [0]),
        ("", [0, 1, 2]),
    ],
)
def test_display_search_matches_formatted_dates(query: str, expected: list[int]) -> None:
    raw = _raw_dates_df()
    mask = display_search_mask(_display(raw), raw, query)
    assert [i for i, ok in enumerate(mask) if ok] == expected


def test_display_search_matches_raw_value_too() -> None:
    raw = _raw_dates_df()
    # '20261031' hanya ada di nilai mentah (kunci tanggal), tidak di teks tampil
    mask = display_search_mask(_display(raw), raw, "20261031")
    assert mask == [False, True, False]


def test_display_search_ignores_html_tags() -> None:
    disp = pd.DataFrame({"Status": ['<span class="x">Terkirim</span>', "Ditolak"]})
    raw = pd.DataFrame({"status": ["SENT", "REJECTED"]})
    assert display_search_mask(disp, raw, "span") == [False, False]
    assert display_search_mask(disp, raw, "terkirim") == [True, False]


def test_filter_by_display_text_keeps_pairs_aligned() -> None:
    raw = _raw_dates_df()
    disp, raw_f = filter_by_display_text(_display(raw), raw, "nov")
    assert list(raw_f["channel"]) == ["mobile", "mobile"]
    assert list(disp["Tanggal"]) == ["27 Nov 2026", "14 Nov 2025"]
    assert raw_f.attrs["total_rows"] == 2


def _sql_like_fetch(raw: pd.DataFrame, cap: int | None = None):
    """Tiruan fetch SQL lama: ILIKE hanya pada kolom teks mentah (channel), dengan LIMIT."""
    calls: list[str | None] = []

    def fetch(q: str | None) -> pd.DataFrame:
        calls.append(q)
        df = raw
        if q:
            df = raw[raw["channel"].str.contains(q.strip(), case=False, regex=False)]
        total = len(df)
        out = df.head(cap).copy() if cap else df.copy()
        out.attrs["total_rows"] = total
        return out.reset_index(drop=True)

    return fetch, calls


def test_run_detail_search_finds_dates_sql_would_miss() -> None:
    raw = _raw_dates_df()
    fetch, calls = _sql_like_fetch(raw)
    out_raw, out_disp = run_detail_search(fetch, _display, "2026")
    assert list(out_raw["year_month"]) == ["2026-11", "2026-10"]
    assert list(out_disp["Bulan"]) == ["Nov 2026", "Okt 2026"]
    assert out_raw.attrs["total_rows"] == 2
    # jendela tidak terpotong -> tidak perlu query SQL kedua
    assert calls == [None]


def test_run_detail_search_unions_sql_matches_when_window_capped() -> None:
    raw = _raw_dates_df()
    fetch, calls = _sql_like_fetch(raw, cap=2)
    out_raw, _ = run_detail_search(fetch, _display, "mobile")
    # baris ke-3 (di luar LIMIT) tetap ditemukan lewat pencarian SQL nilai mentah
    assert list(out_raw["trade_date"]) == [date(2026, 11, 27), date(2025, 11, 14)]
    assert calls == [None, "mobile"]
    # cakupan teks tampil terbatas LIMIT -> dicatat agar keterangan tabel jujur
    assert out_raw.attrs["search_scanned_rows"] == 2


def test_complete_window_has_no_scope_note() -> None:
    raw = _raw_dates_df()
    fetch, _ = _sql_like_fetch(raw)
    out_raw, _ = run_detail_search(fetch, _display, "nov")
    assert "search_scanned_rows" not in out_raw.attrs


def test_run_detail_search_without_query_is_passthrough() -> None:
    raw = _raw_dates_df()
    fetch, calls = _sql_like_fetch(raw)
    out_raw, out_disp = run_detail_search(fetch, _display, "   ")
    assert len(out_raw) == 3 and len(out_disp) == 3
    assert calls == [None]


def test_run_detail_search_no_match_returns_empty() -> None:
    raw = _raw_dates_df()
    fetch, _ = _sql_like_fetch(raw)
    out_raw, out_disp = run_detail_search(fetch, _display, "zzz")
    assert out_raw.empty and out_disp.empty
    assert out_raw.attrs["total_rows"] == 0


def test_all_detail_views_use_shared_search() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    for name in ("overview", "portfolio", "compliance", "fee", "market", "pipeline"):
        src = (root / "app" / "views" / f"{name}.py").read_text(encoding="utf-8")
        assert "run_detail_search(" in src, name


# =========================================================================
# Butir 2: detail alert disusun ulang ID/EN, rupiah terformat
# =========================================================================

from qb.app.alert_detail import ALERT_DETAIL_PATTERNS, format_alert_detail  # noqa: E402

ALERT_CASES = [
    (
        "REPEATED_MISMATCH",
        "3 order tidak sesuai profil konservatif di 2026-09",
        "3 order tidak sesuai profil Konservatif di Sep 2026",
        "3 orders above the Conservative risk profile in Sep 2026",
    ),
    (
        "STRUCTURING",
        "4 top-up dalam 7 hari, masing-masing < Rp500 juta",
        "4 top-up dalam 7 hari, masing-masing < Rp500 juta",
        "4 top-ups within 7 days, each < Rp500 million",
    ),
    (
        "PASS_THROUGH",
        "Top-up 329000000.00 ditarik 303114021.01 dalam 24 jam",
        "Top-up Rp329.000.000 ditarik Rp303.114.021 dalam 24 jam",
        "Top-up Rp329,000,000 withdrawn Rp303,114,021 within 24 hours",
    ),
]


@pytest.mark.parametrize("rule, raw, expected_id, expected_en", ALERT_CASES)
def test_format_alert_detail_id_en(rule: str, raw: str, expected_id: str, expected_en: str) -> None:
    assert format_alert_detail(raw, rule, "id") == expected_id
    assert format_alert_detail(raw, rule, "en") == expected_en


def test_format_alert_detail_rounds_cents_half_up() -> None:
    out = format_alert_detail("Top-up 100000000.00 ditarik 99999999.50 dalam 1 jam", "PASS_THROUGH", "en")
    assert out == "Top-up Rp100,000,000 withdrawn Rp100,000,000 within 1 hour"


def test_format_alert_detail_unknown_text_returned_intact(caplog: pytest.LogCaptureFixture) -> None:
    import logging

    weird = "Pola baru 123.45 yang belum dikenal"
    with caplog.at_level(logging.DEBUG, logger="qb.app.alert_detail"):
        assert format_alert_detail(weird, "PASS_THROUGH", "en") == weird
        assert format_alert_detail(weird, "RULE_BARU", "id") == weird
    assert any("tidak dikenali" in r.getMessage() for r in caplog.records)
    assert format_alert_detail(None, "STRUCTURING", "en") is None
    assert format_alert_detail("", "STRUCTURING", "en") == ""


def test_alert_patterns_match_sql_source_text() -> None:
    """Literal kalimat di 50_refresh_marts.sql harus tetap sama dengan yang dikenali regex."""
    from pathlib import Path

    sql = (Path(__file__).resolve().parents[1] / "sql" / "etl" / "50_refresh_marts.sql").read_text(encoding="utf-8")
    assert "' top-up dalam 7 hari, masing-masing < Rp500 juta'" in sql
    assert "'Top-up ' || t.amount_idr || ' ditarik ' || w.amount_idr || ' dalam '" in sql
    assert "' order tidak sesuai profil ' || max(c.risk_profile) || ' di ' || d.year_month" in sql
    assert set(ALERT_DETAIL_PATTERNS) == {"STRUCTURING", "PASS_THROUGH", "REPEATED_MISMATCH"}


def test_compliance_view_formats_detail_but_csv_keeps_raw(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.views.compliance as comp

    raw = pd.DataFrame(
        {
            "alert_id": [1],
            "alert_date": [date(2026, 11, 2)],
            "rule_code": ["PASS_THROUGH"],
            "sensitivity": ["AML"],
            "customer_id": [42],
            "amount_idr": [303114021.01],
            "detail": ["Top-up 329000000.00 ditarik 303114021.01 dalam 24 jam"],
        }
    )
    monkeypatch.setattr(comp, "get_lang", lambda: "en")
    disp = comp._format_detail_df(raw, "alerts")
    assert "Top-up Rp329,000,000 withdrawn Rp303,114,021 within 24 hours" in disp.iloc[0].tolist()
    assert raw.loc[0, "detail"] == "Top-up 329000000.00 ditarik 303114021.01 dalam 24 jam"


# =========================================================================
# Butir 3: mode demo beku lewat env QB_APP_DEMO_FROZEN
# =========================================================================

from zoneinfo import ZoneInfo  # noqa: E402

from qb.app.theme import get_palette  # noqa: E402
from qb.app.ui import (  # noqa: E402
    DEMO_FROZEN_ENV,
    build_freshness_badge_html,
    demo_frozen_lag_days,
    is_demo_frozen,
)

WIB = ZoneInfo("Asia/Jakarta")
FROZEN_UNTIL = date(2026, 11, 30)
LAST_OK = datetime(2026, 12, 1, 2, 58, tzinfo=WIB)
DEMO_TODAY = date(2026, 12, 9)  # 9 hari setelah data_until -> 'Terlambat 9 hari' bila mode demo mati


@pytest.mark.parametrize("value, expected", [("1", True), (None, False), ("0", False), ("true", False), (" 1 ", True)])
def test_is_demo_frozen_env(monkeypatch: pytest.MonkeyPatch, value: str | None, expected: bool) -> None:
    if value is None:
        monkeypatch.delenv(DEMO_FROZEN_ENV, raising=False)
    else:
        monkeypatch.setenv(DEMO_FROZEN_ENV, value)
    assert is_demo_frozen() is expected


def test_badge_env_unset_keeps_red_delayed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(DEMO_FROZEN_ENV, raising=False)
    html_out = build_freshness_badge_html(FROZEN_UNTIL, get_palette("light"), lang="id", today=DEMO_TODAY, last_success_at=LAST_OK)
    assert "qb-freshness-crit" in html_out
    assert "Terlambat 9 hari" in html_out
    assert "dibekukan" not in html_out


@pytest.mark.parametrize(
    "lang, text",
    [
        ("id", "Data s.d. 30 Nov 2026 · dibekukan untuk demo (ETL harian dinonaktifkan)"),
        ("en", "Data through Nov 30, 2026 · frozen for demo (daily ETL paused)"),
    ],
)
def test_badge_env_1_is_neutral_frozen(monkeypatch: pytest.MonkeyPatch, lang: str, text: str) -> None:
    monkeypatch.setenv(DEMO_FROZEN_ENV, "1")
    html_out = build_freshness_badge_html(FROZEN_UNTIL, get_palette("dark"), lang=lang, today=DEMO_TODAY, last_success_at=LAST_OK)
    assert "qb-freshness-neutral" in html_out
    assert 'data-freshness-level="frozen"' in html_out
    assert "qb-freshness-crit" not in html_out
    assert text in html_out
    assert "Terlambat" not in html_out and "Delayed" not in html_out


def test_neutral_badge_css_exists_for_both_themes() -> None:
    from qb.app.theme import build_ui_components_css

    for name in ("light", "dark"):
        assert ".qb-freshness-neutral" in build_ui_components_css(get_palette(name))


def test_demo_frozen_lag_uses_last_success_not_today() -> None:
    assert demo_frozen_lag_days(FROZEN_UNTIL, LAST_OK) == 1
    assert demo_frozen_lag_days(None, LAST_OK) is None
    assert demo_frozen_lag_days(FROZEN_UNTIL, None) is None


def test_pipeline_lag_kpi_demo_vs_normal() -> None:
    from app.views.pipeline import _build_kpis

    status = {"lag_days": 1}
    kpis = {"success_rate_30d": 0.919, "crit_failed_30d": 0, "runs_30d": 74, "quarantine_rows_30d": 5090}
    normal = {s.key: s for s in _build_kpis(status, kpis, "id")}
    assert normal["pl_lag_days"].subtitle_text is None
    assert normal["pl_lag_days"].target_actual == 1.0

    demo = {s.key: s for s in _build_kpis(status, kpis, "id", demo_frozen=True, demo_lag_days=1)}
    assert demo["pl_lag_days"].subtitle_text == "mode demo"
    assert demo["pl_lag_days"].target_actual == 1.0
    demo_en = {s.key: s for s in _build_kpis(status, kpis, "en", demo_frozen=True, demo_lag_days=1)}
    assert demo_en["pl_lag_days"].subtitle_text == "demo mode"


@pytest.mark.parametrize("env_value", ["1", None])
def test_app_header_badge_and_pipeline_kpi_follow_env(monkeypatch: pytest.MonkeyPatch, env_value: str | None) -> None:
    from streamlit.testing.v1 import AppTest

    from tests.test_app_fix12 import ROOT, _connector_new_accounts

    if env_value is None:
        monkeypatch.delenv(DEMO_FROZEN_ENV, raising=False)
    else:
        monkeypatch.setenv(DEMO_FROZEN_ENV, env_value)
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=30)
    at.session_state["_test_connect_fn"] = _connector_new_accounts()
    at.run()
    at.text_input(key="login_username").set_value("operasional")
    at.text_input(key="login_password").set_value("operasionalacc")
    at.button(key="btn_login").click()
    at.run()
    at.sidebar.button(key="nav_pipeline").click()
    at.run()
    assert not at.exception, at.exception
    md = " ".join(m.value for m in at.markdown)
    if env_value == "1":
        assert "qb-freshness-badge qb-freshness-neutral" in md and "dibekukan untuk demo" in md
        assert "qb-kpi-subtext\">mode demo<" in md
    else:
        assert "qb-freshness-badge qb-freshness-neutral" not in md and "dibekukan" not in md
        assert "qb-kpi-subtext\">mode demo<" not in md


# =========================================================================
# Butir 4: tiga cek DQ lama dipetakan ke dimensi DAMA
# =========================================================================

from qb.app.pipeline_meta import dq_dimension_for  # noqa: E402


@pytest.mark.parametrize(
    "check, dim",
    [
        ("order_punya_nasabah", "consistency"),
        ("trade_punya_order", "consistency"),
        ("harga_trade_positif", "validity"),
    ],
)
def test_legacy_dq_checks_mapped(check: str, dim: str) -> None:
    assert dq_dimension_for(check) == dim


def test_unknown_check_still_other_and_footnote_kept() -> None:
    from app.views.pipeline import build_dq_dimension_table
    from qb.app.i18n import t

    assert dq_dimension_for("cek_baru_tak_dikenal") == "other"
    assert "Lainnya" in t("pipeline.dq_caption", lang="id")
    assert "Other" in t("pipeline.dq_caption", lang="en")
    df = pd.DataFrame(
        {
            "check_name": ["harga_trade_positif", "cek_baru_tak_dikenal"],
            "table_name": ["edw.fact_trade", "x"],
            "severity": ["CRITICAL", "WARN"],
            "runs": [3, 1],
            "failed_runs": [0, 1],
            "failed_rows": [0, 5],
        }
    )
    out = build_dq_dimension_table(df, "id", summary=True, duplicate_rows=0)
    dims = " ".join(out.astype(str).values.ravel())
    assert "Validitas" in dims and "Lainnya" in dims


# =========================================================================
# Butir 5: keterangan KPI snapshot di Portofolio Nasabah (varian konsentrasi)
# =========================================================================

from qb.app.ui import build_kpi_snapshot_note  # noqa: E402


def test_kpi_snapshot_note_id_en() -> None:
    assert build_kpi_snapshot_note(20261130, date(2026, 11, 30), lang="id") == (
        "KPI = posisi akhir periode (snapshot bulan Nov 2026)"
    )
    assert build_kpi_snapshot_note(20261130, date(2026, 11, 30), lang="en") == (
        "KPIs = end-of-period position (snapshot Nov 2026)"
    )


def test_kpi_snapshot_note_accepts_numpy_and_str_keys() -> None:
    import numpy as np

    expected = "KPI = posisi akhir periode (snapshot bulan Nov 2026)"
    assert build_kpi_snapshot_note(np.int64(20261130), None, lang="id") == expected
    assert build_kpi_snapshot_note(pd.Series([20261031, 20261130]).max(), None, lang="id") == expected
    assert build_kpi_snapshot_note("20261130", None, lang="id") == expected


def test_kpi_snapshot_note_follows_end_filter_when_no_data() -> None:
    assert build_kpi_snapshot_note(None, date(2026, 8, 31), lang="id").endswith("(snapshot bulan Agu 2026)")
    assert build_kpi_snapshot_note(float("nan"), date(2026, 8, 31), lang="en").endswith("(snapshot Aug 2026)")


@pytest.mark.parametrize("user", ["risiko", "kepatuhan"])
def test_concentration_variant_shows_snapshot_note(user: str) -> None:
    from streamlit.testing.v1 import AppTest

    from tests.test_app_fix12 import NEW_ACCOUNTS, ROOT, _connector_new_accounts

    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=30)
    at.session_state["_test_connect_fn"] = _connector_new_accounts()
    at.run()
    at.text_input(key="login_username").set_value(user)
    at.text_input(key="login_password").set_value(NEW_ACCOUNTS[user][0])
    at.button(key="btn_login").click()
    at.run()
    at.sidebar.button(key="nav_portfolio").click()
    at.run()
    assert not at.exception, at.exception
    captions = [c.value for c in at.caption]
    assert any(c.startswith("KPI = posisi akhir periode (snapshot bulan ") for c in captions), captions
