"""Titik masuk utama aplikasi Streamlit PT QuantBerg Kapital Indonesia."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
import streamlit.components.v1 as components

from qb.app.auth import (
    DEMO_ACCOUNTS,
    SESSION_COOKIE_NAME,
    authenticate,
    build_session_cookie_script,
    clear_session,
    demo_accounts_enabled,
    get_valid_session,
    register_session,
    resume_session,
    revoke_session,
    store_session,
    update_session_prefs,
)
from qb.app.i18n import DEFAULT_LANG, LANG_LABELS, SUPPORTED_LANGS, get_lang, role_label, t
from qb.app.pages_registry import allowed_pages, can_access_page, default_landing_page
from qb.app.theme import (
    DEFAULT_THEME,
    THEME_COOKIE_NAME,
    THEMES,
    apply_early_theme_bg,
    apply_theme,
    build_theme_cookie_script,
    build_theme_storage_script,
)
from qb.app.ui import build_scroll_top_html, render_pending_table_info


PERSISTED_PREF_KEYS: tuple[str, ...] = ("active_page", "theme", "lang")


def _read_session_cookie() -> str | None:
    try:
        return st.context.cookies.get(SESSION_COOKIE_NAME)
    except Exception:
        return None


def _read_theme_hint() -> str | None:
    """Perbaikan 10 butir 4: baca tema dari query param atau cookie qb_theme sebelum render apa pun."""
    try:
        qp = st.query_params.get("theme")
        if isinstance(qp, list):
            qp = qp[0] if qp else None
        if qp in THEMES:
            return str(qp)
    except Exception:
        pass
    try:
        ck = st.context.cookies.get(THEME_COOKIE_NAME)
        if ck in THEMES:
            return str(ck)
    except Exception:
        pass
    return None


def _resume_from_cookie() -> None:
    """Perbaikan 9b: setelah refresh, pulihkan sesi login + halaman/tema/bahasa dari token cookie."""
    if "auth_session" in st.session_state or st.session_state.get("_sid_cookie_clear"):
        return
    token = _read_session_cookie()
    restored = resume_session(token)
    if restored is None:
        return
    session, prefs = restored
    store_session(st.session_state, session)
    st.session_state["_sid"] = token
    for key in PERSISTED_PREF_KEYS:
        if key in prefs and key not in st.session_state:
            st.session_state[key] = prefs[key]


def _init_preferences() -> None:
    if st.session_state.get("lang") not in SUPPORTED_LANGS:
        st.session_state["lang"] = DEFAULT_LANG
    if st.session_state.get("theme") not in THEMES:
        hint = _read_theme_hint()
        st.session_state["theme"] = hint if hint in THEMES else DEFAULT_THEME


def _emit_preference_toasts() -> None:
    """Tampilkan st.toast saat bahasa atau tema diganti setelah muat awal."""
    lang = get_lang()
    theme = st.session_state.get("theme", DEFAULT_THEME)
    prev_lang = st.session_state.get("_toast_prev_lang")
    prev_theme = st.session_state.get("_toast_prev_theme")
    if prev_lang is not None and prev_lang != lang:
        st.toast(t("toast.lang_changed", lang=lang, label=LANG_LABELS[lang]))
    if prev_theme is not None and prev_theme != theme:
        st.toast(t("toast.theme_changed", lang=lang, label=t(f"theme.{theme}", lang=lang)))
    st.session_state["_toast_prev_lang"] = lang
    st.session_state["_toast_prev_theme"] = theme


def _select_page(page_key: str) -> None:
    st.session_state["active_page"] = page_key
    st.session_state["_show_logout_dialog"] = False


def _dismiss_logout_dialog() -> None:
    st.session_state["_show_logout_dialog"] = False


def _render_logout_dialog(lang: str) -> None:
    """Perbaikan 10 butir 6: konfirmasi dialog sebelum mengakhiri sesi aktif."""

    @st.dialog(t("auth.logout_dialog_title", lang=lang), on_dismiss=_dismiss_logout_dialog)
    def _confirm_logout() -> None:
        st.write(t("auth.logout_dialog_body", lang=lang))
        col_yes, col_cancel = st.columns(2)
        with col_yes:
            if st.button(
                t("auth.logout_confirm", lang=lang),
                key="btn_logout_confirm",
                type="primary",
                width="stretch",
            ):
                st.session_state["_show_logout_dialog"] = False
                revoke_session(st.session_state.pop("_sid", None))
                clear_session(st.session_state)
                st.session_state["_sid_cookie_clear"] = True
                st.rerun()
        with col_cancel:
            if st.button(
                t("auth.logout_cancel", lang=lang),
                key="btn_logout_cancel",
                type="secondary",
                width="stretch",
            ):
                _dismiss_logout_dialog()
                st.rerun()

    _confirm_logout()


def _render_preference_controls() -> None:
    lang = get_lang()
    theme_keys = list(THEMES.keys())
    st.selectbox(
        f":material/palette: {t('sidebar.theme', lang=lang)}",
        options=theme_keys,
        format_func=lambda name, _l=lang: t(f"theme.{name}", lang=_l),
        key="theme",
    )
    st.selectbox(
        f":material/translate: {t('sidebar.language', lang=lang)}",
        options=list(SUPPORTED_LANGS),
        format_func=lambda code: LANG_LABELS[code],
        key="lang",
    )


def _render_sidebar_brand() -> None:
    lang = get_lang()
    st.markdown(
        f'<div class="qb-brand-title">{t("app.brand", lang=lang)}</div>'
        f'<div class="qb-brand-subtitle">{t("app.subtitle", lang=lang)}</div>',
        unsafe_allow_html=True,
    )


def _render_demo_accounts(lang: str) -> None:
    """Perbaikan 12 butir 1: expander 'Akun demo' (diatur env QB_APP_SHOW_DEMO_ACCOUNTS, bawaan tampil)."""
    if not demo_accounts_enabled():
        return
    import pandas as pd

    from qb.app.theme import get_palette, render_themed_table

    rows = [
        {
            t("auth.demo_col_user", lang=lang): user,
            t("auth.demo_col_password", lang=lang): pw,
            t("auth.demo_col_role", lang=lang): role_label(role, lang=lang),
        }
        for user, pw, role in DEMO_ACCOUNTS
    ]
    with st.expander(t("auth.demo_title", lang=lang), expanded=False):
        render_themed_table(pd.DataFrame(rows), get_palette(st.session_state.get("theme")), max_height=320)
        st.caption(t("auth.demo_note", lang=lang))


def _render_login_view() -> None:
    lang = get_lang()

    with st.sidebar:
        _render_sidebar_brand()
        st.divider()
        _render_preference_controls()

    if st.session_state.pop("_clear_login_password", False):
        st.session_state["login_password"] = ""

    _, center_col, _ = st.columns([1, 1.4, 1])
    with center_col:
        st.subheader(t("auth.title", lang=lang))
        st.caption(t("auth.caption", lang=lang))
        if st.session_state.pop("_session_expired_notice", False):
            st.warning(t("auth.session_expired", lang=lang))

        # Perbaikan 9b: form -> login hanya saat Enter atau tombol Masuk; berpindah fokus/klik di luar
        # kolom (blur) tidak lagi memicu login otomatis seperti on_change sebelumnya.
        with st.form("login_form", border=True, clear_on_submit=False, enter_to_submit=True):
            username = st.text_input(t("auth.username", lang=lang), key="login_username")
            password = st.text_input(
                t("auth.password", lang=lang),
                type="password",
                key="login_password",
            )
            submitted = st.form_submit_button(
                t("auth.submit", lang=lang),
                key="btn_login",
                type="primary",
                width="stretch",
            )

        if submitted:
            connector = st.session_state.get("_test_connect_fn")
            result = authenticate(username, password, connect_fn=connector)
            if result.ok and result.session is not None:
                revoke_session(st.session_state.pop("_sid", None) or _read_session_cookie())
                store_session(st.session_state, result.session)
                st.session_state["_sid"] = register_session(result.session)
                st.session_state["_sid_cookie_set"] = True
                st.session_state.pop("_sid_cookie_clear", None)
                st.session_state.pop("login_password", None)
                st.session_state.pop("_login_error_key", None)
                st.session_state.pop("_focus_login_password", None)
                landing = default_landing_page(result.session.roles)
                if landing:
                    st.session_state["active_page"] = landing
                st.rerun()
            else:
                st.session_state["_login_error_key"] = result.error_key or "auth.error_generic"
                st.session_state["_clear_login_password"] = True
                st.session_state["_focus_login_password"] = True
                st.rerun()

        err_key = st.session_state.pop("_login_error_key", None)
        if err_key:
            st.error(t(err_key, lang=lang))

        _render_demo_accounts(lang)

        if st.session_state.pop("_focus_login_password", False):
            components.html(
                "<script>"
                "const doc = window.parent && window.parent.document;"
                "if (doc) {"
                "  const pw = doc.querySelector('input[type=\"password\"]');"
                "  if (pw) { pw.focus(); }"
                "}"
                "</script>",
                height=0,
            )


def main() -> None:
    _resume_from_cookie()
    _init_preferences()
    lang = get_lang()
    active_theme = st.session_state["theme"]
    # Perbaikan 11 (fase c): suntikkan CSS latar tema minimal sebagai elemen PERTAMA skrip
    # sebelum set_page_config, CSS penuh (@import font), autentikasi, dan kueri data.
    apply_early_theme_bg(active_theme)
    st.set_page_config(
        page_title=t("app.brand", lang=lang),
        layout="wide",
        initial_sidebar_state="expanded",
    )
    palette = apply_theme(active_theme)
    if st.session_state.get("_theme_cookie_synced") != active_theme:
        st.session_state["_theme_cookie_synced"] = active_theme
        st.html(build_theme_cookie_script(active_theme), unsafe_allow_javascript=True)
        st.html(build_theme_storage_script(active_theme), unsafe_allow_javascript=True)
    _emit_preference_toasts()

    had_session = "auth_session" in st.session_state
    session = get_valid_session(st.session_state)
    if session is None:
        if had_session:
            st.session_state["_session_expired_notice"] = True
            revoke_session(st.session_state.pop("_sid", None))
            st.session_state["_sid_cookie_clear"] = True
        if st.session_state.get("_sid_cookie_clear"):
            st.html(build_session_cookie_script(None), unsafe_allow_javascript=True)
        _render_login_view()
        return

    if st.session_state.pop("_sid_cookie_set", False):
        st.html(build_session_cookie_script(st.session_state.get("_sid")), unsafe_allow_javascript=True)

    pages = allowed_pages(session.roles)
    if not pages:
        clear_session(st.session_state)
        st.error(t("auth.access_denied", lang=lang))
        return

    page_keys = [p.key for p in pages]
    if st.session_state.get("active_page") not in page_keys:
        st.session_state["active_page"] = default_landing_page(session.roles) or page_keys[0]

    selected_page = st.session_state["active_page"]
    update_session_prefs(
        st.session_state.get("_sid"),
        **{k: st.session_state.get(k) for k in PERSISTED_PREF_KEYS},
    )

    with st.sidebar:
        _render_sidebar_brand()
        st.caption(t("sidebar.navigation", lang=lang))
        for page_spec in pages:
            page_label = t(page_spec.title_key, lang=lang)
            st.button(
                page_label,
                icon=page_spec.icon,
                key=f"nav_{page_spec.key}",
                type="primary" if selected_page == page_spec.key else "secondary",
                width="stretch",
                on_click=_select_page,
                args=(page_spec.key,),
            )
        st.divider()
        _render_preference_controls()
        st.divider()

        role_labels = ", ".join(role_label(r, lang=lang) for r in session.roles)
        st.markdown(
            f'<div class="qb-user-box">'
            f'<div class="qb-user-name">{t("sidebar.user_label", lang=lang)}: {session.username}</div>'
            f'<div class="qb-user-role">{t("sidebar.role_label", lang=lang)}: {role_labels}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )
        if st.button(
            t("sidebar.logout", lang=lang),
            icon=":material/logout:",
            key="btn_logout",
            type="secondary",
            width="stretch",
        ):
            st.session_state["_show_logout_dialog"] = True

    if st.session_state.get("_show_logout_dialog"):
        _render_logout_dialog(lang)

    if not can_access_page(session.roles, selected_page):
        st.error(t("auth.access_denied", lang=lang))
        return

    prev_page = st.session_state.get("_last_rendered_page")
    page_changed = prev_page != selected_page
    if page_changed:
        st.session_state["_last_rendered_page"] = selected_page
        st.session_state["_scroll_nonce_seq"] = int(st.session_state.get("_scroll_nonce_seq", 0)) + 1

    # Perbaikan 13 A2: popup info tabel dibuka sebelum isi halaman agar langsung tampil
    render_pending_table_info()
    view_module = importlib.import_module(f"app.views.{selected_page}")
    view_module.render(session, palette)

    # Tugas 1 (Perbaikan 8): Jalankan gulir-ke-atas SETELAH konten halaman dirender, dengan nonce unik
    if page_changed:
        seq = int(st.session_state.get("_scroll_nonce_seq", 1))
        st.html(build_scroll_top_html(selected_page, seq=seq), unsafe_allow_javascript=True)


if __name__ == "__main__":
    main()
