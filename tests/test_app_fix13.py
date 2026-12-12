"""Perbaikan 13: kotak konteks, popup info tabel, tooltip, glosarium, halaman Model dan Proses ETL.

Bagian E: login sebagai keenam akun demo, buka setiap halaman yang diizinkan, setiap pilihan dropdown, di Light dan
Dark, ID dan EN. Memakai DB asli bila akun demo bisa login; bila tidak, memakai koneksi tiruan test_app_data.
"""
from __future__ import annotations

import html
import json
import re
from functools import lru_cache
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from qb.app.auth import DEMO_ACCOUNTS, authenticate
from qb.app.etl_process import CHECK_STAGE_TASK, ETL_STAGES, QUARANTINE_CODES, UNCOUNTED_TABLES
from qb.app.glossary import DETAIL_COLUMNS, GLOSSARY, PAGE_GLOSSARY, SEARCH_COLUMNS, glossary_sections
from qb.app.i18n import TRANSLATIONS, t
from qb.app.model_meta import EDW_DIMS, EDW_FACTS, OLTP_FKS, OLTP_PK, build_galaxy_dot, build_oltp_dot
from qb.app.pages_registry import PURPOSE_TABLES, ROLE_MARTS, VALID_ROLES, allowed_pages, purpose_tables
from qb.app.table_catalog import TABLE_CATALOG, find_table_names, reader_roles, resolve_table_name
from qb.dq.checks import CHECKS
from tests.test_app_data import MockGrantEnforcingConn

ROOT = Path(__file__).resolve().parents[1]
ACCOUNTS = {user: (pw, role) for user, pw, role in DEMO_ACCOUNTS}
DETAIL_SELECTS = ("comp_table_source", "pfc_table_source", "mkt_source", "pl_source")


def _sql(*paths: str) -> str:
    """Isi file SQL tanpa komentar."""
    text = "\n".join((ROOT / p).read_text(encoding="utf-8") for p in paths)
    return re.sub(r"--[^\n]*", "", text)


# =========================================================================
# Pembantu pemeriksaan per halaman (juga dipakai skrip cek DB asli)
# =========================================================================

@lru_cache(maxsize=1)
def real_db_available() -> bool:
    user, pw, _ = DEMO_ACCOUNTS[0]
    result = authenticate(user, pw)
    if result.ok and result.session is not None:
        result.session.conn.close()
    return bool(result.ok)


def _mock_connect(_cfg, username: str, password: str):
    if username not in ACCOUNTS or password != ACCOUNTS[username][0]:
        raise RuntimeError("invalid credentials")
    return MockGrantEnforcingConn(username, ACCOUNTS[username][1])


def login(user: str, real: bool = False) -> AppTest:
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=120)
    if not real:
        at.session_state["_test_connect_fn"] = _mock_connect
    at.run()
    at.text_input(key="login_username").set_value(user)
    at.text_input(key="login_password").set_value(ACCOUNTS[user][0])
    at.button(key="btn_login").click()
    at.run()
    assert not at.exception, at.exception
    return at


def open_page(at: AppTest, page: str) -> AppTest:
    at.sidebar.button(key=f"nav_{page}").click()
    return at.run()


def page_text(at: AppTest) -> str:
    """Teks yang dilihat pengguna: tanpa CSS dan tanpa tag HTML."""
    parts = [m.value for m in at.markdown if "<style" not in m.value]
    for kind in ("caption", "info", "warning", "success", "error", "title"):
        parts += [str(el.value) for el in getattr(at, kind)]
    parts += [b.label or "" for b in at.button]
    parts += [s.label or "" for s in at.selectbox] + [o for s in at.selectbox for o in s.options]
    raw = re.sub(r"<wbr>", "", "\n".join(parts))
    return html.unescape(re.sub(r"<[^>]+>", " ", raw)).replace("\\_", "_").replace("\\*", "*")


def rendered_headers(at: AppTest) -> set[str]:
    body = "\n".join(m.value for m in at.markdown if "<style" not in m.value)
    found = re.findall(r"<th(?: class=\"[^\"]*\")?>(.*?)</th>", body) + re.findall(r'class="qb-link-head">(.*?)</div>', body)
    return {html.unescape(h) for h in found}


def kpi_labels(at: AppTest) -> set[str]:
    return {html.unescape(x) for m in at.markdown for x in re.findall(r'class="qb-kpi-label">(.*?)</div>', m.value)}


def glossary_terms(at: AppTest) -> dict[str, str]:
    body = "\n".join(m.value for m in at.markdown if "qb-glossary" in m.value and "<style" not in m.value)
    return {html.unescape(a): html.unescape(b) for a, b in re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", body)}


def info_buttons(at: AppTest, prefix: str = "tblinfo_") -> set[str]:
    keys = [b.key or "" for b in at.button if (b.key or "").startswith(prefix)]
    return {name for k in keys for name in find_table_names(re.sub(r"^.*?_((?:ops|stg|int|edw|mart|audit)\.)", r"\1", k))}


def _purpose_of(at: AppTest) -> str:
    return next(m for md in at.markdown for m in re.findall(r'data-purpose="([a-z_]+)"', md.value))


def check_page(at: AppTest, user: str, page: str, lang: str) -> dict[int, str]:
    """Cek 1-7 bagian E untuk keadaan halaman saat ini. Nilai '' berarti lulus, selain itu alasan gagal."""
    role = ACCOUNTS[user][1]
    text = page_text(at)
    out = {n: "" for n in range(1, 8)}

    if "Keputusan yang dibantu" in text or "Decision supported" in text:
        out[1] = "baris keputusan masih ada"

    box = [m.value for m in at.markdown if 'class="qb-purpose-box"' in m.value]
    labels = [m.value for m in at.markdown if "qb-links-label" in m.value and "<style" not in m.value]
    expected = set(purpose_tables(_purpose_of(at), [role])) if box else set()
    if len(box) != 1 or f"{t('purpose.label_for', lang=lang)}:" not in box[0]:
        out[2] = "baris Untuk tidak ada"
    elif not any(f"{t('purpose.label_source', lang=lang)}:" in x for x in labels):
        out[2] = "baris Sumber data tidak ada"
    elif not expected or info_buttons(at, "tblinfo_purpose_") != expected:
        out[2] = f"tombol sumber {info_buttons(at, 'tblinfo_purpose_')} != {expected}"
    else:
        # A2: tidak ada nama tabel di halaman tanpa akses ke info
        missing = set(find_table_names(text)) - info_buttons(at)
        if missing:
            out[2] = f"nama tabel tanpa tombol info: {sorted(missing)}"

    n_charts = len(at.get("plotly_chart"))
    if n_charts > 1 or (page == "overview" and "executive_monthly" in ROLE_MARTS[role] and n_charts != 0):
        out[3] = f"{n_charts} grafik"

    bad_ph = [x.placeholder for x in at.text_input if re.search(r"\bID\b", x.placeholder or "")]
    if bad_ph:
        out[4] = f"placeholder {bad_ph}"

    terms = glossary_terms(at)
    undefined = (rendered_headers(at) | kpi_labels(at)) - {k for k, v in terms.items() if v}
    if not terms or undefined:
        out[5] = f"tanpa definisi: {sorted(undefined)}"

    raw_keys = set(re.findall(r"\b[a-z_0-9]+(?:\.[A-Za-z_0-9]+)+\b", text)) & set(TRANSLATIONS["id"])
    if at.exception:
        out[6] = f"exception: {at.exception[0].message}"
    elif raw_keys:
        out[6] = f"kunci i18n mentah: {sorted(raw_keys)}"
    elif bad_err := [e.value for e in at.error if not re.match(r"\*\*Batch \d+\*\*", e.value)]:
        # Kartu merah status batch di Pipeline & ETL adalah isi halaman, bukan kegagalan aplikasi
        out[6] = f"pesan error: {bad_err}"

    nav = [b.key for b in at.sidebar.button if (b.key or "").startswith("nav_")]
    if nav[:2] != ["nav_sources", "nav_etl_process"] or nav != [f"nav_{p.key}" for p in allowed_pages([role])]:
        out[7] = f"menu {nav}"
    elif ("nav_pipeline" in nav) != (user == "operasional") or ("nav_pipeline" in nav and nav[-1] != "nav_pipeline"):
        out[7] = "Pipeline & ETL salah peran atau urutan"
    elif not at.title or at.title[0].value != t(f"page.{page}", lang=lang):
        out[7] = "judul halaman tidak sesuai"
    return out


def check_all_sources(at: AppTest, user: str, page: str, lang: str) -> dict[int, str]:
    """check_page untuk setiap pilihan "Sumber Tabel Detail" di halaman ini."""
    result = check_page(at, user, page, lang)
    for key in DETAIL_SELECTS:
        if not [s for s in at.selectbox if s.key == key]:
            continue
        first = at.selectbox(key=key).value
        codes = {
            "comp_table_source": ["alerts", "summary", "mismatch"],
            "pfc_table_source": ["risk_conc", "cust_conc"] + (["cust_perf"] if user == "kepatuhan" else []),
            "mkt_source": ["market", "cube"],
            "pl_source": ["results", "batches"],
        }[key]
        assert len(codes) == (len(at.selectbox(key=key).options))
        for code in [c for c in codes if c != first] + [first]:
            at.selectbox(key=key).set_value(code)
            at.run()
            for n, msg in check_page(at, user, page, lang).items():
                result[n] = result[n] or (msg and f"[{code}] {msg}")
    return result


# =========================================================================
# E: enam akun x setiap halaman x tema x bahasa
# =========================================================================

@pytest.mark.parametrize("user", sorted(ACCOUNTS))
def test_e_all_accounts_pages_themes_languages(user):
    at = login(user, real=real_db_available())
    for lang in ("id", "en"):
        at.sidebar.selectbox(key="lang").set_value(lang)
        at.run()
        for theme in ("light", "dark"):
            at.sidebar.selectbox(key="theme").set_value(theme)
            at.run()
            for page in [p.key for p in allowed_pages([ACCOUNTS[user][1]])]:
                open_page(at, page)
                failed = {n: m for n, m in check_all_sources(at, user, page, lang).items() if m}
                assert not failed, f"{user} {page} {lang} {theme}: {failed}"


@pytest.mark.parametrize("user", sorted(ACCOUNTS))
def test_e_all_accounts_pages_with_mock(user):
    """Jalur tanpa DB tetap diuji di mesin yang punya DB."""
    at = login(user)
    for page in [p.key for p in allowed_pages([ACCOUNTS[user][1]])]:
        open_page(at, page)
        failed = {n: m for n, m in check_all_sources(at, user, page, "id").items() if m}
        assert not failed, f"{user} {page}: {failed}"


# =========================================================================
# A: kotak konteks dan popup info tabel
# =========================================================================

def test_a1_decision_keys_removed():
    for lang in ("id", "en"):
        assert not [k for k in TRANSLATIONS[lang] if k == "purpose.label_decision" or re.match(r"purpose\..*\.decision$", k)]
    assert set(PURPOSE_TABLES) == {k.split(".")[1] for k in TRANSLATIONS["id"] if re.match(r"purpose\..*\.for$", k)}


def _ddl_tables(sql: str) -> dict[str, str]:
    """Nama objek -> isi definisinya (CREATE TABLE / VIEW / MATERIALIZED VIEW sampai titik koma)."""
    pat = r"CREATE (?:OR REPLACE )?(?:TABLE|MATERIALIZED VIEW|VIEW)\s+(?:IF NOT EXISTS\s+)?([a-z]+\.[a-z0-9_]+)\b(?!%|\s+PARTITION OF)(.*?);"
    return {name: body for name, body in re.findall(pat, sql, flags=re.S)}


ALL_DDL = _ddl_tables(
    _sql("sql/oltp/01_tables.sql", *[str(p.relative_to(ROOT)) for p in sorted((ROOT / "sql/dw").glob("*.sql"))])
)


def test_a2_catalog_matches_ddl_both_ways():
    assert set(TABLE_CATALOG) == set(ALL_DDL)
    for name, info in TABLE_CATALOG.items():
        for col in info.columns:
            assert re.search(rf"\b{col.name}\b", ALL_DDL[name]), f"{name}.{col.name} tidak ada di DDL"
            assert all(col.meaning)
        assert all(info.grain) and all(info.refresh)
        for src in info.sources:
            if src.split(".")[0] in ("ops", "stg", "int", "edw", "mart", "audit"):
                assert src in TABLE_CATALOG, f"{name}: tabel asal {src}"


def test_a2_mart_sources_match_sql():
    for name, info in TABLE_CATALOG.items():
        if info.schema != "mart" or info.kind == "table" or name == "mart.etl_layer_counts":
            continue
        used = {x for x in re.findall(r"(?:FROM|JOIN)\s+((?:edw|int|mart|audit)\.[a-z_]+)", ALL_DDL[name])}
        assert set(info.sources) == used, name


def test_a2_readers_follow_role_marts():
    for name, info in TABLE_CATALOG.items():
        if info.schema == "mart":
            assert set(reader_roles(name)) == {r for r in VALID_ROLES if info.short_name in ROLE_MARTS[r]}
            assert reader_roles(name), name
    assert reader_roles("audit.etl_batch") == ("r_ops",)
    assert reader_roles("stg.orders") == () and reader_roles("edw.fact_order") == ("r_compliance",)
    assert resolve_table_name("audit.etl_batch.row_counts") == "audit.etl_batch"
    assert resolve_table_name("fact_order") == "edw.fact_order" and resolve_table_name("tidak_ada") is None


def _dialog_table(at: AppTest) -> str | None:
    found = [x for m in at.markdown for x in re.findall(r'data-table="([a-z_.]+)"', m.value)]
    assert len(found) <= 1
    return found[0] if found else None


@pytest.mark.parametrize(
    "user, page, key, table",
    [
        ("eksekutif", "overview", "tblinfo_purpose_mart.executive_monthly", "mart.executive_monthly"),
        ("eksekutif", "overview", "tblinfo_kpi_ov_aum_mart.executive_monthly", "mart.executive_monthly"),
        ("eksekutif", "overview", "tblinfo_gloss_mart.brokerage_daily", "mart.brokerage_daily"),
        ("eksekutif", "market", "tblinfo_mkt_source_mart.market_daily", "mart.market_daily"),
        ("operasional", "pipeline", "tblinfo_kpi_pl_quarantine_audit.etl_batch", "audit.etl_batch"),
        ("risiko", "sources", "tblinfo_facts0_edw.fact_order", "edw.fact_order"),
        ("keuangan", "etl_process", "tblinfo_etl_out_clean0_int.customers", "int.customers"),
    ],
)
def test_a2_every_point_opens_the_same_dialog(user, page, key, table):
    at = open_page(login(user), page)
    assert _dialog_table(at) is None
    at.button(key=key).click()
    at.run()
    assert not at.exception, at.exception
    assert _dialog_table(at) == table
    info = TABLE_CATALOG[table]
    text = page_text(at)
    assert info.grain[0] in text and info.refresh[0] in text and info.columns[0].meaning[0] in text
    # Tabel asal membuka isi baru di popup yang sama, lalu bisa kembali
    linked = [s for s in info.sources if s in TABLE_CATALOG]
    if linked:
        at.button(key=f"tblinfo_dlg_1_{linked[0]}").click()
        at.run()
        assert not at.exception
    # Interaksi lain menutup popup
    open_page(at, page)
    assert _dialog_table(at) is None


def test_a2_table_info_then_logout_dialog_do_not_collide():
    at = open_page(login("eksekutif"), "overview")
    at.sidebar.button(key="btn_logout").click()
    at.run()
    at.button(key="tblinfo_purpose_mart.executive_monthly").click()
    at.run()
    assert not at.exception, at.exception
    assert _dialog_table(at) == "mart.executive_monthly"


# =========================================================================
# B: tooltip, tabel, pencarian
# =========================================================================

TOOLTIPS = {
    ("pemasaran", "portfolio"): ["month", "risk_profile", "median_return", "ihsg_return_m", "diff_ihsg", "customers", "p25_p75"],
    ("operasional", "overview"): ["date", "orders", "filled_orders", "filled_value", "rejected_share"],
    ("kepatuhan", "compliance"): ["month", "rule", "alerts", "alert_share"],
    ("keuangan", "fee"): ["month", "fee_actual", "fee_expected", "fee_diff", "fee_waived"],
    ("eksekutif", "market"): ["date", "ihsg_close", "ihsg_change", "sell_orders"],
}


@pytest.mark.parametrize("lang", ["id", "en"])
@pytest.mark.parametrize("user, page", sorted(TOOLTIPS))
def test_b1_tooltips_have_all_lines_and_locale_format(user, page, lang):
    at = login(user)
    at.sidebar.selectbox(key="lang").set_value(lang)
    at.run()
    open_page(at, page)
    (chart,) = at.get("plotly_chart")
    data = json.loads(chart.proto.spec)["data"]
    expected = [t(f"tip.{k}", lang=lang) for k in TOOLTIPS[(user, page)]]
    for i, trace in enumerate(data):
        tpl = trace["hovertemplate"]
        assert tpl.endswith("<extra></extra>") and "%{x" not in tpl and "%{y" not in tpl
        labels = [line.split(": %{")[0] for line in tpl.removesuffix("<extra></extra>").split("<br>")]
        if trace["name"] == t("portfolio.series_ihsg", lang=lang):
            assert labels == [t("tip.month", lang=lang), t("tip.ihsg_return_m", lang=lang)]
        else:
            assert labels == expected, trace["name"]
        # Persen dan Rp mengikuti bahasa: desimal koma (ID) atau titik (EN)
        for cell in [str(c) for c in trace["customdata"][0]]:
            if "%" in cell or cell.endswith(" pp"):
                assert not re.search(r"\d\.\d+ ?(%|pp)" if lang == "id" else r"\d,\d{1,2} ?(%|pp)", cell), cell
    if page == "compliance":
        # customdata[0] tetap kode aturan untuk klik filter, tetapi tidak ditampilkan
        assert {tr["customdata"][0][0] for tr in data} <= {"STRUCTURING", "PASS_THROUGH", "REPEATED_MISMATCH"}
        assert all("customdata[0]" not in tr["hovertemplate"] for tr in data)


def test_b2_b3_monthly_marts_shown_once_and_both_csv_available():
    cases = {
        ("eksekutif", "overview"): ({"brokerage_daily"}, {"ov_csv_tab_exec", "ov_csv_tab"}),
        ("pemasaran", "fee"): ({"churn_cohort"}, {"fee_mkt_csv_tab_promo", "fee_mkt_csv_tab"}),
    }
    for (user, page), (_, csv_keys) in cases.items():
        at = open_page(login(user), page)
        assert not [s for s in at.selectbox if s.key in ("ov_source", "fee_mkt_source")]
        keys = {d.proto.id.split("-")[-1] for d in at.get("download_button")}
        assert csv_keys <= keys, keys
    # Keuangan tidak punya brokerage_daily: tanpa tab Tabel detail, CSV executive_monthly tetap ada
    at = open_page(login("keuangan"), "overview")
    assert [tab.label for tab in at.tabs] == [t("tab.downloads", lang="id"), t("tab.about_data", lang="id")]
    headers = rendered_headers(at)
    assert {t(f"col.{c}", lang="id") for c in DETAIL_COLUMNS["mart.executive_monthly"][1:]} <= headers


def test_b4_search_placeholder_and_columns():
    assert t("common.search_placeholder", lang="id") == "Ketik kata kunci..."
    assert t("common.search_placeholder", lang="en") == "Type a keyword..."
    for lang in ("id", "en"):
        for key in ("common.search", "common.search_placeholder", "common.search_scope_capped", "common.search_columns"):
            assert not re.search(r"\bIDs?\b", TRANSLATIONS[lang][key]), key
    for table, cols in SEARCH_COLUMNS.items():
        assert set(cols) <= set(DETAIL_COLUMNS[table]), table
    at = open_page(login("kepatuhan"), "compliance")
    for code, table in (("alerts", "mart.compliance_alerts"), ("mismatch", "mart.suitability_mismatch")):
        at.selectbox(key="comp_table_source").set_value(code)
        at.run()
        cols = ", ".join(t(f"col.{c}", lang="id") for c in SEARCH_COLUMNS[table])
        assert f"Mencari di kolom: {cols}" in [c.value for c in at.caption]


def test_b5_wide_tables_have_scroll_marker():
    import pandas as pd

    from qb.app.theme import THEMES, build_themed_table_html, build_theme_css

    wide = build_themed_table_html(pd.DataFrame([["a"] * 10], columns=[f"k{i}" for i in range(10)]), THEMES["light"])
    narrow = build_themed_table_html(pd.DataFrame([["a"] * 3], columns=list("xyz")), THEMES["light"])
    assert "qb-scroll-hint" in wide and "qb-scroll-shade" in wide and t("table.scroll_hint") in wide
    assert "qb-scroll-hint" not in narrow
    for palette in THEMES.values():
        css = build_theme_css(palette)
        head = re.search(r"table\.qb-table thead th \{(.*?)\}", css, flags=re.S).group(1)
        assert "white-space: normal" in head


# =========================================================================
# C: glosarium
# =========================================================================

def test_c_glossary_definitions_are_complete_and_short():
    used = set()
    for page, spec in PAGE_GLOSSARY.items():
        variants = {v.split("#")[0]: v for v in spec.variants}
        wanted = [*spec.kpis, *(f"col.{c}" for tbl in spec.details for c in DETAIL_COLUMNS[tbl]), *spec.columns, *spec.terms]
        for i, lang in enumerate(("id", "en")):
            sections = glossary_sections(page, lang)
            shown = {(e.label, e.definition) for _, entries in sections for e in entries}
            for _, entries in sections:  # label ganda berbeda arti hanya boleh antarkelompok (KPI, kolom, istilah)
                assert len({e.label for e in entries}) == len(entries), (page, lang)
            for key in wanted:
                full = variants.get(key, key)
                assert (t(key, lang=lang), GLOSSARY[full][i]) in shown, (page, full)
                used.add(full)
    assert set(GLOSSARY) == used
    for key, pair in GLOSSARY.items():
        for text in pair:
            sentences = [s for s in re.split(r"(?<=[.])\s+(?=[A-Z'(])", text) if s]
            assert 1 <= len(sentences) <= 2, (key, text)
            assert not re.search(r"\b(misalnya|contohnya|mis\.|e\.g\.|for example)", text), key


def test_c1_required_exec_terms_present():
    terms = {e.label for page in ("overview_exec", "portfolio_perf") for _, es in glossary_sections(page, "id") for e in es}
    required = (
        "AUM|AUM (USD)|Kurs USD/IDR|Arus Kas Bersih|Investor|Nasabah Aktif|Nasabah Terdaftar|Order|Order Terpenuhi|"
        "Order Ditolak|Order Batal|Nilai Terpenuhi|Alasan Tolak|Kelas Aset|Grup Kanal|Sisi|Profil Risiko|Jumlah Nasabah|"
        "Imbal Hasil P25|Median Imbal Hasil|Imbal Hasil P75|Porsi Positif|Median Sharpe 12B|Median Drawdown|Imbal Hasil IHSG"
    ).split("|")
    # Kolom rupiah di aplikasi berakhiran "(IDR)", misalnya "Arus Kas Bersih (IDR)"
    assert not [r for r in required if r not in terms and f"{r} (IDR)" not in terms], sorted(terms)


def test_c3_removed_text_and_c4_order():
    at = open_page(login("eksekutif"), "overview")
    text = page_text(at)
    for gone in ("Definisi KPI", "Hak Akses Peran", "read-only"):
        assert gone not in text
    body = next(m.value for m in at.markdown if "qb-glossary" in m.value and "<style" not in m.value)
    assert body.index(t("glossary.group_kpi", lang="id")) < body.index(t("glossary.group_columns", lang="id"))
    assert t("about.window_label", lang="id") in body


def test_c_risk_glossary_does_not_define_aml_rules():
    for lang in ("id", "en"):
        text = " ".join(f"{e.label} {e.definition}" for _, es in glossary_sections("compliance_risk", lang) for e in es)
        assert "Structuring" not in text and "Pass-through" not in text and "AML" not in text


# =========================================================================
# D: model data dan proses ETL
# =========================================================================

def _primary_key(body: str) -> tuple[str, ...]:
    multi = re.search(r"PRIMARY KEY \(([^)]+)\)", body)
    if multi:
        return tuple(c.strip() for c in multi.group(1).split(","))
    return (re.search(r"(?:^|[(,])\s*([a-z_]+)\s+[^,]*?PRIMARY KEY", body, flags=re.S).group(1),)


def test_d2_oltp_diagram_equals_ddl():
    ddl = _ddl_tables(_sql("sql/oltp/01_tables.sql"))
    assert {f"ops.{x}" for x in OLTP_PK} == set(ddl) and len(ddl) == 12
    fks = set()
    for name, body in ddl.items():
        short = name.removeprefix("ops.")
        assert _primary_key(body) == (OLTP_PK[short],), name
        for col, ref in re.findall(r"([a-z_]+)\s+(?:bigint|text|int)[^,]*?REFERENCES\s+ops\.([a-z_]+)", body):
            fks.add((short, col, ref))
    assert fks == set(OLTP_FKS)
    assert _sql("sql/oltp/01_tables.sql").count("REFERENCES") == len(OLTP_FKS)
    dot = build_oltp_dot("#000", "#111", "#222", "#333", "#fff")
    assert {m for m in re.findall(r"^  ([a-z_]+) \[label=", dot, flags=re.M)} == set(OLTP_PK)
    assert set(re.findall(r"^  ([a-z_]+) -> ([a-z_]+) \[dir", dot, flags=re.M)) == {(p, c) for c, _, p in OLTP_FKS}


def test_d2_galaxy_diagram_equals_ddl():
    ddl = _ddl_tables(_sql("sql/dw/40_dims.sql", "sql/dw/50_facts.sql"))
    assert {f"edw.{d.name}" for d in EDW_DIMS} | {f"edw.{f.name}" for f in EDW_FACTS} == set(ddl)
    for d in EDW_DIMS:
        assert _primary_key(ddl[f"edw.{d.name}"]) == (d.pk,), d.name
    sk_owner = {d.pk: d.name for d in EDW_DIMS}
    raw = (ROOT / "sql/dw/50_facts.sql").read_text(encoding="utf-8")
    for f in EDW_FACTS:
        body = ddl[f"edw.{f.name}"]
        assert _primary_key(body) == f.pk, f.name
        cols = re.findall(r"^\s+([a-z_0-9]+)\s+(?:bigint|int|smallint|numeric|text|timestamptz|boolean)", body, flags=re.M)
        expected = {(c, "dim_date" if c.endswith("date_key") else sk_owner[c]) for c in cols if c.endswith(("_sk", "date_key"))}
        assert set(f.fks) == expected, f.name
        assert set(f.measures) <= set(cols), f.name
        comment = re.search(rf"CREATE TABLE edw\.{f.name} \([ ]*(?:-- ([^\n]+))?", raw).group(1)
        if comment:  # fact_fx_daily tidak punya komentar jenis di DDL
            assert comment.startswith(f.kind), f.name
    for lang in ("id", "en"):
        dot = build_galaxy_dot("#000", "#111", "#222", "#333", "#fff", lang=lang)
        assert set(re.findall(r"^  ([a-z_]+) \[label=", dot, flags=re.M)) == {n.removeprefix("edw.") for n in ddl}
        edges = {frozenset(e) for e in re.findall(r"^  ([a-z_]+) -> ([a-z_]+) \[arrowhead", dot, flags=re.M)}
        assert edges == {frozenset((f.name, d)) for f in EDW_FACTS for _, d in f.fks}


def test_d1_sources_page_content():
    assert t("page.sources", lang="id") == "Sumber Data & Model" and t("page.sources", lang="en") == "Data Sources & Model"
    at = open_page(login("pemasaran"), "sources")
    assert len(at.get("graphviz_chart")) == 3
    specs = " ".join(g.proto.spec for g in at.get("graphviz_chart"))
    assert "Ekspor CSV" in specs and "Tableau" not in specs
    marts = {n for n, i in TABLE_CATALOG.items() if i.schema == "mart"}
    assert marts <= info_buttons(at, "tblinfo_marts")
    last = at.expander[-1]
    assert last.label == t("sources.flow_title", lang="id") and last.proto.expanded is False


def test_d3_etl_content_matches_code():
    etl_sql = _sql(*[str(p.relative_to(ROOT)) for p in sorted((ROOT / "sql/etl").glob("*.sql"))])
    dag = (ROOT / "dags/qb_daily.py").read_text(encoding="utf-8")
    assert len(ETL_STAGES) == 9
    order = [dag.index(f"def {task}(") for s in ETL_STAGES for task in s.tasks if f"def {task}(" in dag]
    for stage in ETL_STAGES:
        for task in stage.tasks:
            assert re.search(rf"\b{task}\b", dag), task
        texts = [x for rule in stage.rules for x in rule]
        for name in {*stage.input_tables, *stage.output_tables, *find_table_names(*texts)}:
            assert name in ALL_DDL or name in etl_sql, name
        for name in re.findall(r"\b(?:ops|stg|int|edw|mart|audit)\.[a-z_]+\b", " ".join(texts)):
            assert name in ALL_DDL or name in etl_sql, name
        assert "secara penerapan" not in " ".join(texts).lower()
    assert order == sorted(order)
    quarantine_sql = _sql("sql/etl/10_stg_to_int.sql")
    in_sql = set(re.findall(r"SELECT %\(batch_id\)s, '[a-z_]+', [^']*(?:'\|'[^']*)?'([A-Z_]+)'", quarantine_sql))
    assert set(QUARANTINE_CODES) == in_sql
    assert {c.stage for c in CHECKS} == set(CHECK_STAGE_TASK)
    # Setiap tabel stg, int, edw, dan mart (bukan view) menjadi keluaran salah satu tahap
    outputs = {x for s in ETL_STAGES for x in s.output_tables}
    assert {n for n, i in TABLE_CATALOG.items() if i.schema in ("stg", "int", "edw", "mart") and i.kind != "view"} <= outputs


def test_d3_mart_refresh_matches_sql():
    refreshed = set(re.findall(r"REFRESH MATERIALIZED VIEW CONCURRENTLY (mart\.[a-z_]+)", _sql("sql/etl/50_refresh_marts.sql")))
    assert refreshed == {n for n, i in TABLE_CATALOG.items() if i.kind == "mview"}


def test_d3_layer_counts_view_is_additive_and_hides_alert_totals():
    raw = (ROOT / "sql/dw/75_etl_overview.sql").read_text(encoding="utf-8")
    sql = _sql("sql/dw/75_etl_overview.sql")
    assert not re.search(r"\b(DROP|DELETE|TRUNCATE|ALTER|REVOKE|INSERT|UPDATE|CREATE TABLE|CREATE ROLE)\b", sql)
    counted = set(re.findall(r"count\(\*\)(?:::bigint AS row_count)? FROM ([a-z]+\.[a-z_]+)", sql))
    assert counted == {n for n, i in TABLE_CATALOG.items() if i.schema != "ops" and i.kind != "view"} - UNCOUNTED_TABLES
    assert UNCOUNTED_TABLES == {"mart.compliance_alerts", "mart.compliance_alert_summary"}
    grant = re.search(r"GRANT SELECT ON mart\.etl_layer_counts\s+TO ([^;]+);", sql).group(1)
    assert {r.strip() for r in grant.split(",")} == set(VALID_ROLES)
    assert "tipping-off" in raw


def test_d3_etl_page_survives_missing_view():
    class NoView(MockGrantEnforcingConn):
        def _dispatch(self, norm, params):
            if "etl_layer_counts" in norm:
                raise RuntimeError("relation does not exist")
            super()._dispatch(norm, params)

    import streamlit as st

    st.cache_data.clear()
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=60)
    at.session_state["_test_connect_fn"] = lambda _c, u, _p: NoView(u, ACCOUNTS[u][1])
    at.run()
    at.text_input(key="login_username").set_value("risiko")
    at.text_input(key="login_password").set_value("x")
    at.button(key="btn_login").click()
    at.run()
    open_page(at, "etl_process")
    assert not at.exception
    assert t("etl.counts_error", lang="id") in [w.value for w in at.warning]
