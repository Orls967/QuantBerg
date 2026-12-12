"""Unit test untuk registri halaman, pemetaan hak akses peran, dan aturan keamanan login."""
from qb.app.auth import AuthSession, authenticate, clear_session, get_valid_session, store_session
from qb.app.pages_registry import (
    PAGES,
    ROLE_MARTS,
    VALID_ROLES,
    allowed_pages,
    can_access_mart,
    can_access_page,
    can_view_aml,
    page_marts_for_roles,
)


def test_six_pages_registered_in_order():
    # Perbaikan 12: "sources" paling atas, "pipeline" di akhir. Perbaikan 13 D4: "etl_process" di urutan kedua
    assert [p.key for p in PAGES] == [
        "sources",
        "etl_process",
        "overview",
        "portfolio",
        "compliance",
        "fee",
        "market",
        "pipeline",
    ]
    assert len(VALID_ROLES) == 6


def test_allowed_pages_per_role_matches_grants():
    expected = {
        "r_exec": ["sources", "etl_process", "overview", "portfolio", "fee", "market"],
        "r_ops": ["sources", "etl_process", "overview", "market", "pipeline"],
        "r_finance": ["sources", "etl_process", "overview", "fee"],
        "r_marketing": ["sources", "etl_process", "portfolio", "fee", "market"],
        "r_risk": ["sources", "etl_process", "portfolio", "compliance"],
        "r_compliance": ["sources", "etl_process", "portfolio", "compliance"],
    }
    for role, exp_pages in expected.items():
        got = [p.key for p in allowed_pages([role])]
        assert got == exp_pages, f"Peran {role}: dapat {got}, seharusnya {exp_pages}"


def test_sub_mart_visibility_within_shared_pages():
    # Overview: finance hanya executive_monthly; ops hanya brokerage_daily; exec keduanya
    assert page_marts_for_roles("overview", ["r_finance"]) == ("executive_monthly",)
    assert page_marts_for_roles("overview", ["r_ops"]) == ("brokerage_daily",)
    assert page_marts_for_roles("overview", ["r_exec"]) == ("executive_monthly", "brokerage_daily")

    # Portfolio: marketing/exec agregat; risk konsentrasi; compliance konsentrasi + per nasabah
    assert page_marts_for_roles("portfolio", ["r_marketing"]) == ("portfolio_performance",)
    assert page_marts_for_roles("portfolio", ["r_risk"]) == ("risk_concentration", "customer_concentration")
    assert set(page_marts_for_roles("portfolio", ["r_compliance"])) == {
        "portfolio_performance_customer",
        "risk_concentration",
        "customer_concentration",
    }

    # Audit hanya untuk r_ops
    assert can_access_mart(["r_ops"], "audit.etl_batch")
    assert can_access_mart(["r_ops"], "audit.dq_result")
    for other in ("r_exec", "r_finance", "r_marketing", "r_risk", "r_compliance"):
        assert not can_access_mart([other], "audit.etl_batch")
        assert not can_access_mart([other], "pipeline_volume")
        assert not can_access_page([other], "pipeline")
    assert can_access_mart(["r_ops"], "pipeline_volume")

    # AML hanya untuk r_compliance
    assert can_view_aml(["r_compliance"])
    assert not can_view_aml(["r_risk"])
    assert not can_view_aml(["r_exec"])


class _DummyConn:
    def __init__(self, row):
        self.row = row
        self.closed = False
        self.autocommit = False
        self.executed = []

    def execute(self, sql, params=None):
        self.executed.append(sql.strip())
        return self

    def fetchone(self):
        return self.row

    def commit(self):
        pass

    def close(self):
        self.closed = True


def test_authenticate_enforces_readonly_and_blocks_etl_admin():
    # qb_etl dan qb_admin wajib ditolak bahkan sebelum menyentuh DB
    for forbidden in ("qb_etl", "qb_admin", "postgres"):
        res = authenticate(forbidden, "secret", connect_fn=lambda *_: _DummyConn((forbidden, False, ["r_exec"])))
        assert not res.ok
        assert res.error_key == "auth.error_generic"

    # Superuser / bypassrls wajib ditolak
    sup_conn = _DummyConn(("u_sneaky", True, ["r_risk"]))
    res_sup = authenticate("u_sneaky", "secret", connect_fn=lambda *_: sup_conn)
    assert not res_sup.ok and sup_conn.closed

    # User valid u_risk -> sesi read-only dengan peran r_risk
    ok_conn = _DummyConn(("u_risk", False, ["r_risk"]))
    res_ok = authenticate("u_risk", "secret", connect_fn=lambda *_: ok_conn)
    assert res_ok.ok and res_ok.session is not None
    assert res_ok.session.roles == ("r_risk",)
    assert ok_conn.autocommit is True
    assert any("READ ONLY" in s for s in ok_conn.executed)

    state = {}
    store_session(state, res_ok.session)
    assert get_valid_session(state) is res_ok.session
    clear_session(state)
    assert ok_conn.closed and get_valid_session(state) is None
