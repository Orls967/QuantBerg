"""Tes Perbaikan 11: anti-kedip putih saat refresh pada tema Dark (Burgundy dihapus di Perbaikan 12)."""
from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from qb.app.theme import (
    DEFAULT_THEME,
    STREAMLIT_THEME_KEY_PREFIX,
    STREAMLIT_THEME_KEY_SUFFIX,
    THEME_PALETTE_STORAGE_KEY,
    THEMES,
    build_theme_storage_script,
)
from tests.test_app_data import _make_connector

ROOT = Path(__file__).resolve().parents[1]


def test_fix11_theme_storage_script_keys_palettes_and_try_catch():
    for name, pal in THEMES.items():
        js = build_theme_storage_script(name)
        assert js.startswith("<script>") and js.endswith("</script>")
        assert "try{" in js and "}catch(e){}" in js
        assert STREAMLIT_THEME_KEY_PREFIX in js
        assert STREAMLIT_THEME_KEY_SUFFIX in js
        assert THEME_PALETTE_STORAGE_KEY in js

        expected_mode = "Light" if name == "light" else "Dark"
        assert json.dumps(json.dumps(expected_mode)) in js

        # Ekstrak payload JSON palet dan cocokkan ke palet tema aktif
        m = re.search(
            rf'ls\.setItem\({re.escape(json.dumps(THEME_PALETTE_STORAGE_KEY))},("(?:[^"\\]|\\.)*")\)',
            js,
        )
        assert m is not None, f"{name}: payload palet tidak ditemukan di script"
        payload = json.loads(json.loads(m.group(1)))
        assert payload["theme"] == name
        assert payload["base"] == expected_mode.lower()
        assert payload["backgroundColor"] == pal.bg_page
        assert payload["secondaryBackgroundColor"] == pal.bg_card
        assert payload["textColor"] == pal.text_primary
        assert payload["primaryColor"] == pal.accent_primary

    # Nilai tema tidak valid aman kembali ke DEFAULT_THEME ('light')
    bad_js = build_theme_storage_script('bad";alert(1)//')
    assert "alert(1)" not in bad_js
    assert f'"theme":"{DEFAULT_THEME}"'.replace('"', '\\"') in bad_js


def test_fix11_early_css_first_element_and_config_toml_light_dark():
    app_src = (ROOT / "app/streamlit_app.py").read_text(encoding="utf-8")
    main_body = app_src[app_src.index("def main()") :]
    assert main_body.index("apply_early_theme_bg(") < main_body.index("st.set_page_config(")
    assert main_body.index("apply_early_theme_bg(") < main_body.index("apply_theme(")
    assert main_body.index("apply_early_theme_bg(") < main_body.index("get_valid_session(")
    assert "build_theme_storage_script(" in main_body

    cfg = tomllib.loads((ROOT / ".streamlit/config.toml").read_text(encoding="utf-8"))
    assert cfg["theme"]["base"] == "light"
    assert cfg["theme"]["backgroundColor"] == THEMES["light"].bg_page
    assert cfg["theme"]["light"]["backgroundColor"] == THEMES["light"].bg_page
    assert cfg["theme"]["light"]["secondaryBackgroundColor"] == THEMES["light"].bg_card
    assert cfg["theme"]["light"]["textColor"] == THEMES["light"].text_primary
    assert cfg["theme"]["light"]["primaryColor"] == THEMES["light"].accent_primary
    assert cfg["theme"]["dark"]["backgroundColor"] == THEMES["dark"].bg_page
    assert cfg["theme"]["dark"]["secondaryBackgroundColor"] == THEMES["dark"].bg_card
    assert cfg["theme"]["dark"]["textColor"] == THEMES["dark"].text_primary
    assert cfg["theme"]["dark"]["primaryColor"] == THEMES["dark"].accent_primary


@pytest.mark.parametrize("theme_name", ["light", "dark"])
def test_fix11_apptest_login_and_compliance_page_all_themes(theme_name: str):
    at = AppTest.from_file(str(ROOT / "app/streamlit_app.py"), default_timeout=15)
    at.session_state["_test_connect_fn"] = _make_connector()
    at.run()
    assert not at.exception

    at.text_input(key="login_username").set_value("u_compliance")
    at.text_input(key="login_password").set_value("valid_pw")
    at.button(key="btn_login").click()
    at.run()
    assert not at.exception

    # Pilih tema di sidebar lalu pindah ke halaman Kepatuhan
    at.sidebar.selectbox(key="theme").select(theme_name)
    at.run()
    assert not at.exception
    assert at.session_state["theme"] == theme_name

    at.sidebar.button(key="nav_compliance").click()
    at.run()
    assert not at.exception

    pal = THEMES[theme_name]
    assert len(at.markdown) > 0
    first_md = at.markdown[0].value
    assert 'id="qb-early-theme-bg"' in first_md
    assert f"background-color: {pal.bg_page} !important;" in first_md
    assert f"background-color: {pal.bg_card} !important;" in first_md
