"""Tes Perbaikan 12: aplikasi bersih, fokus fungsi DW, akun demo, halaman Pipeline dan Sumber Data."""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from qb.app.auth import DEMO_ACCOUNTS, DEMO_ACCOUNTS_ENV, demo_accounts_enabled
from qb.app.i18n import TRANSLATIONS, role_label, t
from qb.app.pages_registry import VALID_ROLES, allowed_pages, can_access_page, get_page
from qb.app.pipeline_meta import DQ_CHECK_DIMENSION, PIPELINE_EDGES, PIPELINE_TASKS, dq_dimension_for
from tests.test_app_data import MockGrantEnforcingConn, _extract_plotly_specs

ROOT = Path(__file__).resolve().parents[1]
APP_CODE = [ROOT / "app/streamlit_app.py", *sorted((ROOT / "app/views").glob("*.py")), *sorted((ROOT / "qb/app").glob("*.py"))]

NEW_ACCOUNTS = {user: (pw, role) for user, pw, role in DEMO_ACCOUNTS}


# -------------------------------------------------------------------------
# Butir 2: tidak ada lagi Burgundy / ambient / meteor
# -------------------------------------------------------------------------

def test_no_burgundy_or_ambient_in_app_code():
    assert not (ROOT / "qb/app/ambient.py").exists()
    for path in APP_CODE:
        src = path.read_text(encoding="utf-8").lower()
        assert "burgundy" not in src, path
        assert "ambient" not in src, path
        assert "meteor" not in src, path
        assert "motion_enabled" not in src, path


# -------------------------------------------------------------------------
# Butir 1: akun demo
# -------------------------------------------------------------------------

def test_demo_accounts_cover_six_roles_with_human_labels():
    assert sorted(NEW_ACCOUNTS) == sorted(
        ["eksekutif", "operasional", "keuangan", "pemasaran", "risiko", "kepatuhan"]
    )
    assert sorted(r for _, r in NEW_ACCOUNTS.values()) == sorted(VALID_ROLES)
    for user, (pw, role) in NEW_ACCOUNTS.items():
        assert pw == f"{user}acc"
        for lang in ("id", "en"):
            label = role_label(role, lang=lang)
            assert not label.startswith("r_") and not label.startswith("u_")
    sql = (ROOT / "sql/dw/73_demo_users.sql").read_text(encoding="utf-8")
    assert "Sandi demo publik untuk presentasi lokal" in sql
    assert "NOBYPASSRLS" in sql and "NOSUPERUSER" in sql


@pytest.mark.parametrize("env_value, expected", [("1", True), ("0", False), (None, True)])
def test_demo_expander_follows_env(monkeypatch, env_value, expected):
    if env_value is None:
        monkeypatch.delenv(DEMO_ACCOUNTS_ENV, raising=False)
        # .env.local bisa mengisi env; bawaan tanpa nilai = tampil
        monkeypatch.setattr("qb.app.auth.load_dotenv", lambda *a, **k: None, raising=False)
    else:
        monkeypatch.setenv(DEMO_ACCOUNTS_ENV, env_value)
    assert demo_accounts_enabled() is expected

    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.run()
    assert not at.exception
    labels = [e.label for e in at.expander]
    assert (t("auth.demo_title", lang="id") in labels) is expected


# -------------------------------------------------------------------------
# Butir 5: pipeline_meta cocok dengan dags/qb_daily.py
# -------------------------------------------------------------------------

def _parse_dag_tasks() -> list[str]:
    tree = ast.parse((ROOT / "dags/qb_daily.py").read_text(encoding="utf-8"))
    found: list[str] = []

    def _decorator_names(fn: ast.FunctionDef) -> list[ast.expr]:
        return list(fn.decorator_list)

    def _is_task(dec: ast.expr) -> bool:
        return isinstance(dec, ast.Name) and dec.id == "task"

    def _group_id(dec: ast.expr) -> str | None:
        if isinstance(dec, ast.Call) and getattr(dec.func, "id", "") == "task_group":
            for kw in dec.keywords:
                if kw.arg == "group_id":
                    return kw.value.value
        return None

    def _walk(node: ast.AST, group: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef):
                decs = _decorator_names(child)
                if any(_is_task(d) for d in decs):
                    found.append(f"{group}.{child.name}" if group else child.name)
                    continue
                gid = next((g for g in (_group_id(d) for d in decs) if g), None)
                _walk(child, gid if gid else group)
            else:
                _walk(child, group)

    _walk(tree, "")
    return found


def test_pipeline_meta_matches_dag_names_and_order():
    dag_tasks = _parse_dag_tasks()
    assert dag_tasks == [task.full_id for task in PIPELINE_TASKS]
    ids = {task.full_id for task in PIPELINE_TASKS}
    for src, dst in PIPELINE_EDGES:
        assert src in ids and dst in ids
    dag_src = (ROOT / "dags/qb_daily.py").read_text(encoding="utf-8")
    assert '"0 19 * * *"' in dag_src and "catchup=False" in dag_src and "max_active_runs=1" in dag_src
    assert '"retries": 2' in dag_src and "timedelta(minutes=10)" in dag_src
    assert "[x, f] >> i >> q >> dm >> fc >> ps >> rm >> ex >> cb" in dag_src
    for task in PIPELINE_TASKS:
        for field in ("function", "input", "output"):
            id_txt, en_txt = getattr(task, field)
            assert id_txt and en_txt


def test_every_dq_check_has_dimension():
    src = (ROOT / "qb/dq/checks.py").read_text(encoding="utf-8")
    names = re.findall(r'Check\("([a-z0-9_]+)"', src)
    assert len(names) >= 13
    for name in names:
        assert name in DQ_CHECK_DIMENSION, name
        assert dq_dimension_for(name) != "other"
    assert dq_dimension_for("quarantine_by_reason.DUPLICATE_ROW") == "uniqueness"
    assert dq_dimension_for("quarantine_by_reason.INVALID_PRICE") == "validity"
    # 12b butir 4: harga_trade_positif kini dipetakan (Validity); cek tak dikenal tetap "other"
    assert dq_dimension_for("cek_tak_dikenal") == "other"


# -------------------------------------------------------------------------
# Butir 5-6: hak akses halaman
# -------------------------------------------------------------------------

def test_sources_for_all_roles_pipeline_only_ops():
    assert get_page("sources").number == 1
    for role in VALID_ROLES:
        keys = [p.key for p in allowed_pages([role])]
        assert keys[0] == "sources"
        assert can_access_page([role], "pipeline") is (role == "r_ops")
        if role == "r_ops":
            assert keys[-1] == "pipeline"
    sql = (ROOT / "sql/dw/74_pipeline_views.sql").read_text(encoding="utf-8")
    assert "GRANT SELECT ON mart.pipeline_volume TO r_ops;" in sql
    assert sql.count("GRANT ") == 1
    assert "CREATE INDEX" not in sql.upper() and "MATERIALIZED" not in sql.upper()


def test_i18n_parity_all_keys():
    id_keys, en_keys = set(TRANSLATIONS["id"]), set(TRANSLATIONS["en"])
    assert id_keys == en_keys, sorted(id_keys ^ en_keys)[:20]
    for prefix in ("pipeline.", "sources.", "dq_dim.", "purpose.", "kpi_target.", "auth.demo"):
        keys = [k for k in id_keys if k.startswith(prefix)]
        assert keys, prefix
        for k in keys:
            assert TRANSLATIONS["id"][k] and TRANSLATIONS["en"][k], k


# -------------------------------------------------------------------------
# Butir 7: login 6 akun baru, setiap halaman, tema Light dan Dark, maks 1 grafik Plotly
# -------------------------------------------------------------------------

def _connector_new_accounts():
    def _connect(_cfg, username: str, password: str):
        if username not in NEW_ACCOUNTS or password != NEW_ACCOUNTS[username][0]:
            raise RuntimeError("invalid credentials")
        return MockGrantEnforcingConn(username, NEW_ACCOUNTS[username][1])

    return _connect


@pytest.mark.parametrize("user", sorted(NEW_ACCOUNTS))
def test_new_accounts_render_all_pages_light_and_dark(user):
    pw, role = NEW_ACCOUNTS[user]
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=30)
    at.session_state["_test_connect_fn"] = _connector_new_accounts()
    at.run()
    at.text_input(key="login_username").set_value(user)
    at.text_input(key="login_password").set_value(pw)
    at.button(key="btn_login").click()
    at.run()
    assert not at.exception, at.exception

    expected = [p.key for p in allowed_pages([role])]
    nav = [b.key for b in at.sidebar.button if (b.key or "").startswith("nav_")]
    assert nav == [f"nav_{k}" for k in expected]
    sidebar_text = " ".join(m.value for m in at.sidebar.markdown)
    assert role not in sidebar_text  # tidak ada kode r_* mentah sebagai label peran

    for theme_name in ("light", "dark"):
        at.sidebar.selectbox(key="theme").set_value(theme_name)
        at.run()
        assert not at.exception
        for page_key in expected:
            at.sidebar.button(key=f"nav_{page_key}").click()
            at.run()
            assert not at.exception, f"{user} {theme_name} {page_key}: {at.exception}"
            assert at.session_state["active_page"] == page_key
            assert len(_extract_plotly_specs(at)) <= 1, f"{user} {page_key}: lebih dari 1 grafik"
            purpose = [m.value for m in at.markdown if "qb-purpose-box" in m.value and "data-purpose" in m.value]
            assert purpose, f"{user} {page_key}: kotak tujuan tidak ada"
