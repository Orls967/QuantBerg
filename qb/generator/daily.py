"""Simulator OLTP satu hari (setelah riwayat Jan 2021 - Sep 2026). SIMULASI: di dunia nyata data ini datang dari aplikasi.
Versi ringkas dari generator riwayat: state (saldo, posisi) dihitung dari tabel OLTP untuk akun yang dipilih hari itu,
harga dan NAB dibaca dari file harian. Deterministik per tanggal (seed = tanggal). Aman diulang: tanggal yang sudah
ada di ops.sim_log dilewati, dan tanggal d hanya boleh jalan jika d-1 sudah disimulasikan."""
from collections import Counter
from datetime import date, timedelta
import numpy as np
import psycopg
from qb.config import OLTP_APP_DSN
from qb.extract import files
from qb.generator.behavior import CHANNELS, CH_CDF, FEE_NEW, TAX_SELL, hms
from qb.generator.customers import (FIRST_M, FIRST_F, LAST, DOMAINS, DOMAIN_P, CITIES, CITY_P, OCCUPATIONS, BANKS,
                                    PROFILES, INCOME)
from qb.generator.instruments import BASE_WEIGHT, SYMBOLS
from qb.generator.market import tick
from qb.generator.writer import COLS

FIRST_DAY = date(2026, 10, 1)
MAX_RISK = {"konservatif": 2, "moderat": 4, "agresif": 5}
AMT_MEDIAN = {"konservatif": 2e6, "moderat": 3e6, "agresif": 5e6}
TOPUP_MEDIAN = 2.5e6
STOCK_W = dict(zip(SYMBOLS, BASE_WEIGHT))


def add_bd(d: date, n: int) -> date:
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def _chan(u):
    return CHANNELS[int(np.searchsorted(CH_CDF, u, side="right"))]


def _ts(d, sec):
    return f"{d} {hms(int(min(max(sec, 0), 86399)))}+07"


class Ids:
    def __init__(self, cur):
        q = lambda t, c: cur.execute(f"SELECT coalesce(max({c}), 0) FROM ops.{t}").fetchone()[0]
        self.n = dict(order=q("orders", "order_id"), trade=q("trades", "trade_id"), fee=q("fee_charges", "fee_id"),
                      move=q("cash_movements", "movement_id"), cust=q("customers", "customer_id"),
                      hist=q("customer_profile_history", "hist_id"))

    def __call__(self, k):
        self.n[k] += 1
        return self.n[k]


def _state(cur, acct_ids):
    """Saldo dan posisi akun terpilih, dihitung dari mutasi kas dan trade (sama dengan cara kerja pembukuan)."""
    bal = dict(cur.execute("""
        SELECT a.id, coalesce(c.v, 0) + coalesce(t.v, 0)
        FROM unnest(%(ids)s::bigint[]) a(id)
        LEFT JOIN (SELECT account_id, sum(CASE WHEN movement_type = 'TOPUP' THEN amount ELSE -amount END) v
                   FROM ops.cash_movements WHERE status = 'SUCCESS' AND amount > 0 AND account_id = ANY(%(ids)s)
                   GROUP BY 1) c ON c.account_id = a.id
        LEFT JOIN (SELECT o.account_id,
                          sum(CASE WHEN o.side = 'SELL' THEN tr.gross_amount - coalesce(f.fee, 0)
                                   ELSE -(tr.gross_amount + coalesce(f.fee, 0)) END) v
                   FROM ops.orders o JOIN ops.trades tr USING (order_id)
                   LEFT JOIN (SELECT trade_id, sum(amount) fee FROM ops.fee_charges GROUP BY 1) f USING (trade_id)
                   WHERE o.account_id = ANY(%(ids)s) AND tr.price > 0 GROUP BY 1) t ON t.account_id = a.id
        """, {"ids": acct_ids}).fetchall())
    pos = {}
    for acct, inst, units in cur.execute("""
        SELECT o.account_id, o.instrument_id,
               sum(CASE WHEN o.side = 'BUY' THEN tr.units ELSE -tr.units END)
        FROM ops.orders o JOIN ops.trades tr USING (order_id)
        WHERE o.account_id = ANY(%(ids)s) AND tr.price > 0
        GROUP BY 1, 2 HAVING sum(CASE WHEN o.side = 'BUY' THEN tr.units ELSE -tr.units END) > 0
        """, {"ids": acct_ids}):
        pos.setdefault(acct, {})[inst] = float(units)
    return {k: float(v) for k, v in bal.items()}, pos


def _new_customer_rows(rng, cid, hid, d):
    male = rng.random() < 0.55
    first = str(rng.choice(FIRST_M if male else FIRST_F))
    last = str(rng.choice(LAST))
    name = f"{first} {last}"
    age = float(np.clip(rng.normal(34, 9), 21, 65))
    birth = (np.datetime64(str(d)) - np.timedelta64(int(age * 365.25), "D"))
    ci = int(rng.choice(len(CITIES), p=CITY_P))
    prof = PROFILES[int(rng.choice(3, p=[.3, .4, .3]))]
    inc = INCOME[int(rng.choice(4, p=[.25, .35, .28, .12]))]
    nik = "".join(str(int(x)) for x in rng.integers(0, 10, 16))
    email = f"{first.lower()}.{last.lower()}{int(rng.integers(1, 999))}@{rng.choice(DOMAINS, p=DOMAIN_P)}"
    reg = _ts(d, int(rng.integers(7 * 3600, 22 * 3600)))
    bank = BANKS[int(rng.choice(len(BANKS), p=[.4, .2, .2, .1, .1]))]
    cust = [cid, f"CIF{cid:08d}", name, nik, email, f"08{int(rng.integers(10**9, 10**10))}", str(birth),
            "L" if male else "P", CITIES[ci][0], CITIES[ci][1], str(rng.choice(OCCUPATIONS)), inc, prof,
            "VERIFIED", reg, reg, None]
    acct = [cid, cid, f"SID{int(rng.integers(10**11, 10**12))}", bank, str(int(rng.integers(10**9, 10**10))),
            "ACTIVE", reg, reg]
    hist = [hid, cid, prof, inc, "VERIFIED", CITIES[ci][0], reg]
    return cust, acct, hist, bank, reg


def run(d: date, dsn: str | None = None) -> dict:
    rng = np.random.default_rng(20261001 + d.toordinal())
    stats = Counter()
    with psycopg.connect(dsn or OLTP_APP_DSN) as conn:
        cur = conn.cursor()
        cur.execute("CREATE INDEX IF NOT EXISTS orders_account_idx ON ops.orders (account_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS cash_account_idx ON ops.cash_movements (account_id)")
        logged = {r[0] for r in cur.execute("SELECT sim_date FROM ops.sim_log").fetchall()}
        if d in logged:
            print(f"{d} sudah disimulasikan, dilewati")
            return {"skipped": 1}
        if d != FIRST_DAY and (d - timedelta(days=1)) not in logged:
            raise RuntimeError(f"{d - timedelta(days=1)} belum disimulasikan; jalankan berurutan")

        px = files.read_daily_prices(d)
        trading = bool((px["symbol"] == "IHSG").any())
        price = {r.symbol: (float(r.close), float(r.high), float(r.low)) for r in px.itertuples()}
        nav_df = files.read_nav(str(d), str(d + timedelta(days=1)))
        nav = {r.fund_code: float(r.nav) for r in nav_df.itertuples()}
        if trading and (not price or not nav):
            raise RuntimeError(f"harga/NAB {d} belum ada: jalankan fetch_prices dan append_nav dulu")

        inst = {r[0]: r for r in cur.execute(
            "SELECT instrument_id, symbol, asset_class, risk_level, lot_size FROM ops.instruments "
            "WHERE asset_class IN ('SAHAM', 'REKSA_DANA') AND is_tradable").fetchall()}
        ids = Ids(cur)
        R = dict(orders=[], trades=[], fees=[], cash=[])
        upd_orders = []

        def fill(oid, acct, iid, side, units, amount, tsec, forced_day=None):
            """Buat trade + fee untuk order yang terisi pada hari d. Return True jika berhasil."""
            _, sym, cls, _, lot = inst[iid]
            if cls == "SAHAM":
                c, h, l = price[sym]
                px_ = float(np.clip(tick(l + rng.random() * (h - l)), l, h))
                shares, gross, settle = units, round(px_ * units, 2), add_bd(d, 2)
            else:
                px_ = nav[sym]
                shares = round(amount / px_, 4) if side == "BUY" else units
                gross, settle = round(shares * px_, 2), add_bd(d, 1)
            tid = ids("trade")
            stamp = _ts(d, tsec)
            R["trades"].append([tid, oid, stamp, shares, px_, gross, str(settle), stamp, stamp])
            if cls == "SAHAM":
                R["fees"].append([ids("fee"), tid, "BROKER", round(gross * FEE_NEW, 2), stamp, stamp])
                if side == "SELL":
                    R["fees"].append([ids("fee"), tid, "TAX_PPH", round(gross * TAX_SELL, 2), stamp, stamp])
            return shares, gross

        # 1) order OPEN dari hari sebelumnya terisi pagi ini
        if trading:
            for oid, acct, iid, side, units, amount in cur.execute(
                    "SELECT order_id, account_id, instrument_id, side, order_units, order_amount "
                    "FROM ops.orders WHERE status = 'OPEN' ORDER BY order_id").fetchall():
                if iid not in inst or inst[iid][1] not in (price if inst[iid][2] == "SAHAM" else nav):
                    continue
                fill(oid, acct, iid, side, float(units) if units is not None else None,
                     float(amount) if amount is not None else None, 9 * 3600 + int(rng.integers(60, 3000)))
                tsec = 9 * 3600 + 3100
                upd_orders.append(["FILLED", _ts(d, tsec), oid])
                stats["open_filled"] += 1

        # 2) pendaftaran nasabah baru
        n_new = int(rng.poisson(11 if trading else 5))
        new_c, new_a, new_h = [], [], []
        for _ in range(n_new):
            cid = ids("cust")
            c, a, h, bank, reg = _new_customer_rows(rng, cid, ids("hist"), d)
            new_c.append(c); new_a.append(a); new_h.append(h)
            amt = float(np.clip(np.exp(np.log(6e6) + 0.9 * rng.standard_normal()), 5e5, 2.5e8))
            R["cash"].append([ids("move"), cid, "TOPUP", round(round(amt / 50000) * 50000, 2), bank,
                              _chan(rng.random()), "SUCCESS", reg, reg])
        stats["customers_new"] = n_new

        # 3) akun aktif -> sampel pelaku hari ini
        act = cur.execute(
            "SELECT a.account_id, c.risk_profile, a.rdn_bank FROM ops.accounts a "
            "JOIN ops.customers c USING (customer_id) WHERE a.status = 'ACTIVE' AND c.closed_at IS NULL "
            "AND a.account_id <= %s ORDER BY a.account_id", (ids.n["cust"] - n_new,)).fetchall()
        n_act = len(act)
        n_ord = min(int(rng.poisson(0.045 * n_act)), n_act) if trading else 0
        n_cash = min(int(rng.poisson(0.012 * n_act)), n_act)
        pick = rng.choice(n_act, max(n_ord, 1), replace=False)
        cash_pick = rng.choice(n_act, n_cash, replace=False)
        sel = sorted({act[int(i)][0] for i in pick} | {act[int(i)][0] for i in cash_pick})
        bal, pos = _state(cur, sel) if sel else ({}, {})
        info = {a[0]: (a[1], a[2]) for a in act}

        # 4) top-up dan penarikan dana (juga di akhir pekan)
        for i in cash_pick:
            acct, _, bank = act[int(i)]
            if bal.get(acct, 0) > 1e6 and rng.random() < 0.25:
                amt = float(np.floor(bal[acct] * rng.uniform(0.2, 0.9) / 100000) * 100000)
                if amt >= 100000:
                    ok = rng.random() > 0.01
                    R["cash"].append([ids("move"), acct, "WITHDRAW", amt, bank, _chan(rng.random()),
                                      "SUCCESS" if ok else "FAILED", _ts(d, int(rng.integers(28800, 68400))), _ts(d, 69000)])
                    bal[acct] -= amt if ok else 0
                    continue
            amt = float(min(np.ceil(np.exp(np.log(TOPUP_MEDIAN) + 0.8 * rng.standard_normal()) / 100000) * 100000, 4.5e8))
            t = _ts(d, int(rng.integers(25200, 79200)))
            R["cash"].append([ids("move"), acct, "TOPUP", amt, bank, _chan(rng.random()), "SUCCESS", t, t])
            bal[acct] = bal.get(acct, 0) + amt

        # 5) order reguler
        stock_ids = [k for k, v in inst.items() if v[2] == "SAHAM"]
        fund_ids = [k for k, v in inst.items() if v[2] == "REKSA_DANA"]
        for i in sorted((int(x) for x in pick), key=lambda _: rng.random()) if n_ord else []:
            acct, prof, bank = act[i]
            u = rng.random(12)
            sec = int(9 * 3600 + u[6] / 0.55 * 10800) if u[6] < 0.55 else int(13.5 * 3600 + (u[6] - 0.55) / 0.45 * 8400)
            held = pos.get(acct, {})
            side = "SELL" if (held and u[0] < 0.30) else "BUY"
            mm = False
            if side == "SELL":
                iid = list(held)[int(u[1] * len(held))]
                cls = inst[iid][2]
                units = held[iid] if u[2] < 0.5 else (held[iid] * 0.5)
                if cls == "SAHAM":
                    units = float(int(units // 100) * 100)
                    if units < 100:
                        continue
                    amount = None
                else:
                    units, amount = round(units, 4), None
            else:
                limit = MAX_RISK.get(prof, 2)
                mm = prof != "agresif" and u[3] < 0.07
                if mm:
                    limit += 1
                cand = [k for k in stock_ids + fund_ids if inst[k][3] <= limit]
                if not cand:
                    continue
                w = np.array([STOCK_W.get(inst[k][1], 3.0) if inst[k][2] == "SAHAM" else 3.0 for k in cand])
                iid = cand[int(np.searchsorted(np.cumsum(w), u[4] * w.sum()))]
                cls = inst[iid][2]
                budget = float(np.exp(np.log(AMT_MEDIAN.get(prof, 3e6)) + 0.8 * rng.standard_normal()))
                if cls == "SAHAM":
                    lots = max(1, int(budget / (price[inst[iid][1]][0] * 100)))
                    units, amount = float(lots * 100), None
                else:
                    units, amount = None, float(max(100000, round(budget / 50000) * 50000))
            sym = inst[iid][1]
            if (sym not in price) if cls == "SAHAM" else (sym not in nav):
                continue
            su = u[5]
            status = ("REJECTED" if su < 0.03 else "CANCELED" if su < 0.07 else "EXPIRED" if su < 0.08
                      else "PARTIAL" if su < 0.085 else "FILLED")
            reason = None
            if status == "REJECTED":
                reason = "ARA_ARB" if cls == "SAHAM" else "MINIMUM_PEMBELIAN" if side == "BUY" else "UNIT_TIDAK_CUKUP"
            elif status in ("FILLED", "PARTIAL") and cls == "REKSA_DANA" and sec >= 13 * 3600:
                status = "OPEN"                                  # lewat 13:00: menunggu NAB hari bursa berikutnya
            elif status in ("FILLED", "PARTIAL") and cls == "SAHAM" and sec >= 15 * 3600 + 3000:
                status = "OPEN"
            if side == "BUY" and status in ("FILLED", "PARTIAL"):
                need = (units * price[sym][1] * 1.003) if cls == "SAHAM" else amount + 1
                if need > bal.get(acct, 0):
                    amt = float(min(np.ceil(max(need - bal.get(acct, 0), np.exp(np.log(TOPUP_MEDIAN) + 0.7 * rng.standard_normal())) / 100000) * 100000, 4.5e8))
                    t = _ts(d, max(0, sec - int(rng.integers(60, 1800))))
                    R["cash"].append([ids("move"), acct, "TOPUP", amt, bank, _chan(u[8]), "SUCCESS", t, t])
                    bal[acct] = bal.get(acct, 0) + amt
            oid = ids("order")
            created = _ts(d, sec)
            updated = created
            if status == "CANCELED":
                updated = _ts(d, sec + int(60 + u[11] * 1700))
            elif status == "EXPIRED":
                updated = _ts(d, max(sec + 60, 16 * 3600 + 900))
            elif status == "REJECTED":
                updated = _ts(d, sec + 1)
            if status in ("FILLED", "PARTIAL"):
                sh, gross = fill(oid, acct, iid, side, units, amount, sec + 2 + int(u[11] * 4))
                if side == "BUY":
                    bal[acct] = bal.get(acct, 0) - gross
                    held[iid] = held.get(iid, 0) + sh
                    pos[acct] = held
                else:
                    bal[acct] = bal.get(acct, 0) + gross
                    held[iid] = held.get(iid, 0) - sh
                    if held[iid] <= 1e-6:
                        held.pop(iid, None)
                updated = _ts(d, sec + 2 + int(u[11] * 4))
            R["orders"].append([oid, acct, iid, _chan(u[8]), None, side, "LIMIT" if (cls == "SAHAM" and u[7] > 0.6) else "MARKET",
                                units, amount, float(tick(price[sym][1])) if (cls == "SAHAM" and u[7] > 0.6) else None,
                                status, reason, bool(mm and u[9] < 0.5), created, updated])
            stats[f"status_{status}"] += 1
            stats["orders"] += 1

        # 6) perubahan profil risiko (bahan SCD2)
        changes = []
        if trading and n_act:
            for i in rng.choice(n_act, int(rng.poisson(5)), replace=False):
                acct = act[int(i)][0]
                new = str(rng.choice([p for p in PROFILES if p != act[int(i)][1]]))
                t = _ts(d, int(rng.integers(32400, 61200)))
                changes.append([new, t, acct])
                new_h.append([ids("hist"), acct, new, None, "VERIFIED", None, t])
            stats["profile_changes"] = len(changes)

        # 7) tulis semuanya dalam satu transaksi
        def copy(table, rows):
            if rows:
                with cur.copy(f"COPY ops.{table} ({COLS[table]}) FROM STDIN") as cp:
                    for r in rows:
                        cp.write_row(r)

        copy("customers", new_c)
        copy("accounts", new_a)
        # baris riwayat perubahan profil butuh income_band & city saat ini
        for h in new_h:
            if h[3] is None:
                row = cur.execute("SELECT income_band, city FROM ops.customers WHERE customer_id = %s", (h[1],)).fetchone()
                h[3], h[5] = row
        copy("customer_profile_history", new_h)
        copy("cash_movements", R["cash"])
        copy("orders", R["orders"])
        copy("trades", R["trades"])
        copy("fee_charges", R["fees"])
        if upd_orders:
            cur.executemany("UPDATE ops.orders SET status = %s, updated_at = %s WHERE order_id = %s", upd_orders)
        if changes:
            cur.executemany("UPDATE ops.customers SET risk_profile = %s, updated_at = %s "
                            "WHERE customer_id = (SELECT customer_id FROM ops.accounts WHERE account_id = %s)", changes)
        cur.execute("INSERT INTO ops.sim_log (sim_date) VALUES (%s)", (d,))
        conn.commit()
    stats.update(trades=len(R["trades"]), cash=len(R["cash"]))
    print(f"simulasi {d}: " + ", ".join(f"{k}={v}" for k, v in sorted(stats.items())))
    return dict(stats)
