"""Unit test untuk kamus terjemahan dua bahasa, pemeriksaan anti-teks-hardcoded, dan tema WCAG AA."""
import ast
from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from qb.app.i18n import (
    SUPPORTED_LANGS,
    TRANSLATIONS,
    VALUE_LABELS,
    channel_label,
    fmt_date,
    fmt_duration,
    fmt_idr,
    fmt_number,
    fmt_pct,
    fmt_usd,
    format_row_count_note,
    t,
    to_plot_dates,
    translate_columns,
    value_label,
)
from qb.app.theme import (
    ALERT_KINDS,
    THEMES,
    build_theme_css,
    build_themed_table_html,
    contrast_ratio,
    style_figure,
)

ROOT = Path(__file__).resolve().parents[1]


def test_translation_keys_identical_across_languages():
    assert set(SUPPORTED_LANGS) == {"id", "en"}
    id_keys = set(TRANSLATIONS["id"].keys())
    en_keys = set(TRANSLATIONS["en"].keys())
    only_in_id = id_keys - en_keys
    only_in_en = en_keys - id_keys
    assert not only_in_id, f"Kunci hanya ada di Indonesia: {sorted(only_in_id)}"
    assert not only_in_en, f"Kunci hanya ada di Inggris: {sorted(only_in_en)}"
    for lang in SUPPORTED_LANGS:
        for k, v in TRANSLATIONS[lang].items():
            assert isinstance(v, str) and v.strip(), f"Nilai kosong untuk {lang}:{k}"


def test_number_and_currency_locale_formatting():
    val = Decimal("1234567.89")
    assert fmt_idr(val, decimals=2, lang="id") == "Rp 1.234.567,89"
    assert fmt_idr(val, decimals=2, lang="en") == "Rp 1,234,567.89"
    assert fmt_idr(-12500.5, decimals=2, lang="id") == "-Rp 12.500,50"
    assert fmt_number(48499, decimals=0, lang="id") == "48.499"
    assert fmt_number(48499, decimals=0, lang="en") == "48,499"
    assert fmt_pct(0.036023, decimals=2, is_ratio=True, lang="id") == "3,60%"
    assert fmt_pct(0.036023, decimals=2, is_ratio=True, lang="en") == "3.60%"
    assert fmt_idr(None, lang="id") == "-"


def test_date_formatting_both_languages():
    assert fmt_date(date(2025, 8, 17), lang="id") == "17 Agu 2025"
    assert fmt_date(date(2025, 8, 17), lang="en") == "Aug 17, 2025"
    assert fmt_date(20251031, lang="id") == "31 Okt 2025"
    assert fmt_date("2025-10", lang="id") == "Okt 2025"
    assert fmt_date("2025-10", lang="en") == "Oct 2025"


def test_translate_columns_and_missing_key():
    df = pd.DataFrame([{"customer_id": 101, "amount_idr": 500000}])
    df_id = translate_columns(df, lang="id")
    df_en = translate_columns(df, lang="en")
    assert list(df_id.columns) == ["ID Nasabah", "Nominal (IDR)"]
    assert list(df_en.columns) == ["Customer ID", "Amount (IDR)"]
    with pytest.raises(KeyError):
        t("kunci.tidak.ada", lang="id")


def test_all_themes_meet_wcag_aa_contrast():
    assert set(THEMES.keys()) == {"light", "dark"}
    for name, p in THEMES.items():
        assert contrast_ratio(p.text_primary, p.bg_page) >= 4.5, f"{name}: primary vs page gagal AA"
        assert contrast_ratio(p.text_primary, p.bg_card) >= 4.5, f"{name}: primary vs card gagal AA"
        assert contrast_ratio(p.text_muted, p.bg_page) >= 4.5, f"{name}: muted vs page gagal AA"
        assert contrast_ratio(p.text_muted, p.bg_card) >= 4.5, f"{name}: muted vs card gagal AA"
        assert contrast_ratio(p.accent_on_primary, p.accent_primary) >= 4.5, f"{name}: button contrast gagal AA"
        assert len(p.chart_sequence) >= 5


def test_no_hardcoded_display_labels_in_view_files():
    """Memastikan argumen pertama (label/judul) widget Streamlit di semua halaman memakai t(...)."""
    ui_calls = {
        "title",
        "header",
        "subheader",
        "caption",
        "info",
        "warning",
        "error",
        "text_input",
        "date_input",
        "selectbox",
        "multiselect",
        "radio",
        "checkbox",
        "button",
        "form_submit_button",
    }
    view_files = [ROOT / "app/streamlit_app.py", *sorted((ROOT / "app/views").glob("*.py"))]
    assert len(view_files) == 9  # Perbaikan 13: + etl_process.py

    for path in view_files:
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in ui_calls and node.args:
                    first_arg = node.args[0]
                    assert not (
                        isinstance(first_arg, ast.Constant)
                        and isinstance(first_arg.value, str)
                        and first_arg.value.strip() != ""
                    ), f"Teks tampilan langsung ditemukan di {path.name}:{node.lineno} -> {first_arg.value!r}"


def test_alert_box_tokens_meet_wcag_aa_contrast_all_themes():
    for name, p in THEMES.items():
        css = build_theme_css(p)
        for kind in ALERT_KINDS:
            tok = p.alerts[kind]
            ratio = contrast_ratio(tok.text, tok.bg)
            assert ratio >= 4.5, f"{name}.{kind}: rasio kontras {ratio:.2f} < 4.5"
            cap = kind.capitalize()
            assert f"stAlertContent{cap}" in css
            assert tok.bg in css
            assert tok.text in css


def test_kpi_css_uses_responsive_clamp_without_ellipsis():
    for name, p in THEMES.items():
        css = build_theme_css(p)
        assert "clamp(" in css, f"{name}: CSS KPI tidak memakai clamp()"
        assert "white-space: normal" in css
        assert "text-overflow: clip" in css
        assert "text-overflow: ellipsis" not in css


def test_channel_label_translates_unknown():
    assert channel_label("UNKNOWN", "id") == "Tidak diketahui"
    assert channel_label("UNKNOWN", "en") == "Unknown"
    assert channel_label("MOBILE", "id") == "Mobile"


def test_input_tokens_and_kpi_delta_meet_wcag_aa_contrast():
    for name, p in THEMES.items():
        inp = p.inputs
        assert contrast_ratio(inp.text, inp.bg) >= 4.5, f"{name}: input text vs bg gagal AA"
        assert contrast_ratio(inp.placeholder, inp.bg) >= 4.5, f"{name}: placeholder vs bg gagal AA"
        assert contrast_ratio(inp.text, inp.popover_bg) >= 4.5, f"{name}: popover text vs bg gagal AA"
        assert contrast_ratio(inp.tag_text, inp.tag_bg) >= 4.5, f"{name}: tag text vs bg gagal AA"
        assert contrast_ratio(p.accent_primary, p.bg_page) >= 4.5, f"{name}: KPI delta accent vs bg_page gagal AA"
        css = build_theme_css(p)
        for selector in (
            "stDateInputField",
            "stDateInputFieldsScroller",
            "stDateInputCalendarButton",
            "stDateInputCalendar",
            "stSelectboxIcon",
            "stTextInputRootElement",
            "stMultiSelect",
        ):
            assert selector in css, f"{name}: selector {selector} tidak ada di CSS"
        assert inp.bg in css
        assert inp.popover_bg in css


def test_fmt_usd_compact_and_full_both_languages():
    val = Decimal("56798794.63")
    assert fmt_usd(val, compact=True, lang="id") == "US$ 56,80 jt"
    assert fmt_usd(val, compact=True, lang="en") == "US$ 56.80M"
    assert fmt_usd(Decimal("1250000000"), compact=True, lang="id") == "US$ 1,25 M"
    assert fmt_usd(Decimal("1250000000"), compact=True, lang="en") == "US$ 1.25B"
    assert fmt_usd(val, compact=False, lang="en") == "US$ 56,798,794.63"
    assert fmt_usd(None, compact=True, lang="id") == "-"


def test_to_plot_dates_converts_numeric_and_string_dates_to_datetime():
    s_key = pd.Series([20220131, 20220228, 20250430])
    dt_key = to_plot_dates(s_key)
    assert pd.api.types.is_datetime64_any_dtype(dt_key)
    assert dt_key.iloc[0] == pd.Timestamp("2022-01-31")

    s_ym = pd.Series(["2025-03", "2025-04"])
    dt_ym = to_plot_dates(s_ym)
    assert pd.api.types.is_datetime64_any_dtype(dt_ym)
    assert dt_ym.iloc[1] == pd.Timestamp("2025-04-01")

    s_d = pd.Series([date(2025, 4, 8), date(2025, 4, 30)])
    dt_d = to_plot_dates(s_d)
    assert pd.api.types.is_datetime64_any_dtype(dt_d)


def test_tugas3_value_labels_complete_and_duration_format():
    assert set(VALUE_LABELS["id"].keys()) == set(VALUE_LABELS["en"].keys())
    required_codes = {
        "risk_profile": ("konservatif", "moderat", "agresif"),
        "asset_class": ("SAHAM", "REKSA_DANA"),
        "side": ("BUY", "SELL"),
        "sector": ("CAMPURAN", "PASAR_UANG", "PENDAPATAN_TETAP", "SAHAM", "Keuangan", "Energi"),
        "batch_status": ("SUCCESS", "FAILED", "RUNNING"),
        "dq_check": (
            "recon_orders",
            "recon_trades",
            "recon_cash",
            "price_stale_3d",
            "price_estimated_today",
            "ihsg_missing_weekday",
            "invalid_email",
            "fact_vs_int_orders",
            "harga_trade_positif",
            "negative_units",
            "order_punya_nasabah",
            "trade_punya_order",
            "unknown_cash_profile_share",
            "unknown_channel_share",
            "unknown_customer_share",
        ),
        "alert_rule": ("STRUCTURING", "PASS_THROUGH", "REPEATED_MISMATCH"),
        "severity": ("CRITICAL", "WARN"),
    }
    for domain, codes in required_codes.items():
        assert set(VALUE_LABELS["id"][domain].keys()) == set(VALUE_LABELS["en"][domain].keys())
        for code in codes:
            id_lbl = value_label(domain, code, lang="id")
            en_lbl = value_label(domain, code, lang="en")
            assert id_lbl and en_lbl
            assert en_lbl != code, f"Mode EN untuk {domain}:{code} masih kode mentah"

    # Cek label khusus jenis reksa dana dan karantina
    assert value_label("sector", "CAMPURAN", "id") == "RD Campuran"
    assert value_label("sector", "CAMPURAN", "en") == "MF Balanced"
    assert value_label("sector", "SAHAM", "en") == "MF Equity"
    assert value_label("dq_check", "quarantine_by_reason.INVALID_PRICE", "en") == "Data Quarantine: INVALID_PRICE"

    # Format durasi tidak ambigu
    assert fmt_duration(21 * 86400, lang="id") == "21 hari 0 jam"
    assert fmt_duration(21 * 86400, lang="en") == "21 d 0 h"

    # Keterangan jumlah baris tabel detail
    assert "1.000" in format_row_count_note(1000, 2169, lang="id")
    assert "2.169" in format_row_count_note(1000, 2169, lang="id")
    assert "1,000" in format_row_count_note(1000, 2169, lang="en")
    assert "2,169" in format_row_count_note(1000, 2169, lang="en")


def test_tugas4_config_toml_light_base_and_all_new_tokens_wcag_aa():
    cfg_path = ROOT / ".streamlit/config.toml"
    assert cfg_path.exists(), ".streamlit/config.toml harus dibuat"
    cfg_text = cfg_path.read_text()
    assert 'base = "light"' in cfg_text

    for name, p in THEMES.items():
        # Token kontrol (download button, checkbox, radio)
        assert contrast_ratio(p.controls.download_text, p.controls.download_bg) >= 4.5, f"{name}: download btn gagal AA"
        assert contrast_ratio(p.controls.download_text, p.controls.download_hover_bg) >= 4.5, f"{name}: download hover gagal AA"
        assert contrast_ratio(p.controls.checked_icon, p.controls.checked_bg) >= 4.5, f"{name}: checked control gagal AA"
        # Token tabel HTML
        assert contrast_ratio(p.table.header_text, p.table.header_bg) >= 4.5, f"{name}: table header gagal AA"
        assert contrast_ratio(p.table.cell_text, p.table.bg) >= 4.5, f"{name}: table cell vs bg gagal AA"
        assert contrast_ratio(p.table.cell_text, p.table.row_alt_bg) >= 4.5, f"{name}: table cell vs alt gagal AA"
        assert contrast_ratio(p.table.cell_text, p.table.row_hover_bg) >= 4.5, f"{name}: table cell vs hover gagal AA"
        # Warna pembanding netral
        assert contrast_ratio(p.benchmark_color, p.bg_page) >= 4.5, f"{name}: benchmark vs page gagal AA"

        css = build_theme_css(p)
        for token_sel in (
            "stDownloadButton",
            "stCheckbox",
            "stRadio",
            "-webkit-autofill",
            'div[data-baseweb="select"] > div > div',
            ".qb-table-wrap",
        ):
            assert token_sel in css, f"{name}: selector {token_sel} tidak ditemukan di CSS"

        # Uji render HTML tabel aman terhadap XSS & memuat tema aktif
        sample_df = pd.DataFrame([{"Col": "<script>alert(1)</script>", "Val": "Rp 1.000,00"}])
        html_tbl = build_themed_table_html(sample_df, p)
        assert f'data-qb-theme="{name}"' in html_tbl
        assert "<script>" not in html_tbl
        assert "&lt;script&gt;" in html_tbl


def test_tugas5_plotly_layout_and_neutral_benchmark():
    import plotly.graph_objects as go

    # 1. Perbaikan 12: palet Burgundy dihapus; uji layout memakai tema Dark
    burg = THEMES["dark"]

    # 2. Warna pembanding bersifat netral di semua tema
    for name, p in THEMES.items():
        h = p.benchmark_color.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        assert max(r, g, b) - min(r, g, b) <= 45, f"{name}: benchmark_color tidak netral ({p.benchmark_color})"

    # 3. style_figure mengatur automargin, title_standoff, dan legenda di bawah plot
    fig = go.Figure()
    fig.add_trace(go.Bar(name="A", x=["Konservatif", "Moderat"], y=[1.0, 2.0]))
    fig.add_trace(go.Bar(name="B", x=["Konservatif", "Moderat"], y=[1.5, 2.5]))
    style_figure(fig, burg, xaxis_title="Profil Risiko", yaxis_title="Imbal Hasil (%)", xaxis_type="category")
    assert fig.layout.xaxis.automargin is True
    assert fig.layout.yaxis.automargin is True
    assert fig.layout.xaxis.title.standoff >= 10
    assert fig.layout.yaxis.title.standoff >= 8
    assert fig.layout.legend.orientation == "h"
    assert fig.layout.legend.yref == "paper"
    assert fig.layout.legend.y < 0
