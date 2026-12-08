"""Otentikasi per user PostgreSQL, deteksi keanggotaan role DB, dan sesi read-only.

Aturan keamanan:
- Menolak login sebagai qb_etl, qb_admin, postgres, superuser, atau role dengan BYPASSRLS.
- Membuka koneksi dengan kredensial user login sehingga Row Level Security PostgreSQL bekerja.
- Mengunci seluruh sesi database ke mode READ ONLY.
- Detail galat teknis dicatat ke logger lokal tanpa pernah mencetak kata sandi.
"""
from __future__ import annotations

import logging
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

import psycopg
from dotenv import load_dotenv

from qb.app.pages_registry import VALID_ROLES, normalize_roles

logger = logging.getLogger("qb.app.auth")

FORBIDDEN_USERS: frozenset[str] = frozenset({"qb_etl", "qb_admin", "postgres"})

# Perbaikan 12 butir 1: akun demo presentasi (sql/dw/73_demo_users.sql). Sandi demo publik untuk
# presentasi lokal; di produksi identitas berasal dari SSO perusahaan.
DEMO_ACCOUNTS: tuple[tuple[str, str, str], ...] = (
    ("eksekutif", "eksekutifacc", "r_exec"),
    ("operasional", "operasionalacc", "r_ops"),
    ("keuangan", "keuanganacc", "r_finance"),
    ("pemasaran", "pemasaranacc", "r_marketing"),
    ("risiko", "risikoacc", "r_risk"),
    ("kepatuhan", "kepatuhanacc", "r_compliance"),
)
DEMO_ACCOUNTS_ENV = "QB_APP_SHOW_DEMO_ACCOUNTS"


def demo_accounts_enabled() -> bool:
    """Expander 'Akun demo' tampil bila env QB_APP_SHOW_DEMO_ACCOUNTS = '1' (bawaan bila tidak diset)."""
    load_dotenv(".env.local", override=False)
    return os.environ.get(DEMO_ACCOUNTS_ENV, "1").strip() == "1"

ROLE_CHECK_SQL = """
SELECT
    current_user AS db_user,
    coalesce(bool_or(u.rolsuper OR u.rolbypassrls), false) AS is_privileged,
    coalesce(
        array_agg(r.rolname ORDER BY r.rolname)
        FILTER (WHERE r.rolname IS NOT NULL AND pg_has_role(current_user, r.oid, 'MEMBER')),
        ARRAY[]::text[]
    ) AS member_roles
FROM pg_roles u
LEFT JOIN pg_roles r
    ON r.rolname IN ('r_exec', 'r_ops', 'r_finance', 'r_marketing', 'r_risk', 'r_compliance')
WHERE u.rolname = current_user
GROUP BY current_user
"""


@dataclass(frozen=True)
class DbAppConfig:
    host: str
    port: int
    dbname: str


@dataclass
class AuthSession:
    username: str
    roles: tuple[str, ...]
    primary_role: str
    conn: Any


@dataclass(frozen=True)
class AuthResult:
    ok: bool
    session: AuthSession | None = None
    error_key: str | None = None


def load_app_db_config() -> DbAppConfig:
    load_dotenv(".env.local", override=False)
    host = os.environ.get("QB_APP_HOST", "localhost").strip() or "localhost"
    port = int(os.environ.get("QB_APP_PORT", "5434"))
    dbname = os.environ.get("QB_APP_DB", "qb_dw").strip() or "qb_dw"
    return DbAppConfig(host=host, port=port, dbname=dbname)


def _default_connect(cfg: DbAppConfig, username: str, password: str) -> Any:
    return psycopg.connect(
        host=cfg.host,
        port=cfg.port,
        dbname=cfg.dbname,
        user=username,
        password=password,
        connect_timeout=5,
        cursor_factory=psycopg.ClientCursor,
    )


def authenticate(
    username: str,
    password: str,
    connect_fn: Callable[[DbAppConfig, str, str], Any] | None = None,
) -> AuthResult:
    clean_user = (username or "").strip()
    if not clean_user or not password:
        return AuthResult(ok=False, error_key="auth.error_empty")

    if clean_user.lower() in FORBIDDEN_USERS:
        logger.warning("Percobaan login ditolak untuk akun non-aplikasi: %s", clean_user)
        return AuthResult(ok=False, error_key="auth.error_generic")

    cfg = load_app_db_config()
    connector = connect_fn or _default_connect
    conn = None
    try:
        conn = connector(cfg, clean_user, password)
        conn.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        conn.commit()
        conn.autocommit = True

        row = conn.execute(ROLE_CHECK_SQL).fetchone()
        if not row:
            conn.close()
            return AuthResult(ok=False, error_key="auth.error_generic")

        db_user, is_privileged, raw_roles = row[0], bool(row[1]), list(row[2] or [])
        if str(db_user).lower() in FORBIDDEN_USERS or is_privileged:
            logger.warning("Akun dengan hak istimewa/bypass RLS ditolak: %s", db_user)
            conn.close()
            return AuthResult(ok=False, error_key="auth.error_generic")

        roles = normalize_roles([r for r in raw_roles if r in VALID_ROLES])
        if not roles:
            logger.warning("Akun %s tidak memiliki keanggotaan peran aplikasi r_*", db_user)
            conn.close()
            return AuthResult(ok=False, error_key="auth.error_generic")

        session = AuthSession(
            username=str(db_user),
            roles=roles,
            primary_role=roles[0],
            conn=conn,
        )
        return AuthResult(ok=True, session=session)
    except Exception as exc:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        logger.error("Kegagalan otentikasi DB untuk user '%s': %s", clean_user, type(exc).__name__)
        return AuthResult(ok=False, error_key="auth.error_generic")


def store_session(state: dict[str, Any], session: AuthSession) -> None:
    old = state.get("auth_session")
    if old is not None and getattr(old, "conn", None) is not None and old.conn is not session.conn:
        try:
            old.conn.close()
        except Exception:
            pass
    state["auth_session"] = session


def clear_session(state: dict[str, Any]) -> None:
    old = state.pop("auth_session", None)
    state.pop("active_page", None)
    if old is not None and getattr(old, "conn", None) is not None:
        try:
            old.conn.close()
        except Exception:
            pass


def get_valid_session(state: dict[str, Any]) -> AuthSession | None:
    session: AuthSession | None = state.get("auth_session")
    if session is None or session.conn is None:
        return None
    if getattr(session.conn, "closed", False):
        clear_session(state)
        return None
    return session


# =========================================================================
# Perbaikan 9b: sesi bertahan saat halaman di-refresh
# =========================================================================
# Refresh browser membuat sesi Streamlit baru (st.session_state kosong) sehingga pengguna
# terlempar ke halaman login. Koneksi DB yang sudah terautentikasi disimpan di registri
# proses server dengan token acak (secrets.token_urlsafe). Browser hanya menyimpan token
# itu di cookie SameSite=Strict; kata sandi tidak pernah disimpan.

SESSION_COOKIE_NAME = "qb_sid"
SESSION_IDLE_TTL_SEC = 8 * 3600  # sesi kedaluwarsa setelah 8 jam tanpa aktivitas
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")


@dataclass
class _RegistryEntry:
    session: AuthSession
    last_seen: float
    prefs: dict[str, Any]


_SESSION_REGISTRY: dict[str, _RegistryEntry] = {}
_REGISTRY_LOCK = threading.Lock()


def _close_quietly(session: AuthSession) -> None:
    try:
        if session.conn is not None and not getattr(session.conn, "closed", False):
            session.conn.close()
    except Exception:
        pass


def _purge_expired(now: float) -> None:
    expired = [tok for tok, e in _SESSION_REGISTRY.items() if now - e.last_seen > SESSION_IDLE_TTL_SEC]
    for tok in expired:
        _close_quietly(_SESSION_REGISTRY.pop(tok).session)


def register_session(session: AuthSession, now: float | None = None) -> str:
    """Daftarkan sesi terautentikasi; kembalikan token acak untuk cookie browser."""
    ts = time.time() if now is None else now
    token = secrets.token_urlsafe(32)
    with _REGISTRY_LOCK:
        _purge_expired(ts)
        _SESSION_REGISTRY[token] = _RegistryEntry(session=session, last_seen=ts, prefs={})
    return token


def resume_session(token: str | None, now: float | None = None) -> tuple[AuthSession, dict[str, Any]] | None:
    """Pulihkan sesi dari token cookie (None bila tidak valid, kedaluwarsa, atau koneksi tertutup)."""
    if not token or not _TOKEN_RE.match(str(token)):
        return None
    ts = time.time() if now is None else now
    with _REGISTRY_LOCK:
        _purge_expired(ts)
        entry = _SESSION_REGISTRY.get(str(token))
        if entry is None:
            return None
        if entry.session.conn is None or getattr(entry.session.conn, "closed", False):
            _SESSION_REGISTRY.pop(str(token), None)
            return None
        entry.last_seen = ts
        return entry.session, dict(entry.prefs)


def update_session_prefs(token: str | None, **prefs: Any) -> None:
    """Simpan halaman aktif/tema/bahasa agar refresh kembali ke tampilan yang sama."""
    if not token:
        return
    with _REGISTRY_LOCK:
        entry = _SESSION_REGISTRY.get(str(token))
        if entry is not None:
            entry.prefs.update({k: v for k, v in prefs.items() if v is not None})
            entry.last_seen = time.time()


def revoke_session(token: str | None) -> None:
    """Logout: hapus token dari registri (koneksi ditutup oleh clear_session)."""
    if not token:
        return
    with _REGISTRY_LOCK:
        _SESSION_REGISTRY.pop(str(token), None)


def build_session_cookie_script(token: str | None, max_age_sec: int = SESSION_IDLE_TTL_SEC) -> str:
    """Skrip kecil untuk menulis (token) atau menghapus (None) cookie sesi di dokumen aplikasi."""
    if token and _TOKEN_RE.match(token):
        cookie = f"{SESSION_COOKIE_NAME}={token}; Max-Age={int(max_age_sec)}; Path=/; SameSite=Strict"
    else:
        cookie = f"{SESSION_COOKIE_NAME}=; Max-Age=0; Path=/; SameSite=Strict"
    return f'<script>(function(){{var w = window.parent || window; w.document.cookie = "{cookie}";}})();</script>'
