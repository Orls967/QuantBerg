"""Perbaikan 12b butir 2: format ulang kolom `detail` mart.compliance_alerts di lapisan aplikasi.

Teks `detail` dibangun di SQL (sql/etl/50_refresh_marts.sql, TIDAK diubah) dalam bahasa Indonesia
dengan angka mentah. Modul ini mengenali pola per aturan dengan regex lalu menyusun ulang kalimatnya
(ID/EN) dengan rupiah terformat dan label bulan. Teks yang tidak dikenali dikembalikan utuh.

Pola sumber (persis dari 50_refresh_marts.sql):
  STRUCTURING       : cnt_7d || ' top-up dalam 7 hari, masing-masing < Rp500 juta'
  PASS_THROUGH      : 'Top-up ' || t.amount_idr || ' ditarik ' || w.amount_idr || ' dalam '
                      || round(jam) || ' jam'
  REPEATED_MISMATCH : count(*) || ' order tidak sesuai profil ' || risk_profile || ' di ' || year_month
"""
from __future__ import annotations

import logging
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Callable

from qb.app.i18n import MONTH_ABBR, SUPPORTED_LANGS, get_lang, value_label

logger = logging.getLogger("qb.app.alert_detail")

_NUM = r"(\d+(?:\.\d+)?)"

ALERT_DETAIL_PATTERNS: dict[str, re.Pattern[str]] = {
    "STRUCTURING": re.compile(r"^(\d+) top-up dalam 7 hari, masing-masing < Rp500 juta$"),
    "PASS_THROUGH": re.compile(rf"^Top-up {_NUM} ditarik {_NUM} dalam (\d+) jam$"),
    "REPEATED_MISMATCH": re.compile(r"^(\d+) order tidak sesuai profil (\S+) di (\d{4})-(\d{2})$"),
}


def format_rupiah(raw: str, lang: str) -> str:
    """'329000000.00' -> 'Rp329.000.000' (ID) / 'Rp329,000,000' (EN); sen dibulatkan ke rupiah."""
    try:
        value = Decimal(raw).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return raw
    text = f"{int(value):,}"
    if lang == "id":
        text = text.replace(",", ".")
    return f"Rp{text}"


def _month_label(year: str, month: str, lang: str) -> str:
    m = int(month)
    if not 1 <= m <= 12:
        return f"{year}-{month}"
    return f"{MONTH_ABBR[lang][m - 1]} {year}"


def _structuring(m: re.Match[str], lang: str) -> str:
    n = int(m.group(1))
    if lang == "en":
        return f"{n} top-up{'s' if n != 1 else ''} within 7 days, each < Rp500 million"
    return f"{n} top-up dalam 7 hari, masing-masing < Rp500 juta"


def _pass_through(m: re.Match[str], lang: str) -> str:
    topup, withdraw, hours = format_rupiah(m.group(1), lang), format_rupiah(m.group(2), lang), int(m.group(3))
    if lang == "en":
        return f"Top-up {topup} withdrawn {withdraw} within {hours} hour{'s' if hours != 1 else ''}"
    return f"Top-up {topup} ditarik {withdraw} dalam {hours} jam"


def _repeated_mismatch(m: re.Match[str], lang: str) -> str:
    n = int(m.group(1))
    profile = value_label("risk_profile", m.group(2), lang)
    month = _month_label(m.group(3), m.group(4), lang)
    if lang == "en":
        return f"{n} order{'s' if n != 1 else ''} above the {profile} risk profile in {month}"
    return f"{n} order tidak sesuai profil {profile} di {month}"


_BUILDERS: dict[str, Callable[[re.Match[str], str], str]] = {
    "STRUCTURING": _structuring,
    "PASS_THROUGH": _pass_through,
    "REPEATED_MISMATCH": _repeated_mismatch,
}


def format_alert_detail(text: Any, rule_code: Any, lang: str | None = None) -> Any:
    """Susun ulang teks detail alert sesuai bahasa aktif; teks tak dikenal dikembalikan apa adanya."""
    if not isinstance(text, str) or not text.strip():
        return text
    active = lang if lang in SUPPORTED_LANGS else get_lang()
    code = str(rule_code or "").strip().upper()
    candidates = [code] if code in ALERT_DETAIL_PATTERNS else list(ALERT_DETAIL_PATTERNS)
    for rule in candidates:
        m = ALERT_DETAIL_PATTERNS[rule].match(text.strip())
        if m:
            return _BUILDERS[rule](m, active)
    logger.debug("Detail alert tidak dikenali (rule=%s): %r", rule_code, text)
    return text
