"""Sistem tema terpusat (Light bawaan dan Dark), tipografi, CSS Streamlit, tabel HTML bertema, dan palet Plotly.

Semua kombinasi teks dan latar dijaga agar memenuhi rasio kontras WCAG AA (>= 4.5:1),
termasuk kotak peringatan, input formulir, popover, tombol unduh, kontrol pilih,
tabel detail HTML, delta kartu KPI, dan lencana kesegaran data.
Seri warna grafik disusun harmonis per tema, ramah buta warna, dan dilengkapi pembeda bentuk/garis.
"""
from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from typing import Any

import pandas as pd
import plotly.graph_objects as go

# Perbaikan 9 butir 8: kontainer yang bisa menerima fokus (mis. <main data-testid="stMain" tabindex="0">
# di Streamlit 1.67) tetapi bukan kontrol; bingkai fokusnya disembunyikan.
NON_INTERACTIVE_FOCUS_SELECTORS = ",\n".join(
    f"{sel}:{state}"
    for sel in (
        "main",
        "section",
        '[data-testid="stMain"]',
        '[data-testid="stAppViewContainer"]',
        '[data-testid="stMainBlockContainer"]',
        '[data-testid="stSidebar"]',
        '[data-testid="stSidebarContent"]',
        '[data-testid="stVerticalBlock"]',
        '[data-testid="stHorizontalBlock"]',
        '[data-testid="stForm"]',
        '[data-testid="stTabPanel"]',
        '[role="tabpanel"]',
    )
    for state in ("focus", "focus-visible")
)


@dataclass(frozen=True)
class TypographyTokens:
    """Token tipografi terpusat: Sora untuk judul & angka KPI, Manrope untuk isi, tabel & grafik."""

    display_family: str = '"Sora", system-ui, -apple-system, "Segoe UI", sans-serif'
    body_family: str = '"Manrope", system-ui, -apple-system, "Segoe UI", sans-serif'
    google_fonts_url: str = (
        "https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700"
        "&family=Sora:wght@600;700;800&display=swap"
    )
    title_size: str = "1.7rem"
    title_weight: int = 700
    greeting_size: str = "1.08rem"
    brand_size: str = "1.52rem"
    brand_weight: int = 800
    kpi_size: str = "clamp(1.05rem, 11.5cqi, 1.72rem)"
    kpi_weight: int = 700
    kpi_label_size: str = "0.82rem"
    chart_title_size: str = "1.0rem"
    body_size: str = "0.92rem"
    table_size: str = "0.85rem"


TYPOGRAPHY = TypographyTokens()


@dataclass(frozen=True)
class AlertTokens:
    """Warna kotak peringatan (st.error/warning/info/success): latar, teks, dan garis tepi."""

    bg: str
    text: str
    border: str


@dataclass(frozen=True)
class InputTokens:
    """Warna kontrol input (TextInput, DateInput, Selectbox, MultiSelect, NumberInput, Popover)."""

    bg: str
    text: str
    border: str
    placeholder: str
    icon: str
    icon_bg: str
    popover_bg: str
    popover_hover: str
    tag_bg: str
    tag_text: str


@dataclass(frozen=True)
class ControlTokens:
    """Warna kontrol interaktif (stDownloadButton, stCheckbox, stRadio, stToggle)."""

    bg: str
    border: str
    checked_bg: str
    checked_icon: str
    download_bg: str
    download_text: str
    download_hover_bg: str
    download_border: str


@dataclass(frozen=True)
class TableTokens:
    """Warna tabel HTML bertema (header sticky, baris belang, hover, border)."""

    bg: str
    row_alt_bg: str
    row_hover_bg: str
    header_bg: str
    header_text: str
    cell_text: str
    border: str


@dataclass(frozen=True)
class DeltaTokens:
    """Warna lencana delta KPI (positif, negatif, netral) dengan kontras >= 4.5:1."""

    pos_bg: str
    pos_text: str
    neg_bg: str
    neg_text: str
    neu_bg: str
    neu_text: str


@dataclass(frozen=True)
class FreshnessTokens:
    """Warna lencana kesegaran data (hijau <=2h, kuning 3-7h, merah >7h) dengan kontras >= 4.5:1."""

    fresh_bg: str
    fresh_text: str
    fresh_dot: str
    warn_bg: str
    warn_text: str
    warn_dot: str
    crit_bg: str
    crit_text: str
    crit_dot: str


ALERT_KINDS: tuple[str, ...] = ("error", "warning", "info", "success")
MARKER_SYMBOLS: tuple[str, ...] = ("circle", "square", "diamond", "triangle-up", "cross", "x")
LINE_DASHES: tuple[str, ...] = ("solid", "dot", "dashdot", "longdash", "solid", "dot")


@dataclass(frozen=True)
class ThemePalette:
    key: str
    bg_page: str
    bg_card: str
    bg_hover: str
    bg_card_translucent: str
    text_primary: str
    text_muted: str
    accent_primary: str
    accent_secondary: str
    accent_on_primary: str
    benchmark_color: str
    border_color: str
    grid_color: str
    chart_sequence: tuple[str, ...]
    inputs: InputTokens
    controls: ControlTokens
    table: TableTokens
    deltas: DeltaTokens
    freshness: FreshnessTokens
    alerts: dict[str, AlertTokens] = field(default_factory=dict, hash=False, compare=False)


# Token kotak peringatan dibuat opak dan eksplisit. Semua pasangan teks/latar >= 4.5:1.
_ALERTS_LIGHT: dict[str, AlertTokens] = {
    "error": AlertTokens(bg="#FDECEC", text="#8A1C1C", border="#E5A3A3"),
    "warning": AlertTokens(bg="#FFF4E0", text="#6E4400", border="#E8C27A"),
    "info": AlertTokens(bg="#E8F1FC", text="#164A8F", border="#A9C6EE"),
    "success": AlertTokens(bg="#E7F6EC", text="#1D5B32", border="#9FD3B0"),
}
_ALERTS_DARK: dict[str, AlertTokens] = {
    "error": AlertTokens(bg="#3B1518", text="#FFCACA", border="#8A3138"),
    "warning": AlertTokens(bg="#3A2A0F", text="#FFE2A8", border="#7A5A1E"),
    "info": AlertTokens(bg="#10263F", text="#C8DEFF", border="#2C4F7C"),
    "success": AlertTokens(bg="#10301E", text="#BDEBCB", border="#2A6A42"),
}
_INPUTS_LIGHT = InputTokens(
    bg="#FFFFFF",
    text="#1B1F24",
    border="#B8C2CE",
    placeholder="#525D6A",
    icon="#374151",
    icon_bg="#FFFFFF",
    popover_bg="#FFFFFF",
    popover_hover="#EEF2F8",
    tag_bg="#E4ECF9",
    tag_text="#14448C",
)
_INPUTS_DARK = InputTokens(
    bg="#121722",
    text="#E8EAED",
    border="#3B465C",
    placeholder="#9AA3AF",
    icon="#CBD5E1",
    icon_bg="#121722",
    popover_bg="#1A1F2B",
    popover_hover="#283142",
    tag_bg="#1F3659",
    tag_text="#D8E8FF",
)
_CONTROLS_LIGHT = ControlTokens(
    bg="#FFFFFF",
    border="#59636E",
    checked_bg="#1F5FBF",
    checked_icon="#FFFFFF",
    download_bg="#1F5FBF",
    download_text="#FFFFFF",
    download_hover_bg="#184C9B",
    download_border="#1F5FBF",
)
_CONTROLS_DARK = ControlTokens(
    bg="#121722",
    border="#8B9BB4",
    checked_bg="#5B9DFF",
    checked_icon="#0E1117",
    download_bg="#5B9DFF",
    download_text="#0E1117",
    download_hover_bg="#7BB1FF",
    download_border="#5B9DFF",
)
_TABLE_LIGHT = TableTokens(
    bg="#FFFFFF",
    row_alt_bg="#F8FAFC",
    row_hover_bg="#EEF2F8",
    header_bg="#EEF2F6",
    header_text="#1B1F24",
    cell_text="#1B1F24",
    border="#D5DCE4",
)
_TABLE_DARK = TableTokens(
    bg="#121722",
    row_alt_bg="#171E2C",
    row_hover_bg="#222C3F",
    header_bg="#1E2636",
    header_text="#F1F5F9",
    cell_text="#E8EAED",
    border="#2D3648",
)
_DELTAS_LIGHT = DeltaTokens(
    pos_bg="#E7F6EC",
    pos_text="#166534",
    neg_bg="#FDECEC",
    neg_text="#991B1B",
    neu_bg="#EEF2F8",
    neu_text="#14448C",
)
_DELTAS_DARK = DeltaTokens(
    pos_bg="#10301E",
    pos_text="#86EFAC",
    neg_bg="#3B1518",
    neg_text="#FCA5A5",
    neu_bg="#1F3659",
    neu_text="#D8E8FF",
)
_FRESHNESS_LIGHT = FreshnessTokens(
    fresh_bg="#E7F6EC",
    fresh_text="#166534",
    fresh_dot="#16A34A",
    warn_bg="#FEF3C7",
    warn_text="#854D0E",
    warn_dot="#CA8A04",
    crit_bg="#FDECEC",
    crit_text="#991B1B",
    crit_dot="#DC2626",
)
_FRESHNESS_DARK = FreshnessTokens(
    fresh_bg="#10301E",
    fresh_text="#86EFAC",
    fresh_dot="#4ADE80",
    warn_bg="#3A2A0F",
    warn_text="#FDE68A",
    warn_dot="#FBBF24",
    crit_bg="#3B1518",
    crit_text="#FCA5A5",
    crit_dot="#F87171",
)

THEMES: dict[str, ThemePalette] = {
    "light": ThemePalette(
        key="light",
        bg_page="#FFFFFF",
        bg_card="#F4F5F7",
        bg_hover="#E8ECF2",
        bg_card_translucent="#F4F5F7",
        text_primary="#1B1F24",
        text_muted="#4B5563",
        accent_primary="#1F5FBF",
        accent_secondary="#6B7280",
        accent_on_primary="#FFFFFF",
        benchmark_color="#4B5563",
        border_color="#D5DCE4",
        grid_color="#E5E7EB",
        chart_sequence=(
            "#1F5FBF",
            "#D97706",
            "#0F766E",
            "#6D28D9",
            "#B45309",
            "#0369A1",
        ),
        inputs=_INPUTS_LIGHT,
        controls=_CONTROLS_LIGHT,
        table=_TABLE_LIGHT,
        deltas=_DELTAS_LIGHT,
        freshness=_FRESHNESS_LIGHT,
        alerts=_ALERTS_LIGHT,
    ),
    "dark": ThemePalette(
        key="dark",
        bg_page="#0E1117",
        bg_card="#1A1F2B",
        bg_hover="#252C3D",
        bg_card_translucent="#1A1F2B",
        text_primary="#E8EAED",
        text_muted="#9AA3AF",
        accent_primary="#5B9DFF",
        accent_secondary="#9AA3AF",
        accent_on_primary="#0E1117",
        benchmark_color="#94A3B8",
        border_color="#2D3648",
        grid_color="#283142",
        chart_sequence=(
            "#5B9DFF",
            "#F59E0B",
            "#2DD4BF",
            "#C084FC",
            "#FB923C",
            "#38BDF8",
        ),
        inputs=_INPUTS_DARK,
        controls=_CONTROLS_DARK,
        table=_TABLE_DARK,
        deltas=_DELTAS_DARK,
        freshness=_FRESHNESS_DARK,
        alerts=_ALERTS_DARK,
    ),
}

DEFAULT_THEME = "light"
THEME_COOKIE_NAME = "qb_theme"
STREAMLIT_THEME_KEY_PREFIX = "stActiveTheme-"
STREAMLIT_THEME_KEY_SUFFIX = "-v2"
THEME_PALETTE_STORAGE_KEY = "qb_theme_palette"


def build_early_theme_bg_css(palette: ThemePalette) -> str:
    """CSS latar tema minimal tanpa @import untuk disuntik paling awal guna menekan kedip saat refresh."""
    return (
        '<style id="qb-early-theme-bg">'
        "html, body, .stApp, [data-testid=\"stAppViewContainer\"], [data-testid=\"stMain\"] {"
        f"background-color: {palette.bg_page} !important;"
        f"color: {palette.text_primary} !important;"
        "}"
        "[data-testid=\"stSidebar\"], [data-testid=\"stSidebar\"] > div:first-child {"
        f"background-color: {palette.bg_card} !important;"
        "}"
        "[data-testid=\"stHeader\"] {"
        f"background-color: {palette.bg_page} !important;"
        f"color: {palette.text_primary} !important;"
        "}"
        "</style>"
    )


def apply_early_theme_bg(theme_name: str | None = None) -> ThemePalette:
    """Suntikkan CSS latar tema minimal seawal mungkin sebelum autentikasi dan komponen lain."""
    import streamlit as st

    chosen = theme_name or st.session_state.get("theme", DEFAULT_THEME)
    palette = get_palette(chosen)
    st.markdown(build_early_theme_bg_css(palette), unsafe_allow_html=True)
    return palette


def build_theme_cookie_script(theme_name: str, max_age_sec: int = 30 * 86400) -> str:
    """Simpan nama tema (non-sensitif) di cookie agar refresh halaman login/portal langsung memakai tema aktif."""
    safe = theme_name if theme_name in THEMES else DEFAULT_THEME
    cookie = f"{THEME_COOKIE_NAME}={safe}; Max-Age={int(max_age_sec)}; Path=/; SameSite=Strict"
    return f'<script>(function(){{var w = window.parent || window; w.document.cookie = "{cookie}";}})();</script>'


def build_theme_storage_script(theme_name: str) -> str:
    """Sinkronkan kunci tema Streamlit 1.67 (stActiveTheme-<path>-v2) & palet di localStorage agar fase boot cocok."""
    safe = theme_name if theme_name in THEMES else DEFAULT_THEME
    palette = get_palette(safe)
    st_mode = "Light" if safe == "light" else "Dark"
    palette_payload = json.dumps(
        {
            "theme": safe,
            "base": st_mode.lower(),
            "primaryColor": palette.accent_primary,
            "backgroundColor": palette.bg_page,
            "secondaryBackgroundColor": palette.bg_card,
            "textColor": palette.text_primary,
        },
        separators=(",", ":"),
    )
    st_mode_json = json.dumps(st_mode)
    return (
        "<script>(function(){"
        "try{"
        "var w=window.parent||window;"
        "var ls=w.localStorage;"
        "if(!ls){return;}"
        f"var p=(w.location&&w.location.pathname)||'/';"
        f"ls.setItem({json.dumps(STREAMLIT_THEME_KEY_PREFIX)}+p+{json.dumps(STREAMLIT_THEME_KEY_SUFFIX)},{json.dumps(st_mode_json)});"
        f"ls.setItem({json.dumps(THEME_PALETTE_STORAGE_KEY)},{json.dumps(palette_payload)});"
        "}catch(e){}"
        "})();</script>"
    )


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def relative_luminance(hex_color: str) -> float:
    r, g, b = _hex_to_rgb(hex_color)
    channels = []
    for c in (r, g, b):
        s = c / 255.0
        channels.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = relative_luminance(fg_hex)
    l2 = relative_luminance(bg_hex)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def get_palette(theme_name: str | None = None) -> ThemePalette:
    if theme_name and theme_name in THEMES:
        return THEMES[theme_name]
    return THEMES[DEFAULT_THEME]


def build_alert_css(palette: ThemePalette) -> str:
    """CSS kotak peringatan per jenis, opak dan eksplisit agar kontras terjaga di semua tema."""
    parts: list[str] = []
    for kind in ALERT_KINDS:
        tok = palette.alerts.get(kind)
        if tok is None:
            continue
        cap = kind.capitalize()
        content = f'[data-testid="stAlertContent{cap}"]'
        parts.append(
            f'[data-testid="stAlertContainer"]:has({content}) {{\n'
            f"    background-color: {tok.bg} !important;\n"
            f"    border: 1px solid {tok.border} !important;\n"
            f"    color: {tok.text} !important;\n"
            f"}}\n"
            f"{content} {{\n"
            f"    background-color: {tok.bg} !important;\n"
            f"    color: {tok.text} !important;\n"
            f"}}\n"
            f"{content} *, {content} svg {{\n"
            f"    color: {tok.text} !important;\n"
            f"    fill: currentColor;\n"
            f"}}\n"
        )
    return "\n".join(parts)


def build_input_css(palette: ThemePalette) -> str:
    """CSS eksplisit untuk semua input, sandi/autofill, tanggal, selectbox, multiselect, chevron, dan kalender."""
    inp = palette.inputs
    return f"""
[data-testid="stTextInput"] [data-testid="stTextInputRootElement"],
[data-testid="stTextInput"] div[data-baseweb="input"],
[data-testid="stTextInput"] div[data-baseweb="base-input"],
[data-testid="stDateInputField"],
[data-testid="stNumberInput"] div[data-baseweb="input"],
[data-testid="stNumberInput"] div[data-baseweb="base-input"],
[data-testid="stSelectbox"] .react-aria-ComboBox > div,
[data-testid="stMultiSelect"] .react-aria-ComboBox > div,
[data-testid="stSelectbox"] div[data-baseweb="select"] > div,
[data-testid="stMultiSelect"] div[data-baseweb="select"] > div,
div[data-baseweb="select"] > div,
div[data-baseweb="input"] > div,
div[data-baseweb="base-input"] {{
    background-color: {inp.bg} !important;
    color: {inp.text} !important;
    border: 1px solid {inp.border} !important;
    border-color: {inp.border} !important;
    -webkit-text-fill-color: {inp.text} !important;
    border-radius: 8px !important;
}}

/* Tugas 2: Fokus dan kontainer react-aria ComboBox (Streamlit 1.67) untuk Selectbox & MultiSelect */
[data-testid="stSelectbox"] .react-aria-ComboBox > div[data-focus-within],
[data-testid="stSelectbox"] .react-aria-ComboBox > div:focus-within,
[data-testid="stMultiSelect"] .react-aria-ComboBox > div[data-focus-within],
[data-testid="stMultiSelect"] .react-aria-ComboBox > div:focus-within {{
    border-color: {palette.accent_primary} !important;
    box-shadow: 0 0 0 1px {palette.accent_primary} !important;
}}

[data-testid="stSelectbox"] .react-aria-ComboBox > div,
[data-testid="stSelectbox"] div[data-baseweb="select"] > div {{
    min-height: 2.45rem !important;
    height: auto !important;
}}

[data-testid="stMultiSelect"] .react-aria-ComboBox > div,
[data-testid="stMultiSelect"] div[data-baseweb="select"] > div {{
    min-height: 2.5rem !important;
    height: auto !important;
    max-height: none !important;
    overflow: visible !important;
}}

[data-testid="stSelectbox"] .react-aria-ComboBox > div > div,
[data-testid="stMultiSelect"] .react-aria-ComboBox > div > div,
[data-testid="stMultiSelect"] [data-testid="stMultiSelectTagsContainer"],
[data-testid="stSelectbox"] div[data-baseweb="select"] > div > div,
[data-testid="stSelectbox"] div[data-baseweb="select"] > div > div > div,
[data-testid="stMultiSelect"] div[data-baseweb="select"] > div > div,
[data-testid="stMultiSelect"] div[data-baseweb="select"] > div > div > div,
div[data-baseweb="select"] > div > div,
div[data-baseweb="select"] > div > div:last-child,
div[data-baseweb="select"] [data-baseweb="icon"],
div[data-baseweb="select"] [role="combobox"],
[data-testid="stSelectboxIcon"] {{
    background-color: {inp.icon_bg} !important;
    color: {inp.text} !important;
}}

[data-testid="stSelectbox"] .react-aria-ComboBox button,
[data-testid="stSelectbox"] .react-aria-ComboBox button[aria-label="Open"],
[data-testid="stSelectbox"] .react-aria-ComboBox button[aria-label="Clear value"],
[data-testid="stMultiSelect"] .react-aria-ComboBox button,
[data-testid="stMultiSelect"] .react-aria-ComboBox button[aria-label="Open"],
[data-testid="stMultiSelect"] .react-aria-ComboBox button[aria-label="Clear all"] {{
    background-color: {inp.icon_bg} !important;
    color: {inp.icon} !important;
    border: none !important;
}}

[data-testid="stSelectbox"] .react-aria-ComboBox button svg,
[data-testid="stMultiSelect"] .react-aria-ComboBox button svg {{
    color: {inp.icon} !important;
    fill: {inp.icon} !important;
}}

/* Tugas 3: Tag multiselect Streamlit 1.67 membungkus tanpa memotong label */
[data-testid="stMultiSelect"] [data-testid="stMultiSelectTagsContainer"] {{
    background-color: transparent !important;
    flex-wrap: wrap !important;
    overflow-x: visible !important;
    overflow-y: visible !important;
    gap: 0.28rem !important;
    padding: 0.25rem 0.35rem !important;
}}

[data-testid="stMultiSelect"] [data-tag],
span[data-baseweb="tag"] {{
    background-color: {inp.tag_bg} !important;
    color: {inp.tag_text} !important;
    border: 1px solid {palette.accent_primary} !important;
    max-width: none !important;
    height: auto !important;
    min-height: 1.65rem !important;
    padding: 0.15rem 0.5rem !important;
    white-space: normal !important;
    overflow: visible !important;
    flex-shrink: 0 !important;
}}

[data-testid="stMultiSelect"] [data-tag] span,
[data-testid="stMultiSelect"] [data-tag] button,
[data-testid="stMultiSelect"] [data-tag] svg,
span[data-baseweb="tag"] span,
span[data-baseweb="tag"] svg {{
    color: {inp.tag_text} !important;
    fill: {inp.tag_text} !important;
    background-color: transparent !important;
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
    max-width: none !important;
}}

/* Perbaikan 9 butir 4 (DOM Streamlit 1.67: span[data-tag] > span[title] + button > svg di dalam
   .react-aria-ComboBox): kontainer ComboBox mewariskan -webkit-text-fill-color terang dan aturan
   'ComboBox button svg' mewarnai ikon ✕ dengan aksen. Paksa teks & ikon tag memakai tag_text. */
[data-testid="stMultiSelect"] .react-aria-ComboBox [data-tag],
[data-testid="stMultiSelect"] .react-aria-ComboBox [data-tag] span,
[data-testid="stMultiSelect"] .react-aria-ComboBox [data-tag] button {{
    color: {inp.tag_text} !important;
    -webkit-text-fill-color: {inp.tag_text} !important;
}}
[data-testid="stMultiSelect"] .react-aria-ComboBox [data-tag] button svg,
[data-testid="stMultiSelect"] .react-aria-ComboBox [data-tag] button svg path {{
    color: {inp.tag_text} !important;
    stroke: {inp.tag_text} !important;
}}

/* A3: Izinkan teks panjang di dropdown membungkus rapi tanpa ellipsis */
[data-testid="stSelectbox"] div[data-baseweb="select"] span,
[data-testid="stSelectbox"] div[data-baseweb="select"] div[value],
[data-testid="stSelectbox"] div[data-baseweb="select"] > div > div:first-child,
[role="option"],
ul[data-baseweb="menu"] li {{
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
    line-height: 1.3 !important;
}}

/* Samakan tampilan input sandi dengan input teks biasa (termasuk cegah blok abu-abu autofill browser) */
[data-testid="stTextInput"] input,
[data-testid="stTextInput"] input[type="password"],
[data-testid="stDateInput"] input,
[data-testid="stNumberInput"] input,
[data-testid="stSelectbox"] input,
[data-testid="stMultiSelect"] input,
div[data-baseweb="input"] input,
div[data-baseweb="base-input"] input {{
    background-color: {inp.bg} !important;
    color: {inp.text} !important;
    caret-color: {inp.text} !important;
    -webkit-text-fill-color: {inp.text} !important;
    box-shadow: none !important;
}}

[data-testid="stTextInput"] input:-webkit-autofill,
[data-testid="stTextInput"] input:-webkit-autofill:hover,
[data-testid="stTextInput"] input:-webkit-autofill:focus,
[data-testid="stTextInput"] input:-webkit-autofill:active,
input:-webkit-autofill,
input:-webkit-autofill:hover,
input:-webkit-autofill:focus {{
    -webkit-box-shadow: 0 0 0 1000px {inp.bg} inset !important;
    box-shadow: 0 0 0 1000px {inp.bg} inset !important;
    background-color: {inp.bg} !important;
    color: {inp.text} !important;
    -webkit-text-fill-color: {inp.text} !important;
    caret-color: {inp.text} !important;
    transition: background-color 9999s ease-in-out 0s !important;
}}

[data-testid="stDateInputField"] {{
    border: 1px solid {inp.border} !important;
    border-radius: 8px !important;
}}

/* Perbaikan 12b F-04: baris filter periode. Bila wadahnya sempit (mis. 1024 px dengan sidebar
   terbuka), tombol rentang cepat memakai satu baris penuh dan kedua input tanggal berbagi baris
   berikutnya sehingga teks '2026 / 11 / 30' tampil utuh di samping ikon kalender. */
[data-testid="stLayoutWrapper"]:has(> [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] [data-testid="stDateInput"]) {{
    container-type: inline-size;
    container-name: qbperiod;
}}

[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stDateInput"]) > [data-testid="stColumn"]:has([data-testid="stDateInput"]) {{
    min-width: 9.75rem;
}}

@container qbperiod (max-width: 700px) {{
    [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stDateInput"]) > [data-testid="stColumn"]:not(:has([data-testid="stDateInput"])) {{
        flex: 1 1 100% !important;
    }}
    [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stDateInput"]) > [data-testid="stColumn"]:has([data-testid="stDateInput"]) {{
        flex: 1 1 calc(50% - 1rem) !important;
    }}
}}

[data-testid="stDateInputFieldsScroller"],
[data-testid="stDateInputFieldsScroller"] *,
[data-testid="stDateInputField"] input,
[data-testid="stDateInputField"] span,
[data-testid="stDateInputField"] div {{
    background-color: transparent !important;
    color: {inp.text} !important;
    -webkit-text-fill-color: {inp.text} !important;
}}

[data-testid="stTextInput"] input::placeholder,
[data-testid="stDateInput"] input::placeholder,
[data-testid="stNumberInput"] input::placeholder,
div[data-baseweb="input"] input::placeholder {{
    color: {inp.placeholder} !important;
    opacity: 1 !important;
    -webkit-text-fill-color: {inp.placeholder} !important;
}}

[data-testid="stSelectbox"] span,
[data-testid="stSelectbox"] div[value],
[data-testid="stMultiSelect"] span {{
    color: {inp.text} !important;
}}

[data-testid="stTextInput"] button,
[data-testid="stTextInputClearButton"],
[data-testid="stDateInput"] button,
[data-testid="stDateInputCalendarButton"],
[data-testid="stDateInputClearButton"],
[data-testid="stNumberInput"] button,
[data-testid="stSelectbox"] button,
[data-testid="stSelectboxIcon"],
[data-testid="stMultiSelect"] button {{
    background-color: transparent !important;
    border-color: transparent !important;
    color: {inp.icon} !important;
}}

[data-testid="stTextInput"] button svg,
[data-testid="stTextInputClearButton"] svg,
[data-testid="stDateInput"] button svg,
[data-testid="stDateInputCalendarButton"] svg,
[data-testid="stDateInputClearButton"] svg,
[data-testid="stNumberInput"] button svg,
[data-testid="stSelectbox"] svg,
[data-testid="stSelectboxIcon"] svg,
[data-testid="stMultiSelect"] svg,
[data-testid="stDateInput"] svg,
[data-testid="stTextInput"] svg,
[data-testid="stNumberInput"] svg,
div[data-baseweb="select"] svg {{
    color: {inp.icon} !important;
    fill: {inp.icon} !important;
}}

/* A2: Popover, listbox dropdown (react-aria + BaseWeb), kalender, dan tooltip bertema (Tugas 2 & 4) */
div[data-baseweb="popover"],
div[data-baseweb="popover"] > div,
.react-aria-Popover,
.react-aria-ListBox,
[data-testid="stPopoverBody"],
[data-testid="stTooltipContent"],
.stTooltipContent,
[role="tooltip"] > div,
ul[data-baseweb="menu"],
[role="listbox"],
[data-testid="stSelectboxVirtualDropdown"],
[data-testid="stMultiSelectDropdown"],
[data-testid="stDateInputCalendar"],
[data-testid="stDateInputHeaderPickerPopover"],
[data-testid="stDateInputQuickSelectPopover"],
[data-testid="stDateInputQuickSelect"],
[data-baseweb="calendar"],
[data-baseweb="datepicker"] {{
    background-color: {inp.popover_bg} !important;
    color: {inp.text} !important;
    border: 1px solid {inp.border} !important;
}}

[data-testid="stPopoverBody"] *,
[data-testid="stTooltipContent"] *,
.stTooltipContent * {{
    color: {inp.text} !important;
}}

[role="option"],
.react-aria-ListBoxItem,
ul[data-baseweb="menu"] li,
[data-testid="stDateInputCalendar"] button,
[data-testid="stDateInputCalendar"] div,
[data-testid="stDateInputCalendar"] span,
[data-baseweb="calendar"] button,
[data-baseweb="calendar"] div {{
    background-color: {inp.popover_bg} !important;
    color: {inp.text} !important;
}}

[data-testid="stDateInputCalendar"] svg,
[data-baseweb="calendar"] svg {{
    color: {inp.icon} !important;
    fill: {inp.icon} !important;
}}

[role="option"]:hover,
[role="option"][aria-selected="true"],
[role="option"][data-focused],
[role="option"][data-hovered],
.react-aria-ListBoxItem:hover,
.react-aria-ListBoxItem[data-focused],
.react-aria-ListBoxItem[data-hovered],
.react-aria-ListBoxItem[data-selected],
ul[data-baseweb="menu"] li:hover,
[data-testid="stDateInputCalendar"] button:hover {{
    background-color: {inp.popover_hover} !important;
    color: {inp.text} !important;
}}

[data-testid="stDateInputCalendar"] button[aria-selected="true"],
[data-testid="stDateInputCalendar"] button[aria-pressed="true"] {{
    background-color: {palette.accent_primary} !important;
    color: {palette.accent_on_primary} !important;
    border-radius: 6px !important;
}}

/* Perbaikan 10 butir 8a: teks "No results" pada panel dropdown multiselect/selectbox (react-aria & BaseWeb) */
[role="listbox"][data-empty="true"],
[role="listbox"][data-empty="true"] [role="option"],
[role="listbox"][data-empty="true"] *,
.react-aria-ListBox[data-empty="true"] *,
[data-testid="stMultiSelectDropdown"] [data-empty="true"] *,
[data-baseweb="menu"] [aria-disabled="true"],
[data-baseweb="menu"] [aria-disabled="true"] * {{
    color: {palette.text_muted} !important;
    -webkit-text-fill-color: {palette.text_muted} !important;
    opacity: 1 !important;
}}

/* Perbaikan 10 butir 2: sembunyikan petunjuk "Press Enter to submit form" di kolom form */
[data-testid="InputInstructions"] {{
    display: none !important;
}}
"""


def build_control_css(palette: ThemePalette) -> str:
    """CSS kontrol interaktif: tombol, checkbox, radio, toggle, popover, tabs, dan sidebar collapse."""
    ctrl = palette.controls
    return f"""
/* A2: Aksen bawaan browser mengikuti aksen tema */
:root, .stApp, input, select, textarea, button {{
    accent-color: {palette.accent_primary} !important;
}}

/* Tombol Primary, Form Submit Primary, dan Tombol Unduh CSV */
[data-testid="stDownloadButton"] button,
.stDownloadButton button,
.stButton > button[kind="primary"],
button[data-testid="stBaseButton-primary"],
[data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"],
button[data-testid="stBaseButton-primaryFormSubmit"] {{
    background-color: {palette.accent_primary} !important;
    color: {palette.accent_on_primary} !important;
    border: 1px solid {palette.accent_primary} !important;
    font-weight: 600 !important;
    border-radius: 9px !important;
    transition: background-color 180ms ease, transform 180ms ease, border-color 180ms ease !important;
}}

[data-testid="stDownloadButton"] button *,
.stDownloadButton button *,
.stButton > button[kind="primary"] *,
button[data-testid="stBaseButton-primary"] *,
[data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"] *,
button[data-testid="stBaseButton-primaryFormSubmit"] * {{
    color: {palette.accent_on_primary} !important;
    fill: {palette.accent_on_primary} !important;
}}

[data-testid="stDownloadButton"] button:hover,
.stDownloadButton button:hover,
.stButton > button[kind="primary"]:hover,
button[data-testid="stBaseButton-primary"]:hover,
[data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"]:hover,
button[data-testid="stBaseButton-primaryFormSubmit"]:hover {{
    background-color: {ctrl.download_hover_bg} !important;
    border-color: {palette.accent_primary} !important;
    color: {palette.accent_on_primary} !important;
}}

[data-testid="stDownloadButton"] button:hover *,
.stDownloadButton button:hover *,
.stButton > button[kind="primary"]:hover *,
button[data-testid="stBaseButton-primary"]:hover *,
[data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"]:hover *,
button[data-testid="stBaseButton-primaryFormSubmit"]:hover * {{
    color: {palette.accent_on_primary} !important;
    fill: {palette.accent_on_primary} !important;
}}

[data-testid="stDownloadButton"] button:focus-visible,
.stDownloadButton button:focus-visible,
.stButton > button[kind="primary"]:focus-visible,
button[data-testid="stBaseButton-primary"]:focus-visible,
[data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"]:focus-visible,
button[data-testid="stBaseButton-primaryFormSubmit"]:focus-visible {{
    outline: 2px solid {palette.accent_primary} !important;
    outline-offset: 2px !important;
}}

[data-testid="stDownloadButton"] button:disabled,
.stDownloadButton button:disabled,
.stButton > button[kind="primary"]:disabled,
button[data-testid="stBaseButton-primary"]:disabled,
[data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"]:disabled,
button[data-testid="stBaseButton-primaryFormSubmit"]:disabled {{
    opacity: 0.55 !important;
    cursor: not-allowed !important;
    transform: none !important;
}}

.stButton > button[kind="secondary"],
button[data-testid="stBaseButton-secondary"],
[data-testid="stPopover"] button {{
    background-color: {palette.bg_card} !important;
    color: {palette.text_primary} !important;
    border: 1px solid {palette.border_color} !important;
    border-radius: 9px !important;
    transition: background-color 180ms ease, border-color 180ms ease, transform 180ms ease !important;
}}

.stButton > button[kind="secondary"] *,
button[data-testid="stBaseButton-secondary"] *,
[data-testid="stPopover"] button * {{
    color: {palette.text_primary} !important;
    fill: {palette.text_primary} !important;
}}

.stButton > button[kind="secondary"]:hover,
button[data-testid="stBaseButton-secondary"]:hover,
[data-testid="stPopover"] button:hover {{
    background-color: {palette.bg_hover} !important;
    border-color: {palette.accent_primary} !important;
}}

/* B4: Navigasi Sidebar berikon dengan pil aktif berwarna aksen */
[data-testid="stSidebar"] .stButton > button[kind="secondary"],
[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"] {{
    background-color: transparent !important;
    border: 1px solid transparent !important;
    justify-content: flex-start !important;
    text-align: left !important;
    padding: 0.48rem 0.72rem !important;
    border-radius: 10px !important;
    font-weight: 500 !important;
    transition: background-color 180ms ease, transform 180ms ease, border-color 180ms ease !important;
}}

[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover,
[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"]:hover {{
    background-color: {palette.bg_hover} !important;
    border-color: {palette.border_color} !important;
}}

[data-testid="stSidebar"] .stButton > button[kind="primary"],
[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] {{
    background-color: {palette.accent_primary} !important;
    color: {palette.accent_on_primary} !important;
    border: 1px solid {palette.accent_primary} !important;
    justify-content: flex-start !important;
    text-align: left !important;
    padding: 0.5rem 0.75rem !important;
    border-radius: 10px !important;
    font-weight: 700 !important;
}}

[data-testid="stSidebar"] .stButton > button[kind="primary"] *,
[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] * {{
    color: {palette.accent_on_primary} !important;
    fill: {palette.accent_on_primary} !important;
}}

/* A1 & A2 & Tugas 3: Checkbox & Toggle (DOM nyata Streamlit 1.67: data-rac + role="switch" + BaseWeb fallback) */
[data-testid="stCheckbox"] label {{
    align-items: flex-start !important;
    gap: 0.45rem !important;
}}

/* Checkbox (bukan switch/toggle) */
[data-testid="stCheckbox"] label:has(input[type="checkbox"]:not([role="switch"])) > div:first-of-type,
[data-testid="stCheckbox"] label.react-aria-CheckboxButton > div:first-of-type,
[data-testid="stCheckbox"] [data-baseweb="checkbox"] > span:first-of-type {{
    background-color: {ctrl.bg} !important;
    border: 1.5px solid {ctrl.border} !important;
    flex-shrink: 0 !important;
    margin-top: 0.12rem !important;
    transition: background-color 150ms ease, border-color 150ms ease !important;
}}

[data-testid="stCheckbox"] label:has(input[type="checkbox"]:not([role="switch"]):checked) > div:first-of-type,
[data-testid="stCheckbox"] label.react-aria-CheckboxButton[data-selected] > div:first-of-type,
[data-testid="stCheckbox"] [data-baseweb="checkbox"]:has(input:checked) > span:first-of-type {{
    background-color: {ctrl.checked_bg} !important;
    border-color: {ctrl.checked_bg} !important;
}}

/* Hanya centang SVG di dalam kotak checkbox (jangan pernah mengenai ikon bantuan '?' di stTooltipHoverTarget) */
[data-testid="stCheckbox"] label:has(input[type="checkbox"]:not([role="switch"]):checked) > div:first-of-type svg,
[data-testid="stCheckbox"] label.react-aria-CheckboxButton[data-selected] > div:first-of-type svg {{
    color: {ctrl.checked_icon} !important;
    stroke: {ctrl.checked_icon} !important;
    fill: none !important;
}}

[data-testid="stCheckbox"] [data-testid="stWidgetLabel"],
[data-testid="stCheckbox"] [data-testid="stWidgetLabel"] p,
[data-testid="stCheckbox"] [data-testid="stMarkdownContainer"],
[data-testid="stCheckbox"] [data-testid="stMarkdownContainer"] p {{
    color: {palette.text_primary} !important;
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
    line-height: 1.35 !important;
}}

/* A1 & A2: Radio tidak terpilih kosong bergaris tepi terang (bukan putih penuh), terpilih memakai aksen */
[data-testid="stRadio"] label:has(input[type="radio"]) > div:first-of-type,
[data-testid="stRadio"] label.react-aria-RadioButton > div:first-of-type,
[data-testid="stRadio"] label[data-baseweb="radio"] > div:first-child,
[data-testid="stRadio"] [data-baseweb="radio"] > div:first-child {{
    background-color: {ctrl.bg} !important;
    border: 2px solid {ctrl.border} !important;
    box-shadow: none !important;
}}

[data-testid="stRadio"] label:has(input[type="radio"]) > div:first-of-type > div,
[data-testid="stRadio"] label.react-aria-RadioButton > div:first-of-type > div,
[data-testid="stRadio"] label[data-baseweb="radio"] > div:first-child > div,
[data-testid="stRadio"] [data-baseweb="radio"] > div:first-child > div {{
    background-color: transparent !important;
}}

[data-testid="stRadio"] label:has(input[type="radio"]:checked) > div:first-of-type,
[data-testid="stRadio"] label.react-aria-RadioButton[data-selected] > div:first-of-type,
[data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) > div:first-child,
[data-testid="stRadio"] [data-baseweb="radio"]:has(input:checked) > div:first-child {{
    background-color: {ctrl.checked_bg} !important;
    border-color: {ctrl.checked_bg} !important;
}}

[data-testid="stRadio"] label:has(input[type="radio"]:checked) > div:first-of-type > div,
[data-testid="stRadio"] label.react-aria-RadioButton[data-selected] > div:first-of-type > div,
[data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) > div:first-child > div,
[data-testid="stRadio"] [data-baseweb="radio"]:has(input:checked) > div:first-child > div {{
    background-color: {ctrl.checked_icon} !important;
}}

[data-testid="stRadio"] label p,
[data-testid="stRadio"] label span:not([data-testid="stIconMaterial"]) {{
    color: {palette.text_primary} !important;
}}

/* Tugas 3: Toggle (st.toggle di Streamlit 1.67: stCheckbox + input[role="switch"]) */
[data-testid="stCheckbox"] label:has(input[role="switch"]) > div:first-of-type,
[data-testid="stCheckbox"].react-aria-SwitchField label.react-aria-SwitchButton > div:first-of-type,
[data-testid="stToggle"] [data-baseweb="checkbox"] > div:first-child,
[data-testid="stToggle"] label > div:first-of-type {{
    background-color: {ctrl.bg} !important;
    border: 1.5px solid {ctrl.border} !important;
    transition: background-color 150ms ease, border-color 150ms ease !important;
}}

[data-testid="stCheckbox"] label:has(input[role="switch"]) > div:first-of-type > div,
[data-testid="stCheckbox"].react-aria-SwitchField label.react-aria-SwitchButton > div:first-of-type > div,
[data-testid="stToggle"] [data-baseweb="checkbox"] > div:first-child > div,
[data-testid="stToggle"] label > div:first-of-type > div {{
    background-color: {ctrl.border} !important;
}}

[data-testid="stCheckbox"][data-selected="true"] label:has(input[role="switch"]) > div:first-of-type,
[data-testid="stCheckbox"] label:has(input[role="switch"]:checked) > div:first-of-type,
[data-testid="stCheckbox"].react-aria-SwitchField[data-selected] label.react-aria-SwitchButton > div:first-of-type,
[data-testid="stToggle"] [data-baseweb="checkbox"]:has(input:checked) > div:first-child,
[data-testid="stToggle"] label:has(input:checked) > div:first-of-type {{
    background-color: {ctrl.checked_bg} !important;
    border-color: {ctrl.checked_bg} !important;
}}

[data-testid="stCheckbox"][data-selected="true"] label:has(input[role="switch"]) > div:first-of-type > div,
[data-testid="stCheckbox"] label:has(input[role="switch"]:checked) > div:first-of-type > div,
[data-testid="stCheckbox"].react-aria-SwitchField[data-selected] label.react-aria-SwitchButton > div:first-of-type > div,
[data-testid="stToggle"] [data-baseweb="checkbox"]:has(input:checked) > div:first-child > div,
[data-testid="stToggle"] label:has(input:checked) > div:first-of-type > div {{
    background-color: {ctrl.checked_icon} !important;
}}

/* Tabs (B5) */
[data-testid="stTabs"] button[role="tab"] {{
    color: {palette.text_muted} !important;
    font-weight: 600 !important;
    border-radius: 8px 8px 0 0 !important;
    transition: color 150ms ease, background-color 150ms ease !important;
}}

[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{
    color: {palette.accent_primary} !important;
    border-bottom-color: {palette.accent_primary} !important;
}}

[data-testid="stTabs"] [data-baseweb="tab-highlight"] {{
    background-color: {palette.accent_primary} !important;
}}

/* B4 & Perbaikan 8 Tugas 2: Tombol lipat ("<<") dan buka (">>") sidebar + ikon header selalu kontras >=3:1 */
[data-testid="stSidebarHeader"],
[data-testid="stSidebarCollapseButton"],
[data-testid="collapsedControl"],
[data-testid="stExpandSidebarButton"] {{
    visibility: visible !important;
    opacity: 1 !important;
    display: flex !important;
}}

[data-testid="stSidebarCollapseButton"] button,
[data-testid="collapsedControl"] button,
[data-testid="stExpandSidebarButton"],
[data-testid="stExpandSidebarButton"] button {{
    background-color: {palette.bg_card} !important;
    border: 1px solid {palette.border_color} !important;
    border-radius: 8px !important;
    color: {palette.text_primary} !important;
}}

[data-testid="stSidebarCollapseButton"] button:hover,
[data-testid="collapsedControl"] button:hover,
[data-testid="stExpandSidebarButton"]:hover,
[data-testid="stExpandSidebarButton"] button:hover {{
    background-color: {palette.bg_hover} !important;
    border-color: {palette.accent_primary} !important;
}}

/* Streamlit 1.67 memakai span[data-testid="stIconMaterial"] (bukan svg) dengan warna fadedText60 bawaan light */
[data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"],
[data-testid="stSidebarCollapseButton"] button span,
[data-testid="stSidebarCollapseButton"] svg,
[data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"],
[data-testid="stExpandSidebarButton"] span,
[data-testid="stExpandSidebarButton"] svg,
[data-testid="collapsedControl"] [data-testid="stIconMaterial"],
[data-testid="collapsedControl"] span,
[data-testid="collapsedControl"] svg,
[data-testid="stHeader"] button,
[data-testid="stHeader"] button [data-testid="stIconMaterial"],
[data-testid="stHeader"] button span,
[data-testid="stHeader"] svg,
[data-testid="stToolbar"] [data-testid="stIconMaterial"],
[data-testid="stToolbar"] svg {{
    color: {palette.text_primary} !important;
    fill: {palette.text_primary} !important;
    opacity: 1 !important;
}}

[data-testid="stSidebarCollapseButton"] button:hover [data-testid="stIconMaterial"],
[data-testid="stExpandSidebarButton"]:hover [data-testid="stIconMaterial"],
[data-testid="stHeader"] button:hover [data-testid="stIconMaterial"] {{
    color: {palette.accent_primary} !important;
}}

/* Tugas 3: Ikon bantuan '?' (stroke SVG) jelas terbaca di Light dan Dark */
[data-testid="stCheckbox"] [data-testid="stTooltipHoverTarget"] svg,
[data-testid="stTooltipIcon"] svg,
[data-testid="stTooltipHoverTarget"] svg,
.stTooltipHoverTarget svg {{
    color: {palette.text_muted} !important;
    stroke: {palette.text_muted} !important;
    fill: none !important;
    opacity: 1 !important;
}}

[data-testid="stCheckbox"] [data-testid="stTooltipHoverTarget"]:hover svg,
[data-testid="stTooltipIcon"]:hover svg,
[data-testid="stTooltipHoverTarget"]:hover svg,
.stTooltipHoverTarget:hover svg {{
    color: {palette.accent_primary} !important;
    stroke: {palette.accent_primary} !important;
}}

/* B8: Fokus keyboard terlihat jelas di semua kontrol */
button:focus-visible,
input:focus-visible,
select:focus-visible,
textarea:focus-visible,
[role="tab"]:focus-visible,
[role="combobox"]:focus-visible,
[tabindex]:focus-visible {{
    outline: 2px solid {palette.accent_primary} !important;
    outline-offset: 2px !important;
}}

/* Perbaikan 9 butir 8: kontainer non-interaktif (stMain tabindex=0, section, blok) tanpa bingkai fokus;
   kontrol (input, tombol, tab, combobox, tag) tetap memakai aturan fokus di atas. */
{NON_INTERACTIVE_FOCUS_SELECTORS} {{
    outline: none !important;
    box-shadow: none !important;
}}

[data-testid="stVerticalBlockBorderWrapper"] {{
    border-color: {palette.border_color} !important;
    background-color: {palette.bg_card_translucent} !important;
    border-radius: 12px !important;
}}

hr, [data-testid="stDivider"] {{
    border-color: {palette.border_color} !important;
}}
"""


def build_table_css(palette: ThemePalette) -> str:
    """CSS tabel HTML bertema dengan header sticky, scroll horizontal, baris belang, tanggal nowrap."""
    tbl = palette.table
    return f"""
.qb-table-wrap {{
    width: 100%;
    overflow: auto;
    border: 1px solid {tbl.border};
    border-radius: 10px;
    background-color: {tbl.bg};
    margin: 0.35rem 0 0.65rem 0;
    position: relative;
    z-index: 2;
}}

table.qb-table {{
    width: 100%;
    border-collapse: separate;
    border-spacing: 0;
    font-family: {TYPOGRAPHY.body_family};
    font-size: {TYPOGRAPHY.table_size};
    line-height: 1.38;
    background-color: {tbl.bg};
    color: {tbl.cell_text};
}}

table.qb-table thead th {{
    position: sticky;
    top: 0;
    z-index: 3;
    background-color: {tbl.header_bg} !important;
    color: {tbl.header_text} !important;
    font-weight: 700;
    text-align: left;
    padding: 0.58rem 0.78rem;
    border-bottom: 2px solid {tbl.border};
    white-space: normal;
    vertical-align: bottom;
}}

table.qb-table tbody td {{
    padding: 0.48rem 0.78rem;
    border-bottom: 1px solid {tbl.border};
    color: {tbl.cell_text} !important;
    background-color: {tbl.bg};
    vertical-align: top;
}}

table.qb-table tbody tr:nth-child(even) td {{
    background-color: {tbl.row_alt_bg};
}}

table.qb-table tbody tr:hover td {{
    background-color: {tbl.row_hover_bg};
}}

table.qb-table th.qb-num,
table.qb-table td.qb-num {{
    text-align: right;
    font-variant-numeric: tabular-nums;
}}
table.qb-table td.qb-num {{
    white-space: nowrap;
}}

/* Perbaikan 13 B5: judul kolom membungkus. Bila tabel tetap lebih lebar dari wadah, teks petunjuk dan
   bayangan di tepi kanan tampil; bayangan hilang setelah digeser sampai kolom terakhir. Browser tanpa
   scroll-state container query selalu menampilkan keduanya pada tabel berkolom banyak. */
.qb-table-wrap[data-wide] {{
    container-type: scroll-state;
}}
.qb-table-inner {{
    width: min-content;
    min-width: 100%;
}}
.qb-scroll-hint {{
    position: sticky;
    left: 0;
    width: fit-content;
    font-size: 0.78rem;
    font-weight: 600;
    padding: 0.3rem 0.78rem;
    white-space: nowrap;
    color: {palette.text_muted} !important;
}}
.qb-scroll-shade {{
    position: sticky;
    top: 0;
    right: 0;
    width: 28px;
    height: 0;
    margin-left: auto;
    z-index: 4;
    pointer-events: none;
}}
.qb-scroll-shade > div {{
    background: linear-gradient(to right, transparent, {palette.text_muted}80);
}}
@supports (container-type: scroll-state) {{
    .qb-scroll-hint,
    .qb-scroll-shade {{
        display: none;
    }}
    @container scroll-state(scrollable: x) {{
        .qb-scroll-hint {{
            display: block;
        }}
    }}
    @container scroll-state(scrollable: right) {{
        .qb-scroll-shade {{
            display: block;
        }}
    }}
}}

table.qb-table th.qb-date,
table.qb-table td.qb-date {{
    white-space: nowrap !important;
    font-variant-numeric: tabular-nums;
}}

/* Perbaikan 12b F-05: tabel metadata (katalog sumber, daftar task) membungkus teks, tanpa scroll horizontal */
table.qb-table.qb-table--wrap thead th,
table.qb-table.qb-table--wrap tbody td {{
    white-space: normal !important;
    word-break: normal;
    overflow-wrap: break-word;
    hyphens: manual;
    min-width: 4.5rem;
}}
"""


def build_ui_components_css(palette: ThemePalette) -> str:
    """CSS untuk kerangka halaman B5, kartu KPI interaktif B6, sparkline, dan lencana kesegaran."""
    d = palette.deltas
    fr = palette.freshness
    return f"""
/* B5: Bar atas (Sapaan + peran + lencana kesegaran) */
.qb-topbar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.65rem 1rem;
    padding: 0.6rem 0.95rem;
    margin-bottom: 0.55rem;
    background-color: {palette.bg_card_translucent};
    border: 1px solid {palette.border_color};
    border-radius: 12px;
    position: relative;
    z-index: 2;
}}

.qb-topbar-left {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.55rem;
}}

.qb-greeting-title {{
    font-family: {TYPOGRAPHY.display_family};
    font-size: {TYPOGRAPHY.greeting_size};
    font-weight: 700;
    color: {palette.text_primary} !important;
}}

.qb-role-pill {{
    display: inline-flex;
    align-items: center;
    padding: 0.18rem 0.62rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
    background-color: {palette.bg_page};
    color: {palette.accent_primary} !important;
    border: 1px solid {palette.border_color};
}}

.qb-freshness-badge {{
    display: inline-flex;
    align-items: center;
    gap: 0.48rem;
    padding: 0.28rem 0.72rem;
    border-radius: 999px;
    font-size: 0.8rem;
    font-weight: 600;
    border: 1px solid transparent;
    white-space: nowrap;
}}

.qb-freshness-sub {{
    font-size: 0.72rem;
    font-weight: 500;
    opacity: 0.9;
}}

.qb-freshness-fresh {{
    background-color: {fr.fresh_bg};
    color: {fr.fresh_text} !important;
    border-color: {fr.fresh_dot};
}}

.qb-freshness-warn {{
    background-color: {fr.warn_bg};
    color: {fr.warn_text} !important;
    border-color: {fr.warn_dot};
}}

.qb-freshness-crit {{
    background-color: {fr.crit_bg};
    color: {fr.crit_text} !important;
    border-color: {fr.crit_dot};
}}

/* Perbaikan 12b butir 3: lencana netral data beku untuk demo (bukan merah) */
.qb-freshness-neutral {{
    background-color: {palette.bg_hover};
    color: {palette.text_primary} !important;
    border-color: {palette.border_color};
    white-space: normal;
}}

.qb-pulse-dot {{
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
    flex-shrink: 0;
}}

/* Tugas 7: Grid kartu KPI seragam (4 kolom desktop, 2 kolom <=1100px) & popover ⓘ pojok kanan atas */
[data-testid="stHorizontalBlock"]:has(.qb-kpi-card) {{
    display: grid !important;
    grid-template-columns: repeat(4, minmax(0, 1fr)) !important;
    gap: 0.75rem !important;
    align-items: stretch !important;
}}

[data-testid="stHorizontalBlock"]:has(.qb-kpi-card) > [data-testid="stColumn"] {{
    width: 100% !important;
    flex: none !important;
    min-width: 0 !important;
    display: flex !important;
    flex-direction: column !important;
}}

@media (max-width: 1100px) {{
    [data-testid="stHorizontalBlock"]:has(.qb-kpi-card) {{
        grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
    }}
}}

@media (max-width: 640px) {{
    [data-testid="stHorizontalBlock"]:has(.qb-kpi-card) {{
        grid-template-columns: 1fr !important;
    }}
}}

[class*="st-key-qb_kpi_box_"] {{
    position: relative !important;
    width: 100% !important;
}}

[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] {{
    position: absolute !important;
    top: 0.55rem !important;
    right: 0.55rem !important;
    width: auto !important;
    z-index: 6 !important;
}}

[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button {{
    width: 28px !important;
    height: 28px !important;
    min-width: 28px !important;
    min-height: 28px !important;
    padding: 0 !important;
    border-radius: 50% !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    font-size: 0.85rem !important;
    line-height: 1 !important;
    background-color: {palette.bg_page} !important;
    border: 1.5px solid {palette.text_muted} !important;
    color: {palette.text_muted} !important;
}}

[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button *,
[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button p {{
    color: {palette.text_muted} !important;
    -webkit-text-fill-color: {palette.text_muted} !important;
}}

[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button:hover {{
    background-color: {palette.bg_hover} !important;
    border-color: {palette.accent_primary} !important;
    color: {palette.text_primary} !important;
}}

[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button:hover *,
[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button:hover p {{
    color: {palette.text_primary} !important;
    -webkit-text-fill-color: {palette.text_primary} !important;
}}

[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button [data-testid="stIconMaterial"],
[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button svg {{
    display: none !important;
}}

/* Perbaikan 9b: wadah panah (aria-hidden, 16 px) ikut memakan lebar sehingga huruf 'i' tergeser ke kiri.
   Sembunyikan wadahnya dan pusatkan label tunggal 'i' di dalam lingkaran tombol. */
[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button div[aria-hidden="true"] {{
    display: none !important;
}}
[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button > div,
[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button > div > div,
[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button [data-testid="stMarkdownContainer"] {{
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    width: 100% !important;
    height: 100% !important;
    margin: 0 !important;
    gap: 0 !important;
}}
[class*="st-key-qb_kpi_box_"] [data-testid="stPopover"] button p {{
    margin: 0 !important;
    font-family: Georgia, "Times New Roman", serif !important;
    font-style: italic !important;
    font-weight: 700 !important;
    font-size: 0.95rem !important;
    line-height: 1 !important;
    color: inherit !important;
    -webkit-text-fill-color: currentColor !important;
}}

/* Perbaikan 9b: teks toast terbaca di semua tema (warna markdown global sebelumnya menimpa teks toast) */
[data-testid="stToast"] {{
    background-color: {palette.bg_card} !important;
    border: 1px solid {palette.accent_primary} !important;
}}
[data-testid="stToast"] [data-testid="stToastText"],
[data-testid="stToast"] [data-testid="stToastText"] * {{
    color: {palette.text_primary} !important;
    -webkit-text-fill-color: {palette.text_primary} !important;
    opacity: 1 !important;
    font-weight: 600 !important;
}}
[data-testid="stToast"] button,
[data-testid="stToast"] button svg {{
    color: {palette.text_muted} !important;
    opacity: 1 !important;
}}

/* Perbaikan 10 butir 6: st.dialog bertema penuh di Light dan Dark */
[data-testid="stDialog"] [role="dialog"],
div[role="dialog"][aria-modal="true"] {{
    background-color: {palette.bg_card} !important;
    color: {palette.text_primary} !important;
    border: 1px solid {palette.border_color} !important;
    border-radius: 14px !important;
}}
[data-testid="stDialog"] [role="dialog"] [data-testid="stMarkdownContainer"] p,
[data-testid="stDialog"] [role="dialog"] h1,
[data-testid="stDialog"] [role="dialog"] h2,
[data-testid="stDialog"] [role="dialog"] h3,
[data-testid="stDialog"] [role="dialog"] header {{
    color: {palette.text_primary} !important;
}}
[data-testid="stDialog"] [role="dialog"] button[aria-label="Close"],
[data-testid="stDialog"] [role="dialog"] button[aria-label="Close"] svg {{
    color: {palette.text_primary} !important;
    fill: {palette.text_primary} !important;
}}
[data-testid="stDialog"] [role="dialog"] button[data-testid="stBaseButton-primary"],
[data-testid="stDialog"] [role="dialog"] button[kind="primary"] {{
    background-color: {palette.accent_primary} !important;
    color: {palette.accent_on_primary} !important;
    border: 1px solid {palette.accent_primary} !important;
}}
[data-testid="stDialog"] [role="dialog"] button[data-testid="stBaseButton-primary"] *,
[data-testid="stDialog"] [role="dialog"] button[kind="primary"] * {{
    color: {palette.accent_on_primary} !important;
    fill: {palette.accent_on_primary} !important;
}}
[data-testid="stDialog"] [role="dialog"] button[data-testid="stBaseButton-primary"]:hover,
[data-testid="stDialog"] [role="dialog"] button[kind="primary"]:hover {{
    background-color: {palette.controls.download_hover_bg} !important;
    color: {palette.accent_on_primary} !important;
}}

/* Tugas 7: Chip periode cepat tidak pernah terpotong */
[class*="st-key-qb_chips_"] [data-testid="stHorizontalBlock"] {{
    gap: 0.35rem !important;
    flex-wrap: nowrap !important;
}}

[class*="st-key-qb_chips_"] button {{
    white-space: nowrap !important;
    min-width: 3.1rem !important;
    padding-left: 0.45rem !important;
    padding-right: 0.45rem !important;
    overflow: visible !important;
}}

[class*="st-key-qb_chips_"] button p,
[class*="st-key-qb_chips_"] button span {{
    white-space: nowrap !important;
    overflow: visible !important;
    text-overflow: clip !important;
}}

/* B6 & Tugas 7: Kartu KPI seragam, sparkline di dalam kartu, subteks terpisah */
.qb-kpi-card {{
    background-color: {palette.bg_card_translucent};
    border: 1px solid {palette.border_color};
    border-radius: 10px;
    padding: 0.82rem 0.92rem 0.72rem 0.92rem;
    container-type: inline-size;
    min-width: 0;
    min-height: 158px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    overflow: hidden;
    position: relative;
    z-index: 2;
    margin-bottom: 0.28rem;
}}

.qb-kpi-card-active {{
    border-color: {palette.accent_primary};
}}

.qb-kpi-head {{
    display: flex;
    align-items: flex-start;
    gap: 0.52rem;
    padding-right: 2.15rem;
    margin-bottom: 0.35rem;
}}

.qb-kpi-icon {{
    width: 30px;
    height: 30px;
    border-radius: 50%;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    background-color: {palette.bg_page};
    border: 1px solid {palette.border_color};
    color: {palette.accent_primary} !important;
}}

.qb-kpi-icon svg {{
    width: 16px;
    height: 16px;
    stroke: {palette.accent_primary};
    fill: none;
}}

.qb-kpi-label {{
    font-family: {TYPOGRAPHY.body_family};
    font-size: {TYPOGRAPHY.kpi_label_size};
    font-weight: 600;
    color: {palette.text_muted} !important;
    line-height: 1.25;
    white-space: normal;
    overflow: visible;
    text-overflow: clip;
    padding-top: 0.12rem;
}}

.qb-kpi-value {{
    font-family: {TYPOGRAPHY.display_family};
    font-size: {TYPOGRAPHY.kpi_size};
    font-weight: {TYPOGRAPHY.kpi_weight};
    font-variant-numeric: tabular-nums;
    color: {palette.text_primary} !important;
    line-height: 1.2;
    white-space: normal;
    overflow: visible;
    text-overflow: clip;
    overflow-wrap: anywhere;
    margin: 0.1rem 0 0.18rem 0;
}}

.qb-kpi-subtext {{
    font-family: {TYPOGRAPHY.body_family};
    font-size: 0.76rem;
    font-weight: 600;
    color: {palette.text_muted} !important;
    line-height: 1.25;
    margin: 0 0 0.25rem 0;
    white-space: normal;
    overflow-wrap: anywhere;
}}

.qb-kpi-foot {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.45rem;
    min-height: 26px;
    margin-top: auto;
    overflow: hidden;
}}

.qb-kpi-delta-wrap {{
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 0.12rem;
    min-width: 0;
    flex: 1 1 auto;
}}

.qb-kpi-delta {{
    display: inline-flex;
    align-items: center;
    gap: 0.22rem;
    padding: 0.14rem 0.46rem;
    border-radius: 6px;
    font-size: 0.75rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    line-height: 1.25;
    max-width: 100%;
    white-space: nowrap;
}}

.qb-kpi-delta-period {{
    font-size: 0.7rem;
    font-weight: 500;
    color: {palette.text_muted} !important;
    line-height: 1.15;
    white-space: nowrap;
}}

.qb-delta-pos {{
    background-color: {d.pos_bg};
    color: {d.pos_text} !important;
}}

.qb-delta-neg {{
    background-color: {d.neg_bg};
    color: {d.neg_text} !important;
}}

.qb-delta-neu {{
    background-color: {d.neu_bg};
    color: {d.neu_text} !important;
}}

.qb-sparkline-wrap {{
    flex: 0 1 82px;
    max-width: 100%;
    min-width: 44px;
    overflow: hidden;
    display: flex;
    justify-content: flex-end;
}}

.qb-sparkline-svg {{
    width: 100%;
    max-width: 82px;
    height: 24px;
    display: block;
    overflow: hidden;
}}

.qb-sparkline-path {{
    fill: none;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
}}

/* Tugas 5: Keterangan kecil kesegaran data khusus halaman */
.qb-page-data-note {{
    font-size: 0.8rem;
    font-weight: 500;
    color: {palette.text_muted} !important;
    margin: -0.35rem 0 0.55rem 0;
}}

/* Kotak konteks halaman (Perbaikan 12 butir 4, Perbaikan 13 A1): Untuk dan Sumber data */
.st-key-qb_purpose_box {{
    background-color: {palette.bg_card};
    border: 1px solid {palette.border_color};
    border-left: 3px solid {palette.accent_primary};
    border-radius: 8px;
    padding: 0.55rem 0.85rem;
    margin: 0.1rem 0 0.5rem 0;
    gap: 0.1rem !important;
}}
/* Margin bawah -1rem bawaan Streamlit hanya cocok untuk isi <p>; isi <div> akan tertimpa baris di bawahnya */
[data-testid="stMarkdownContainer"]:has(> .qb-purpose-box),
[data-testid="stMarkdownContainer"]:has(> .qb-link-head),
[data-testid="stMarkdownContainer"]:has(> .qb-link-cell) {{
    margin-bottom: 0 !important;
}}
.qb-purpose-box {{
    font-size: 0.86rem;
    line-height: 1.5;
}}
.qb-purpose-box div,
.qb-purpose-box strong {{
    color: {palette.text_primary} !important;
}}

/* Perbaikan 13 A2: tombol bergaya tautan untuk nama tabel */
[class*="st-key-qb_tbllinks_"] {{
    gap: 0.1rem 0.7rem !important;
    flex-wrap: wrap !important;
}}
.qb-links-label {{
    font-size: 0.86rem;
    font-weight: 700;
    color: {palette.text_primary} !important;
}}
.qb-links-note {{
    font-size: 0.84rem;
    color: {palette.text_muted} !important;
}}
[class*="st-key-tblinfo_"] button {{
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    padding: 0 !important;
    min-height: 1.5rem !important;
}}
[data-testid="stDialog"] [role="dialog"] [class*="st-key-tblinfo_"] button [data-testid="stMarkdownContainer"] p,
[class*="st-key-tblinfo_"] button * {{
    color: {palette.accent_primary} !important;
    font-size: 0.84rem !important;
    font-weight: 600 !important;
}}
[class*="st-key-tblinfo_"] button p {{
    text-decoration: underline;
    text-underline-offset: 3px;
    overflow-wrap: anywhere;
    text-align: left;
}}
[class*="st-key-tblinfo_"] button:hover p {{
    text-decoration-thickness: 2px;
}}
[class*="st-key-tblinfo_"] button:focus-visible {{
    outline: 2px solid {palette.accent_primary} !important;
    outline-offset: 2px;
    border-radius: 4px;
}}
[class*="st-key-qb_srcinfo_"] {{
    padding-top: 2.1rem;
}}
[class*="st-key-qb_srcinfo_"] button * {{
    font-size: 1.25rem !important;
}}
/* Nama tabel dan task bergaya kode mengikuti tema (bawaan Streamlit putih di Dark) */
[data-testid="stMarkdownContainer"] code {{
    background-color: {palette.bg_page} !important;
    color: {palette.text_primary} !important;
    border: 1px solid {palette.border_color};
}}
.qb-table-info p {{
    margin: 0 0 0.35rem 0;
}}
.qb-table-info h4 code {{
    font-size: 1.05rem;
}}

/* Perbaikan 13 D: tabel dengan tombol di dalam sel */
[class*="st-key-qb_linkrow_"] {{
    border-bottom: 1px solid {palette.border_color};
    padding: 0.3rem 0.2rem;
}}
[class*="st-key-qb_linkrow_"] [data-testid="stColumn"] [data-testid="stVerticalBlock"] {{
    gap: 0 !important;
}}
[class*="st-key-qb_linkrow_"] p,
[class*="st-key-qb_linkrow_"] .qb-link-cell {{
    font-size: 0.84rem;
    line-height: 1.4;
    margin: 0;
}}
.qb-link-head {{
    font-size: 0.82rem;
    font-weight: 700;
    color: {palette.table.header_text} !important;
}}
.qb-link-cell {{
    color: {palette.text_primary} !important;
    overflow-wrap: break-word;
}}
/* Nama tabel di kolom sempit membungkus, tidak dipotong elipsis */
[class*="st-key-qb_linkrow_"] button,
[class*="st-key-qb_linkrow_"] button * {{
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
    height: auto !important;
    overflow-wrap: anywhere;
    text-align: left;
}}
.qb-link-cell-num {{
    font-variant-numeric: tabular-nums;
}}

/* Perbaikan 12 butir 4: baris target KPI (asumsi) di kartu */
.qb-kpi-target {{
    font-size: 0.74rem;
    font-weight: 600;
    color: {palette.text_muted} !important;
    margin: 0 0 0.2rem 0;
    line-height: 1.25;
}}
.qb-kpi-target-met {{
    color: {palette.deltas.pos_text} !important;
}}
.qb-kpi-target-miss {{
    color: {palette.deltas.neg_text} !important;
}}

/* Skeleton loader (B8) */
.qb-skeleton-box {{
    background-color: {palette.bg_card};
    border: 1px solid {palette.border_color};
    border-radius: 12px;
    width: 100%;
}}

/* Kartu informasi / Tentang data */
.qb-about-card {{
    background-color: {palette.bg_card_translucent};
    border: 1px solid {palette.border_color};
    border-radius: 12px;
    padding: 1rem 1.15rem;
    margin-bottom: 0.75rem;
    position: relative;
    z-index: 2;
}}

.qb-about-card h4 {{
    font-family: {TYPOGRAPHY.display_family};
    margin: 0 0 0.45rem 0;
    color: {palette.accent_primary} !important;
}}

/* Perbaikan 13 C: glosarium halaman */
.qb-about-card h5 {{
    font-family: {TYPOGRAPHY.display_family};
    font-size: 0.98rem;
    margin: 0.9rem 0 0.25rem 0;
    padding: 0;
    color: {palette.text_primary} !important;
}}
.qb-glossary {{
    margin: 0;
}}
.qb-glossary > div {{
    display: grid;
    grid-template-columns: minmax(9rem, 15rem) 1fr;
    gap: 0.2rem 1rem;
    padding: 0.32rem 0;
    border-top: 1px solid {palette.border_color};
}}
.qb-glossary dt,
.qb-glossary dd {{
    margin: 0;
    font-size: 0.87rem;
    line-height: 1.45;
    color: {palette.text_primary} !important;
}}
.qb-glossary dt {{
    font-weight: 700;
}}

/* A5: Info halaman tabel */
.qb-page-info {{
    text-align: center;
    font-size: 0.86rem;
    font-weight: 600;
    color: {palette.text_muted} !important;
    padding-top: 0.45rem;
    font-variant-numeric: tabular-nums;
}}

"""


def build_theme_css(palette: ThemePalette) -> str:
    """CSS tema polos: latar datar, kartu sederhana berborder tipis, tanpa animasi, gradasi, atau glow."""
    return f"""
<style>
@import url('{TYPOGRAPHY.google_fonts_url}');

:root {{
    --qb-bg-page: {palette.bg_page};
    --qb-bg-card: {palette.bg_card};
    --qb-bg-hover: {palette.bg_hover};
    --qb-text-primary: {palette.text_primary};
    --qb-text-muted: {palette.text_muted};
    --qb-accent-primary: {palette.accent_primary};
    --qb-accent-secondary: {palette.accent_secondary};
    --qb-accent-on-primary: {palette.accent_on_primary};
    --qb-border: {palette.border_color};
    --qb-font-display: {TYPOGRAPHY.display_family};
    --qb-font-body: {TYPOGRAPHY.body_family};
}}

.stApp {{
    background-color: {palette.bg_page} !important;
    color: {palette.text_primary} !important;
    font-family: {TYPOGRAPHY.body_family} !important;
}}

[data-testid="stAppViewContainer"], [data-testid="stMain"] {{
    background-color: transparent !important;
    color: {palette.text_primary} !important;
}}

[data-testid="stHeader"] {{
    background-color: transparent !important;
    color: {palette.text_primary} !important;
    height: 2.5rem !important;
}}

[data-testid="stMainBlockContainer"] {{
    position: relative;
    z-index: 2;
    padding-top: 2.6rem !important;
}}

[data-testid="stSidebar"], [data-testid="stSidebar"] > div:first-child {{
    background-color: {palette.bg_card} !important;
    border-right: 1px solid {palette.border_color} !important;
    z-index: 3 !important;
}}

/* Tugas 9 + Perbaikan 10 butir 3: Sidebar rapi tanpa tumpang tindih, celah >= 8 px,
   dan tombol Keluar tetap terlihat pada tinggi 800 px tanpa gulir */
[data-testid="stSidebarContent"],
[data-testid="stSidebarUserContent"] {{
    padding-top: 0.45rem !important;
    padding-bottom: 0.6rem !important;
}}

[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {{
    gap: 0.5rem !important;
}}

/* Streamlit 1.67 memberi margin-bottom: -1rem pada stMarkdownContainer/stCaptionContainer;
   reset di sidebar agar blok brand, garis pemisah (hr), dan caption Navigasi tidak bertumpuk. */
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{
    margin-bottom: 0 !important;
}}

[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {{
    margin-bottom: 0 !important;
}}

[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{
    padding-top: 0.15rem !important;
    padding-bottom: 0.2rem !important;
}}

[data-testid="stSidebar"] [data-testid="stMarkdownContainer"]:has(> hr) {{
    padding: 0.25rem 0 !important;
    line-height: 0 !important;
}}

[data-testid="stSidebar"] hr,
[data-testid="stSidebar"] [data-testid="stDivider"] {{
    margin: 0 !important;
}}

[data-testid="stSidebar"] .stButton > button {{
    padding: 0.34rem 0.65rem !important;
    min-height: 2.05rem !important;
}}

[data-testid="stSidebar"] [data-testid="stSelectbox"] .react-aria-ComboBox > div {{
    min-height: 2.15rem !important;
}}

.stApp h1, .stApp h2, .stApp h3 {{
    font-family: {TYPOGRAPHY.display_family} !important;
    color: {palette.text_primary} !important;
    letter-spacing: -0.02em;
}}

.stApp h1 {{
    font-size: {TYPOGRAPHY.title_size} !important;
    font-weight: {TYPOGRAPHY.title_weight} !important;
    margin-bottom: 0.15rem !important;
}}

/* Tugas 1: Kecualikan ikon Material Symbols dari aturan font body */
.stApp h4, .stApp p, .stApp label,
.stApp span:not([data-testid="stIconMaterial"]), [data-testid="stMarkdownContainer"] {{
    font-family: {TYPOGRAPHY.body_family};
    color: {palette.text_primary};
}}

[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] * {{
    color: {palette.text_muted} !important;
}}

.qb-brand-title {{
    font-family: {TYPOGRAPHY.display_family};
    font-size: {TYPOGRAPHY.brand_size};
    font-weight: {TYPOGRAPHY.brand_weight};
    letter-spacing: -0.02em;
    color: {palette.accent_primary} !important;
    margin-bottom: 0.1rem;
}}

.qb-brand-subtitle {{
    font-size: 0.78rem;
    color: {palette.text_muted} !important;
    margin-bottom: 0;
    padding-bottom: 0.2rem;
    line-height: 1.25;
}}

.qb-chart-title {{
    font-family: {TYPOGRAPHY.display_family};
    font-size: {TYPOGRAPHY.chart_title_size};
    font-weight: 700;
    line-height: 1.3;
    color: {palette.text_primary} !important;
    margin: 0.35rem 0 0.35rem 0;
    white-space: normal;
    overflow-wrap: break-word;
}}

.qb-user-box {{
    background-color: {palette.bg_page};
    border: 1px solid {palette.border_color};
    border-left: 4px solid {palette.accent_primary};
    border-radius: 10px;
    padding: 0.42rem 0.68rem;
    margin: 0;
}}

.qb-user-name {{
    font-weight: 700;
    font-size: 0.9rem;
    color: {palette.text_primary} !important;
}}

.qb-user-role {{
    font-size: 0.78rem;
    color: {palette.text_muted} !important;
}}

[data-testid="stMetric"] {{
    background-color: {palette.bg_card_translucent} !important;
    border: 1px solid {palette.border_color} !important;
    border-top: 3px solid {palette.accent_primary} !important;
    border-radius: 12px !important;
    padding: 0.85rem 0.9rem !important;
    container-type: inline-size;
    min-width: 0;
}}

[data-testid="stMetricLabel"], [data-testid="stMetricLabel"] * {{
    color: {palette.text_muted} !important;
    font-weight: 600 !important;
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
    line-height: 1.25 !important;
}}

[data-testid="stMetricValue"], [data-testid="stMetricValue"] * {{
    font-family: {TYPOGRAPHY.display_family} !important;
    font-variant-numeric: tabular-nums !important;
    color: {palette.text_primary} !important;
    font-weight: 700 !important;
    font-size: clamp(1rem, 0.55rem + 1.15vw, 1.85rem) !important;
    font-size: clamp(0.95rem, 11.5cqi, 1.85rem) !important;
    line-height: 1.2 !important;
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
    overflow-wrap: anywhere;
}}

[data-testid="stMetricDelta"] svg {{
    display: none;
}}

[data-testid="stMetricDelta"] {{
    background-color: {palette.bg_page} !important;
    border: 1px solid {palette.border_color} !important;
    border-radius: 6px !important;
    padding: 0.15rem 0.45rem !important;
    width: fit-content !important;
    max-width: 100% !important;
}}

[data-testid="stMetricDelta"], [data-testid="stMetricDelta"] * {{
    color: {palette.accent_primary} !important;
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
    font-weight: 600 !important;
}}
{build_alert_css(palette)}
{build_input_css(palette)}
{build_control_css(palette)}
{build_table_css(palette)}
{build_ui_components_css(palette)}

[data-testid="stForm"], .qb-login-card {{
    background-color: {palette.bg_card_translucent} !important;
    border: 1px solid {palette.border_color} !important;
    border-radius: 14px !important;
    padding: 1.4rem !important;
}}

[data-testid="stPlotlyChart"] {{
    background-color: {palette.bg_card_translucent};
    border: 1px solid {palette.border_color};
    border-radius: 12px;
    padding: 0.35rem;
    position: relative;
    z-index: 2;
}}

[data-testid="stDataFrame"] {{
    border: 1px solid {palette.border_color} !important;
    border-radius: 8px !important;
}}

/* Tugas 1: Pulihkan font Material Symbols Rounded pada semua ikon Streamlit */
[data-testid="stIconMaterial"],
.stApp [data-testid="stIconMaterial"] {{
    font-family: "Material Symbols Rounded" !important;
    font-feature-settings: "liga" !important;
    -webkit-font-feature-settings: "liga" !important;
    font-style: normal !important;
}}
</style>
"""


_NUM_CELL_RE = re.compile(r"^-?(?:Rp\s+|US\$\s+)?[\d.,]+(?:%|\s?(?:rb|jt|M|T|K|B))?$")
_DATE_CELL_RE = re.compile(
    r"^(?:\d{2}\s+[A-Za-z]{3}\s+\d{4}|[A-Za-z]{3}\s+\d{2},\s+\d{4}|[A-Za-z]{3}\s+\d{4}|\d{4}-\d{2}(?:-\d{2})?)$"
)
_DATE_COL_HINTS = (
    "date",
    "tanggal",
    "bulan",
    "month",
    "started",
    "finished",
    "mulai",
    "selesai",
    "diperiksa",
    "checked",
    "jendela",
    "window",
    "refreshed",
    "diperbarui",
)


def _is_numeric_column(series: pd.Series) -> bool:
    sample = [str(v).strip() for v in series.dropna().head(10) if str(v).strip() not in ("", "-")]
    if not sample:
        return False
    return all(_NUM_CELL_RE.match(val) is not None for val in sample)


def _is_date_column(col_name: str, series: pd.Series) -> bool:
    low = str(col_name).lower()
    if any(hint in low for hint in _DATE_COL_HINTS):
        return True
    sample = [str(v).strip() for v in series.dropna().head(10) if str(v).strip() not in ("", "-")]
    if not sample:
        return False
    return all(_DATE_CELL_RE.match(val) is not None for val in sample)


def _format_cell_text(val: Any) -> str:
    if val is None:
        return "-"
    try:
        if pd.isna(val):
            return "-"
    except Exception:
        pass
    return str(val)


_WRAP_BREAK_RE = re.compile(r"([._/])")


def _cell_html(value: Any, wrap: bool) -> str:
    text = html.escape(_format_cell_text(value))
    # 12b F-05: pada tabel metadata, identifier panjang (etl.portfolio_snapshot, audit.etl_batch)
    # boleh dipatahkan setelah '.', '_' atau '/' sebelum terpaksa dipatahkan di tengah kata.
    return _WRAP_BREAK_RE.sub(r"\1<wbr>", text) if wrap else text


WIDE_TABLE_MIN_COLS = 7  # Perbaikan 13 B5: mulai jumlah kolom ini tabel bisa lebih lebar dari layar


def build_themed_table_html(
    df: pd.DataFrame, palette: ThemePalette, max_height: int = 440, wrap: bool = False
) -> str:
    """Bangun tabel HTML ber-CSS dengan header sticky, scroll horizontal, dan kolom tanggal nowrap.

    wrap=True (12b F-05) khusus tabel metadata: teks membungkus ke baris berikutnya sehingga semua
    kolom muat tanpa scroll horizontal. Tabel data angka tetap memakai bawaan (scroll horizontal).
    """
    cols = list(df.columns)
    col_classes: list[str] = []
    for c in cols:
        if _is_numeric_column(df[c]):
            col_classes.append("qb-num")
        elif _is_date_column(str(c), df[c]):
            col_classes.append("qb-date")
        else:
            col_classes.append("")

    head_cells = "".join(
        f'<th class="{cls}">{html.escape(str(c))}</th>' if cls else f"<th>{html.escape(str(c))}</th>"
        for c, cls in zip(cols, col_classes)
    )
    body_rows: list[str] = []
    for row in df.itertuples(index=False, name=None):
        tds = "".join(
            f'<td class="{cls}">{_cell_html(v, wrap)}</td>' if cls else f"<td>{_cell_html(v, wrap)}</td>"
            for v, cls in zip(row, col_classes)
        )
        body_rows.append(f"<tr>{tds}</tr>")
    table_html = (
        f'<table class="qb-table{" qb-table--wrap" if wrap else ""}">'
        f"<thead><tr>{head_cells}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        f"</table>"
    )
    wide_attr = ""
    if not wrap and len(cols) >= WIDE_TABLE_MIN_COLS:
        from qb.app.i18n import t

        wide_attr = "data-wide "
        # Batas bawah tinggi tabel (judul + baris), supaya bayangan tidak menambah area gulir
        shade_h = min(int(max_height), 36 + 30 * len(df))
        table_html = (
            f'<div class="qb-table-inner"><div class="qb-scroll-hint">{html.escape(t("table.scroll_hint"))} →</div>'
            f'<div class="qb-scroll-shade"><div style="height:{shade_h}px;"></div></div>{table_html}</div>'
        )
    return (
        f'<div class="qb-table-wrap" {wide_attr}data-qb-theme="{html.escape(palette.key)}" '
        f'style="max-height:{int(max_height)}px;">{table_html}</div>'
    )


def render_themed_table(df: pd.DataFrame, palette: ThemePalette, max_height: int = 440, wrap: bool = False) -> None:
    """Render tabel detail HTML bertema yang konsisten di tema Light dan Dark."""
    import streamlit as st

    st.markdown(build_themed_table_html(df, palette, max_height=max_height, wrap=wrap), unsafe_allow_html=True)


def apply_theme(theme_name: str | None = None) -> ThemePalette:
    import streamlit as st

    chosen = theme_name or st.session_state.get("theme", DEFAULT_THEME)
    palette = get_palette(chosen)
    st.markdown(build_theme_css(palette), unsafe_allow_html=True)
    return palette


def render_chart_title(title: str) -> None:
    """Menampilkan judul grafik di luar area SVG Plotly agar tidak pernah terpotong pada layar sempit."""
    import streamlit as st

    if title:
        st.markdown(f'<div class="qb-chart-title">{html.escape(title)}</div>', unsafe_allow_html=True)


# Perbaikan 9 butir 5: toolbar Plotly hanya saat hover, tanpa tombol yang tidak dipakai
# (zoom/pan/select/lasso), sehingga tidak menimpa legenda/judul pada grafik sempit.
PLOTLY_CONFIG: dict[str, Any] = {
    "displayModeBar": "hover",
    "displaylogo": False,
    "modeBarButtonsToRemove": [
        "zoom2d",
        "pan2d",
        "select2d",
        "lasso2d",
        "zoomIn2d",
        "zoomOut2d",
        "autoScale2d",
        "toggleSpikelines",
        "hoverClosestCartesian",
        "hoverCompareCartesian",
    ],
}
PLOT_TOP_MARGIN_LEGEND = 64  # baris legenda (~22 px) + jarak + pita toolbar
PLOT_TOP_MARGIN_PLAIN = 32  # pita toolbar di atas area plot, tidak menimpa data


def style_figure(
    fig: go.Figure,
    palette: ThemePalette,
    title: str = "",
    xaxis_title: str = "",
    yaxis_title: str = "",
    height: int = 340,
    xaxis_type: str | None = None,
    xaxis_tickformat: str | None = None,
    xaxis_tickangle: int | None = None,
    xaxis_nticks: int | None = None,
    yaxis_tickformat: str | None = None,
    yaxis_nticks: int | None = None,
    show_legend: bool | None = None,
    legend_y: float | None = None,
    legend_position: str = "bottom",
    bottom_margin: int | None = None,
    left_margin: int | None = None,
    right_margin: int | None = None,
    bar_cornerradius: int = 6,
) -> go.Figure:
    # Judul dirender di luar plot lewat render_chart_title(), sehingga margin atas cukup ringkas.
    has_legend = (len(fig.data) > 1) if show_legend is None else show_legend
    l_margin = left_margin if left_margin is not None else 52
    r_margin = right_margin if right_margin is not None else 18

    fig_height = height + (44 if has_legend else 0)
    if legend_position == "top":
        # Perbaikan 9 butir 5: margin atas cukup untuk baris legenda + toolbar Plotly (muncul saat hover)
        t_margin = PLOT_TOP_MARGIN_LEGEND if has_legend else PLOT_TOP_MARGIN_PLAIN
        b_margin = bottom_margin if bottom_margin is not None else 52
        plot_h = max(120, fig_height - t_margin - b_margin)
        eff_legend_y = legend_y if legend_y is not None else round(1.0 + 16.0 / plot_h, 4)
        legend_yanchor = "bottom"
    else:
        t_margin = PLOT_TOP_MARGIN_PLAIN
        b_margin = bottom_margin if bottom_margin is not None else (98 if has_legend else 52)
        eff_legend_y = legend_y if legend_y is not None else (-0.28 if xaxis_title else -0.20)
        legend_yanchor = "top"

    # B7: Gaya batang kapsul bila Plotly mendukung marker.cornerradius
    if bar_cornerradius > 0:
        for tr in fig.data:
            if getattr(tr, "type", None) == "bar":
                try:
                    if getattr(tr.marker, "cornerradius", None) is None:
                        tr.marker.cornerradius = bar_cornerradius
                except Exception:
                    pass

    fig.update_layout(
        title=None,
        paper_bgcolor=palette.bg_card,
        plot_bgcolor=palette.bg_page,
        font=dict(family=TYPOGRAPHY.body_family, color=palette.text_primary, size=12),
        colorway=list(palette.chart_sequence),
        height=fig_height,
        margin=dict(l=l_margin, r=r_margin, t=t_margin, b=b_margin),
        showlegend=has_legend,
        legend=dict(
            orientation="h",
            yref="paper",
            yanchor=legend_yanchor,
            y=eff_legend_y,
            xanchor="left",
            x=0.0,
            font=dict(family=TYPOGRAPHY.body_family, color=palette.text_primary, size=11),
            bgcolor="rgba(0,0,0,0)",
            tracegroupgap=6,
        ),
        hoverlabel=dict(
            bgcolor=palette.bg_card,
            bordercolor=palette.accent_primary,
            font=dict(family=TYPOGRAPHY.body_family, color=palette.text_primary, size=12),
        ),
    )
    xaxis_kwargs: dict[str, Any] = dict(
        title=dict(text=xaxis_title, standoff=14, font=dict(family=TYPOGRAPHY.body_family, color=palette.text_muted)),
        automargin=True,
        showticklabels=True,
        gridcolor=palette.grid_color,
        linecolor=palette.border_color,
        tickfont=dict(family=TYPOGRAPHY.body_family, color=palette.text_primary),
    )
    if xaxis_type is not None:
        xaxis_kwargs["type"] = xaxis_type
    if xaxis_tickformat is not None:
        xaxis_kwargs["tickformat"] = xaxis_tickformat
    if xaxis_tickangle is not None:
        xaxis_kwargs["tickangle"] = xaxis_tickangle
    if xaxis_nticks is not None:
        xaxis_kwargs["nticks"] = xaxis_nticks
    fig.update_xaxes(**xaxis_kwargs)

    yaxis_kwargs: dict[str, Any] = dict(
        title=dict(text=yaxis_title, standoff=10, font=dict(family=TYPOGRAPHY.body_family, color=palette.text_muted)),
        automargin=True,
        showticklabels=True,
        gridcolor=palette.grid_color,
        linecolor=palette.border_color,
        tickfont=dict(family=TYPOGRAPHY.body_family, color=palette.text_primary),
    )
    if yaxis_tickformat is not None:
        yaxis_kwargs["tickformat"] = yaxis_tickformat
    if yaxis_nticks is not None:
        yaxis_kwargs["nticks"] = yaxis_nticks
    # Hanya perbarui yaxis primer agar tidak menimpa judul/skala yaxis2 (dual-axis)
    existing_y = fig.layout.yaxis.to_plotly_json() if getattr(fig.layout, "yaxis", None) is not None else {}
    fig.update_layout(yaxis={**existing_y, **yaxis_kwargs})
    return fig
