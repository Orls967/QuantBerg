"""Perbaikan 14: kolom Penyedia di katalog sumber (laporan Tabel 24) dan keterangan AML untuk peran Risiko."""
from __future__ import annotations

import html
import re

import pytest

from qb.app.auth import authenticate
from qb.app.glossary import GLOSSARY
from qb.app.i18n import TRANSLATIONS, t
from qb.app.pages_registry import allowed_pages
from qb.app.source_catalog import SOURCE_CATALOG
from tests.test_app_fix13 import (
    ACCOUNTS,
    check_page,
    glossary_terms,
    login,
    open_page,
    page_text,
    real_db_available,
    rendered_headers,
)

# Salinan harfiah laporan Tabel 24, urut seperti katalog: (awal nama sumber ID, penyedia ID, penyedia EN)
PROVIDERS = (
    ("qb_oltp", "Tim TI (DBA)", "IT team (DBA)"),
    ("master_reference.xlsx", "CFO (fee), CRO (matriks risiko)", "CFO (fees), CRO (risk matrix)"),
    ("File NAB reksa dana", "Manajer investasi (ARK, BNT, LTR)", "Investment managers (ARK, BNT, LTR)"),
    ("Harga saham dan IHSG", "Yahoo Finance (lewat yfinance)", "Yahoo Finance (via yfinance)"),
    ("Kurs USD/IDR", "Frankfurter (kurs acuan ECB)", "Frankfurter (ECB reference rates)"),
)
HEADER = {"id": "Penyedia", "en": "Provider"}
DEFINITION = {
    "id": "Pihak yang menyediakan data sumber ke QuantBerg.",
    "en": "The party that supplies the source data to QuantBerg.",
}
AML_NOTE = {
    "id": "Alert AML (STRUCTURING, PASS_THROUGH) tidak ditampilkan untuk peran ini sesuai aturan anti tipping-off.",
    "en": "AML alerts (STRUCTURING, PASS_THROUGH) are not shown for this role under anti tipping-off rules.",
}


def _set(at, key: str, value: str) -> None:
    at.sidebar.selectbox(key=key).set_value(value)
    at.run()


def _catalog_column(at, header: str) -> list[str]:
    """Isi satu kolom tabel katalog sumber, dibaca dari HTML yang dirender."""
    for m in at.markdown:
        heads = [html.unescape(h) for h in re.findall(r"<th(?: [^>]*)?>(.*?)</th>", m.value, flags=re.S)]
        if header in heads:
            rows = re.findall(r"<tr[^>]*>(.*?)</tr>", m.value, flags=re.S)
            cells = [re.findall(r"<td[^>]*>(.*?)</td>", r, flags=re.S) for r in rows]
            return [html.unescape(re.sub(r"<[^>]+>", "", c[heads.index(header)])).strip() for c in cells if c]
    raise AssertionError(f"tabel dengan kolom {header} tidak ada")


# =========================================================================
# A: kolom Penyedia
# =========================================================================

def test_a_catalog_rows_equal_report():
    assert len(SOURCE_CATALOG) == len(PROVIDERS)
    for entry, (source, pid, pen) in zip(SOURCE_CATALOG, PROVIDERS):
        assert entry.source[0].startswith(source)
        assert entry.provider == (pid, pen)


def test_a_old_label_and_glossary_entry_removed():
    assert "sources.col_owner" not in GLOSSARY
    assert GLOSSARY["sources.col_provider"] == (DEFINITION["id"], DEFINITION["en"])
    for lang, texts in TRANSLATIONS.items():
        assert "sources.col_owner" not in texts
        assert not [k for k, v in texts.items() if re.search(r"\bPIC\b", str(v))], lang


@pytest.mark.parametrize("user", sorted(ACCOUNTS))
def test_a_sources_page_for_every_account(user):
    at = login(user, real=real_db_available())
    for i, lang in enumerate(("id", "en"), 1):
        _set(at, "lang", lang)
        for theme in ("light", "dark"):
            _set(at, "theme", theme)
            open_page(at, "sources")
            # check_page juga memeriksa exception dan kunci i18n mentah
            failed = {n: m for n, m in check_page(at, user, "sources", lang).items() if m}
            assert not failed, (lang, theme, failed)
            assert HEADER[lang] in rendered_headers(at)
            assert _catalog_column(at, HEADER[lang]) == [p[i] for p in PROVIDERS]
            assert glossary_terms(at)[HEADER[lang]] == DEFINITION[lang]
            assert not re.search(r"\bPIC\b", page_text(at))
            assert {"id": "(Tabel 24 dan 25)", "en": "(Tables 24 and 25)"}[lang] in page_text(at)


# =========================================================================
# B: keterangan AML untuk peran Risiko
# =========================================================================

def test_b_note_text_is_exact_and_has_no_digit():
    for lang, text in AML_NOTE.items():
        assert t("compliance.aml_hidden_note", lang=lang) == text
        assert not re.search(r"\d", text)


@pytest.mark.parametrize("real", [False, True], ids=["mock", "db"])
@pytest.mark.parametrize("user", ["risiko", "kepatuhan"])
def test_b_note_only_for_risk(user, real):
    if real and not real_db_available():
        pytest.skip("DB asli tidak tersedia")
    at = login(user, real=real)
    for lang in ("id", "en"):
        _set(at, "lang", lang)
        for theme in ("light", "dark"):
            _set(at, "theme", theme)
            for page in [p.key for p in allowed_pages([ACCOUNTS[user][1]])]:
                open_page(at, page)
                failed = {n: m for n, m in check_page(at, user, page, lang).items() if m}
                assert not failed, (page, lang, theme, failed)
                # Halaman Portofolio tidak menampilkan alert, jadi keterangan hanya di Kepatuhan
                expected = int(user == "risiko" and page == "compliance")
                assert [c.value for c in at.caption].count(AML_NOTE[lang]) == expected, (page, lang, theme)
                if not expected:
                    assert AML_NOTE[lang] not in page_text(at)


def test_b_note_follows_role_not_data():
    """Filter aturan dan periode tidak mengubah keterangan."""
    at = open_page(login("risiko"), "compliance")
    at.multiselect(key="comp_rules").set_value([])
    at.run()
    assert not at.exception
    assert [c.value for c in at.caption].count(AML_NOTE["id"]) == 1


# =========================================================================
# RLS tetap
# =========================================================================

@pytest.mark.parametrize("user, total", [("risiko", 1476), ("kepatuhan", 1556)])
def test_rls_alert_counts_unchanged(user, total):
    if not real_db_available():
        pytest.skip("DB asli tidak tersedia")
    result = authenticate(user, ACCOUNTS[user][0])
    assert result.ok and result.session is not None
    try:
        with result.session.conn.cursor() as cur:
            # Tanpa WHERE: yang diuji RLS di database, bukan saringan aplikasi
            cur.execute("SELECT count(*), count(*) FILTER (WHERE sensitivity = 'AML') FROM mart.compliance_alerts")
            n_all, n_aml = cur.fetchone()
    finally:
        result.session.conn.close()
    assert n_all == total
    assert (n_aml == 0) == (user == "risiko")
