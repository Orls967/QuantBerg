"""Tes Perbaikan 9b: toast terbaca, ikon 'i' terpusat, login hanya via submit, sesi bertahan saat refresh."""
from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from qb.app import auth
from qb.app.auth import (
    SESSION_IDLE_TTL_SEC,
    AuthSession,
    build_session_cookie_script,
    register_session,
    resume_session,
    revoke_session,
    update_session_prefs,
)
from qb.app.theme import THEMES, build_ui_components_css
from tests.test_app_data import _make_connector
from tests.test_app_fix9 import _contrast

ROOT = Path(__file__).resolve().parents[1]


class _Conn:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def test_fix9b_toast_text_readable_in_all_themes():
    for name, pal in THEMES.items():
        css = build_ui_components_css(pal)
        i = css.index('[data-testid="stToast"] [data-testid="stToastText"],')
        block = css[i: css.index("}", i)]
        assert f"-webkit-text-fill-color: {pal.text_primary} !important" in block, name
        assert "font-weight: 600" in block
        assert f"background-color: {pal.bg_card} !important" in css[css.index('[data-testid="stToast"] {'):]
        assert _contrast(pal.text_primary, pal.bg_card) >= 4.5, name


def test_fix9b_kpi_info_icon_centered_single_frame():
    css = build_ui_components_css(THEMES["light"])
    assert '[data-testid="stPopover"] button div[aria-hidden="true"]' in css
    src = (ROOT / "qb/app/ui.py").read_text(encoding="utf-8")
    assert 'st.popover("i", width="content")' in src and 'st.popover("ⓘ"' not in src


def test_fix9b_login_only_on_submit_not_on_field_change():
    calls = []

    def _connect(cfg, username, password):
        calls.append(username)
        return _make_connector()(cfg, username, password)

    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.session_state["_test_connect_fn"] = _connect
    at.run()
    at.text_input(key="login_username").set_value("u_exec")
    at.text_input(key="login_password").set_value("valid_pw")
    at.run()  # setara blur/klik acak: tidak boleh login
    assert "auth_session" not in at.session_state and calls == []
    at.text_input(key="login_username").set_value("u_exec")
    at.text_input(key="login_password").set_value("valid_pw")
    at.button(key="btn_login").click()
    at.run()
    assert at.session_state["auth_session"].username == "u_exec" and calls == ["u_exec"]
    # login mendaftarkan token sesi untuk refresh
    token = at.session_state["_sid"]
    assert resume_session(token) is not None
    src = (ROOT / "app/streamlit_app.py").read_text(encoding="utf-8")
    assert "on_change=_on_password_enter" not in src and 'st.form("login_form"' in src

    # Logout mencabut token: refresh berikutnya kembali ke login (Perbaikan 10 butir 6: konfirmasi dialog)
    at.sidebar.button(key="btn_logout").click()
    at.run()
    at.button(key="btn_logout_confirm").click()
    at.run()
    assert resume_session(token) is None
    assert "auth_session" not in at.session_state


def test_fix9b_session_registry_resume_prefs_expiry_and_revoke():
    s = AuthSession(username="u_exec", roles=("r_exec",), primary_role="r_exec", conn=_Conn())
    tok = register_session(s, now=1000.0)
    assert len(tok) >= 32
    update_session_prefs(tok, active_page="market", theme="dark", lang="en")
    got = resume_session(tok, now=1000.0 + 60)
    assert got is not None and got[0] is s
    assert got[1] == {"active_page": "market", "theme": "dark", "lang": "en"}
    # token tak dikenal / format aneh ditolak
    assert resume_session("bukan-token") is None
    assert resume_session("x" * 40) is None
    assert resume_session(None) is None
    # kedaluwarsa setelah idle TTL: koneksi ditutup
    assert resume_session(tok, now=1000.0 + 60 + SESSION_IDLE_TTL_SEC + 1) is None
    assert s.conn.closed
    # koneksi tertutup -> tidak dipulihkan
    s2 = AuthSession(username="u_ops", roles=("r_ops",), primary_role="r_ops", conn=_Conn())
    tok2 = register_session(s2)
    s2.conn.close()
    assert resume_session(tok2) is None
    tok3 = register_session(AuthSession("u_risk", ("r_risk",), "r_risk", _Conn()))
    revoke_session(tok3)
    assert resume_session(tok3) is None
    assert tok3 not in auth._SESSION_REGISTRY


def test_fix9b_refresh_restores_session_and_page_via_cookie(monkeypatch):
    at0 = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at0.session_state["_test_connect_fn"] = _make_connector()
    at0.run()
    at0.text_input(key="login_username").set_value("u_exec")
    at0.text_input(key="login_password").set_value("valid_pw")
    at0.button(key="btn_login").click()
    at0.run()
    at0.sidebar.button(key="nav_market").click()
    at0.run()
    token = at0.session_state["_sid"]

    # 'Refresh' = sesi Streamlit baru tanpa session_state, hanya membawa cookie qb_sid
    import streamlit as st

    class _Ctx:
        cookies = {auth.SESSION_COOKIE_NAME: token}

    monkeypatch.setattr(st, "context", _Ctx())
    at1 = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at1.run()
    assert not at1.exception
    assert at1.session_state["auth_session"].username == "u_exec"
    assert at1.session_state["active_page"] == "market"
    revoke_session(token)


def test_fix9b_cookie_script_is_strict_and_never_contains_password():
    tok = "A" * 43
    js = build_session_cookie_script(tok)
    assert "qb_sid=" + tok in js and "SameSite=Strict" in js and "Path=/" in js
    assert "Max-Age=0" in build_session_cookie_script(None)
    assert "Max-Age=0" in build_session_cookie_script('x";alert(1)//')  # token tidak valid -> hapus saja
    src = (ROOT / "qb/app/auth.py").read_text(encoding="utf-8")
    reg = src[src.index("class _RegistryEntry"):]
    assert "password" not in reg.split("def build_session_cookie_script")[0]
