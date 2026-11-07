"""Simulasi perilaku nasabah per hari bursa (inti generator).
State (saldo, posisi, nasabah aktif) disimpan di array numpy; baris OLTP ditumpuk di buffer dan
ditulis per bulan oleh writer. Semua angka acak berasal dari satu rng ber-seed, jadi hasilnya identik."""
from collections import Counter
import bisect
import numpy as np
import pandas as pd
from qb.generator.customers import (PROFILES, INCOME, BANKS, CITY_NAMES, CITY_PROV, PROMO_IDX, ts_str)
from qb.generator.instruments import (N_STOCK, N_FUND, N_INST, FUND_CODES, BASE_WEIGHT, PROMO_BY_MONTH, SYMBOLS)
from qb.generator.market import tick

# ---- parameter yang bisa dikalibrasi
P_SELL_BASE, P_SELL_TRIGGER = 0.25, 0.55          # peluang jual jika punya posisi / ada posisi rugi >15% atau untung >25%
MISMATCH_P = {0: 0.24, 1: 0.20, 2: 0.0}           # peluang beli di atas batas risiko profil
STOCK_SHARE = {1: 0.90, 2: 0.94}                  # porsi order saham (di luar mismatch) untuk moderat dan agresif
AMT_MEDIAN = {0: 2e6, 1: 3e6, 2: 5e6}             # nominal beli median (Rp)
TOPUP_MEDIAN = 2.5e6
CHANNELS = ["APP_ANDROID", "APP_IOS", "WEB"]
CH_CDF = [0.45, 0.75, 1.0]
FEE_OLD, FEE_NEW, TAX_SELL = 0.0015, 0.0013, 0.001
TYPE_W = {"PU": 0.3, "PT": 0.3, "CP": 0.2, "SH": 0.2}
MI_W = {"ARK": 0.5, "BNT": 0.3, "LTR": 0.2}


def _cdf(cols):
    w = np.array([TYPE_W[FUND_CODES[c - N_STOCK].split("-")[1]] * MI_W[FUND_CODES[c - N_STOCK].split("-")[0]]
                  for c in cols])
    return list(cols), list(np.cumsum(w / w.sum()))


F_ALL = _cdf(range(N_STOCK, N_INST))
F_PUPT = _cdf([N_STOCK + k for k, c in enumerate(FUND_CODES) if c.split("-")[1] in ("PU", "PT")])
F_CPSH = _cdf([N_STOCK + k for k, c in enumerate(FUND_CODES) if c.split("-")[1] in ("CP", "SH")])


def pick_fund(tbl, u):
    return tbl[0][min(bisect.bisect(tbl[1], u), len(tbl[0]) - 1)]


def hms(sec):
    return f"{sec // 3600:02d}:{sec // 60 % 60:02d}:{sec % 60:02d}"


class Buffers:
    def __init__(self):
        self.orders, self.trades, self.fees, self.cash = [], [], [], []
        self.hist, self.upd_cust, self.upd_acct, self.upd_inst, self.inst_hist = [], [], [], [], []


class Sim:
    def __init__(self, rng, days, mkt, coh, lq, revisions):
        self.rng, self.days, self.mkt, self.coh = rng, days, mkt, coh
        self.D, N = len(days), coh.N
        self.units = np.zeros((N, N_INST))
        self.cost = np.zeros((N, N_INST))
        self.balance = np.zeros(N)
        self.registered = np.zeros(N, bool)
        self.active = np.zeros(N, bool)
        self.reg_day = np.full(N, 10 ** 6)
        self.start_day = np.full(N, 10 ** 6)          # hari pertama boleh bertransaksi
        self.profile, self.income, self.city = coh.profile.copy(), coh.income.copy(), coh.city.copy()
        self.prop = coh.prop.copy()
        self.n_pos = np.zeros(N, int)
        self.ad_amt, self.ad_col = np.zeros(N), np.full(N, -1)
        self.seen_fund = np.zeros(N, bool)
        self.churn_day, self.force = np.full(N, -1), np.zeros(N, bool)
        self.reg_ptr = self.ev_ptr = self.sp_ptr = 0
        self.lq = lq.copy()
        self.rev = {}
        for di, j, flag in revisions:
            self.rev.setdefault(di, []).append((j, flag))
        self.next_id = dict(order=1, trade=1, fee=1, move=1, hist=N + 1, inst_hist=100)
        self.buf = Buffers()
        self.stats = Counter()
        self.ledger = []
        self.struct_total = {}
        self.pending = {}                          # kredit hasil jual reksa dana yang baru efektif di hari NAB
        # jendela panic (rule 5): hari kejadian + 3 hari bursa sesudahnya
        self.panic_win = np.zeros(self.D, bool)
        self.panic_start = {}
        until = -1
        for di in range(self.D):
            if mkt.panic_event[di] and di > until:
                self.panic_start[di] = True
                until = di + 3
                self.panic_win[di + 1: di + 4] = True
        # tanggal auto-debit: hari bursa pertama dengan tanggal >= 25 tiap bulan
        self.ad_days = set()
        ds = pd.Series(days, index=days)
        for _, g in ds.groupby([days.year, days.month]):
            hit = g[g.index.day >= 25]
            if len(hit):
                self.ad_days.add(int(days.get_loc(hit.index[0])))

    # ------------------------------------------------------------ util
    def take(self):
        b, self.buf = self.buf, Buffers()
        return b

    def _id(self, name):
        v = self.next_id[name]
        self.next_id[name] = v + 1
        return v

    def _cash(self, i, mtype, amt, stamp, chan, status="SUCCESS"):
        self.buf.cash.append([self._id("move"), int(i) + 1, mtype, round(float(amt), 2), BANKS[self.coh.bank[i]],
                              chan, status, stamp, stamp])
        self.stats[f"cash_{mtype}_{status}"] += 1

    def _chan(self, u):
        return CHANNELS[bisect.bisect(CH_CDF, u)]

    # ------------------------------------------------------------ peristiwa harian
    def _register(self, i, di):
        c, rng = self.coh, self.rng
        self.registered[i] = self.active[i] = True
        self.reg_day[i] = di
        self.start_day[i] = di if c.is_opening[i] else di + 1      # tidak boleh trading sebelum jam pendaftaran
        if self.prop[i] > 0.05 or rng.random() < 0.5:
            amt = float(np.clip(np.exp(np.log(6e6) + 0.9 * rng.standard_normal()), 5e5, 2.5e8))
            amt = round(amt / 50000) * 50000
            if c.is_opening[i]:
                sec = int(rng.integers(0, 33 * 86400)) // 86400 * 86400 + int(rng.integers(7 * 3600, 22 * 3600))
                stamp = ts_str(np.datetime64("2020-12-01T00:00:00") + np.timedelta64(sec, "s"))
            else:
                stamp = ts_str(c.reg_ts[i] + np.timedelta64(int(rng.integers(300, 10800)), "s"))
            self.balance[i] += amt
            self._cash(i, "TOPUP", amt, stamp, self._chan(rng.random()))

    def _apply_event(self, k):
        c = self.coh
        i, kind, val = int(c.ev_idx[k]), c.ev_kind[k], c.ev_val[k]
        stamp = ts_str(c.ev_ts[k])
        if kind == "profile":
            self.profile[i] = val
        elif kind == "income":
            self.income[i] = val
        else:
            self.city[i] = val
        city_name = CITY_NAMES[self.city[i]]
        self.buf.upd_cust.append([PROFILES[self.profile[i]], INCOME[self.income[i]], city_name,
                                  CITY_PROV[self.city[i]], stamp, i + 1])
        self.buf.hist.append([self._id("hist"), i + 1, PROFILES[self.profile[i]], INCOME[self.income[i]],
                              "VERIFIED", city_name, stamp])
        self.stats[f"event_{kind}"] += 1

    def _revision(self, di):
        ds = self.mkt.date_str(di)
        for j, flag in self.rev.get(di, []):
            self.lq[j] = flag
            risk = 4 if flag else 5
            stamp = f"{ds} 08:30:00+07"
            self.buf.upd_inst.append([risk, bool(flag), stamp, j + 2])
            self.buf.inst_hist.append([self._id("inst_hist"), j + 2, risk, bool(flag), "UTAMA", stamp])
            self.stats["lq45_changes"] += 1

    def _special(self, k):
        d, i, kind, seq = self.coh.specials[k]
        if not self.active[i]:
            self.stats["special_skipped"] += 1
            return
        rng, ds = self.rng, str(d)
        day = lambda off: str(d + np.timedelta64(off, "D"))
        if kind == "STRUCT":                               # satu top-up per hari, masing-masing < Rp500 juta
            amt = float(rng.integers(130, 191) * 1_000_000)
            self.balance[i] += amt
            self._cash(i, "TOPUP", amt, f"{ds} {hms(int(rng.integers(36000, 61200)))}+07", self._chan(rng.random()))
            self.struct_total[int(i)] = self.struct_total.get(int(i), 0.0) + amt
            if seq == 3:
                self.ledger.append(("STRUCTURING", "cash_movements", int(i) + 1,
                                    f"4 top-up mulai {day(-3)}, total {self.struct_total[int(i)]:,.0f}"))
        else:
            amt = float(rng.integers(100, 401) * 1_000_000)
            self.balance[i] += amt
            self._cash(i, "TOPUP", amt, f"{ds} {hms(int(rng.integers(36000, 50400)))}+07", "WEB")
            out = round(amt * float(rng.uniform(0.90, 0.98)), 2)
            self.balance[i] -= out
            self._cash(i, "WITHDRAW", out, f"{day(int(rng.integers(1, 4)))} {hms(int(rng.integers(36000, 50400)))}+07", "WEB")
            self.ledger.append(("PASS_THROUGH", "cash_movements", int(i) + 1, f"{ds}, top-up {amt:,.0f}, tarik {out:,.0f}"))

    def _forced_sells(self, di):
        """Nasabah yang sudah memutuskan keluar (churn) melikuidasi sisa posisinya, lalu menarik saldo."""
        rows = np.flatnonzero(self.force & (self.n_pos > 0))
        for i in rows:
            if self.rng.random() < 0.5:
                for col in np.flatnonzero(self.units[i] > 0):
                    self._execute(int(i), int(col), "SELL", False, di, self.rng.random(12).tolist(),
                                  self.rng.standard_normal(2).tolist(), forced=True,
                                  sec_fixed=int(self.rng.integers(9 * 3600, 9 * 3600 + 300)))

    def _churn_out(self, di):
        for i in np.flatnonzero(self.churn_day == di):
            ds = self.mkt.date_str(di)
            bal = float(self.balance[i])
            amt = np.floor(bal * float(self.rng.uniform(0.90, 1.0)) / 1000) * 1000
            if amt >= 100000:
                self.balance[i] -= amt
                self._cash(i, "WITHDRAW", amt, f"{ds} {hms(int(self.rng.integers(32400, 54000)))}+07", self._chan(self.rng.random()))
            self.active[i] = False
            self.force[i] = False
            self.churn_day[i] = -1
            self.buf.upd_acct.append(["DORMANT", f"{ds} 15:00:00+07", int(i) + 1])
            self.stats["churned"] += 1

    def _autodebit(self, di):
        ds = self.mkt.date_str(di)
        for i in np.flatnonzero((self.ad_amt > 0) & self.active):
            amt = float(self.ad_amt[i])
            sec = int(self.rng.integers(9 * 3600, 9 * 3600 + 2400))
            self.balance[i] += amt
            self._cash(i, "TOPUP", amt, f"{ds} {hms(sec - 600)}+07", "SYSTEM")
            self._execute(int(i), int(self.ad_col[i]), "BUY", False, di, self.rng.random(12).tolist(),
                          self.rng.standard_normal(2).tolist(), auto=amt, sec_fixed=sec)

    def _random_withdrawals(self, di):
        ds = self.mkt.date_str(di)
        cand = np.flatnonzero(self.active & (self.balance > 1e6))
        if not len(cand):
            return
        for i in self.rng.choice(cand, int(self.rng.binomial(len(cand), 0.0006)), replace=False):
            amt = np.floor(self.balance[i] * float(self.rng.uniform(0.2, 0.9)) / 100000) * 100000
            if amt < 100000:
                continue
            ok = self.rng.random() > 0.01
            if ok:
                self.balance[i] -= amt
            self._cash(i, "WITHDRAW", amt, f"{ds} {hms(int(self.rng.integers(28800, 68400)))}+07",
                       self._chan(self.rng.random()), "SUCCESS" if ok else "FAILED")

    # ------------------------------------------------------------ keputusan order
    def _decide(self, i, di, u, cdfs, panic, c_row):
        prof = int(self.profile[i])
        sell_p, trig = 0.0, -1
        if self.n_pos[i] > 0:
            sell_p = P_SELL_BASE
            held_s = self.units[i, :N_STOCK] > 0
            if held_s.any():
                cst = self.cost[i, :N_STOCK]
                ratio = np.where(held_s, c_row / np.where(cst > 0, cst, 1.0), 1.0)
                tr = held_s & ((ratio < 0.85) | (ratio > 1.25))
                if tr.any():
                    sell_p = P_SELL_TRIGGER
                    trig = int(np.argmax(np.abs(np.log(ratio)) * tr))
            if panic and (prof < 2 or di - self.reg_day[i] < 126):
                sell_p = min(0.95, sell_p * 3)
            if self.force[i]:
                sell_p = 0.95
        elif self.force[i]:
            return None
        if u[0] < sell_p:
            if trig >= 0 and u[1] < 0.8:
                return "SELL", trig, False
            held = np.flatnonzero(self.units[i] > 0)
            if len(held):
                return "SELL", int(held[int(u[2] * len(held))]), False
        mm = prof < 2 and u[3] < MISMATCH_P[prof]
        cdf_all, cdf_lq, cdf_non = cdfs

        def stock(cdf):
            return min(int(np.searchsorted(cdf, u[4] * cdf[-1])), N_STOCK - 1)

        if prof == 0:
            if mm:
                col = stock(cdf_all) if u[5] < 0.7 else pick_fund(F_CPSH, u[4])
            else:
                col = pick_fund(F_PUPT, u[4])
        elif prof == 1:
            if mm:
                col = stock(cdf_non)
            else:
                col = stock(cdf_lq) if u[5] < STOCK_SHARE[1] else pick_fund(F_ALL, u[4])
        else:
            col = stock(cdf_all) if u[5] < STOCK_SHARE[2] else pick_fund(F_ALL, u[4])
        return "BUY", col, mm

    # ------------------------------------------------------------ eksekusi order
    def _execute(self, i, col, side, mm, di, u, z, forced=False, auto=None, sec_fixed=None):
        """Membuat baris order (+trade, fee, top-up) dan memperbarui saldo/posisi."""
        mkt, buf, rng = self.mkt, self.buf, self.rng
        is_stock = col < N_STOCK
        ds, ym = mkt.date_str(di), self.days[di].strftime("%Y-%m")
        promo = PROMO_BY_MONTH.get(ym) if side == "BUY" else None
        prof = int(self.profile[i])
        oid = self._id("order")
        # ---- status (rule: 92% terisi, 4% batal, 3% ditolak, 1% kedaluwarsa)
        su = u[5] if not (forced or auto) else 0.5
        status = ("REJECTED" if su < 0.03 else "CANCELED" if su < 0.07 else "EXPIRED" if su < 0.08
                  else "PARTIAL" if su < 0.085 else "FILLED")
        # ---- waktu order
        if sec_fixed is not None:
            sec = sec_fixed
        elif is_stock:
            t = u[6]                                    # monoton terhadap u[6] supaya urutan proses = urutan jam
            sec = int(9 * 3600 + t / 0.55 * 10800) if t < 0.55 else int(13.5 * 3600 + (t - 0.55) / 0.45 * 8400)
        else:
            sec = int(7 * 3600 + u[6] * 46800)
        chan = "SYSTEM" if auto else self._chan(u[8])
        otype = "AUTODEBIT" if auto else ("LIMIT" if (is_stock and u[7] > 0.6) else "MARKET")
        override = bool(mm and u[9] < 0.5)
        reason = None
        c_px, h_px, l_px = (float(mkt.close[di, col]), float(mkt.high[di, col]), float(mkt.low[di, col])) if is_stock else (0, 0, 0)

        # ---- ukuran order
        units_o = amount_o = limit_o = None
        if is_stock:
            if side == "BUY":
                lots = max(1, int(np.exp(np.log(AMT_MEDIAN[prof]) + 0.8 * z[0]) / (c_px * 100)))
            else:
                held = int(round(self.units[i, col])) // 100
                lots = held if (forced or held <= 1 or u[10] < 0.5) else max(1, held // 2)
            units_o = lots * 100
            if otype == "LIMIT":
                limit_o = float(tick(h_px if side == "BUY" else l_px))
        else:
            if side == "BUY":
                amount_o = float(auto) if auto else float(max(100000, round(np.exp(np.log(1.5e6) + 0.9 * z[0]) / 50000) * 50000))
            else:
                held = float(self.units[i, col])
                units_o = held if (forced or u[10] < 0.5) else round(held * 0.5, 4)
        if status == "REJECTED":
            if is_stock and u[10] < 0.5:
                reason, otype = "ARA_ARB", "LIMIT"
                limit_o = float(tick(c_px * (1.35 if side == "BUY" else 0.65)))
            elif is_stock:
                reason = "DI_LUAR_JAM"
                sec = int(rng.integers(8 * 3600, 8 * 3600 + 3000)) if u[11] < 0.5 else int(rng.integers(16 * 3600 + 300, 18 * 3600))
            else:
                reason = "MINIMUM_PEMBELIAN" if side == "BUY" else "UNIT_TIDAK_CUKUP"

        # ---- kapan NAV/harga berlaku untuk reksa dana
        trade_di, trade_sec = di, sec + int(1 + u[11] * 4)
        if not is_stock and status in ("FILLED", "PARTIAL"):
            if sec >= 13 * 3600:                       # lewat 13:00 -> NAV hari bursa berikutnya
                if di + 1 >= self.D:
                    status = "OPEN"                    # belum ada NAV sesudah akhir riwayat
                else:
                    trade_di, trade_sec = di + 1, int(6.5 * 3600 + u[11] * 1700)   # NAB diposting dini hari, sebelum order pertama
        need = 0.0
        if side == "BUY" and status in ("FILLED", "PARTIAL"):
            need = units_o * h_px * (1 + FEE_OLD + 0.0005) if is_stock else amount_o + 1.0
            if need > self.balance[i]:
                short = need - self.balance[i]
                amt = max(short, float(np.exp(np.log(TOPUP_MEDIAN) + 0.7 * z[1])))
                amt = min(np.ceil(amt / 100000) * 100000, 450_000_000.0)
                tstamp = f"{ds} {hms(max(0, sec - int(rng.integers(60, 1800))))}+07"
                if rng.random() < 0.02 or amt < short:
                    self._cash(i, "TOPUP", amt, tstamp, chan if chan != "SYSTEM" else "WEB", "FAILED")
                    status, reason = "REJECTED", "SALDO_KURANG"
                else:
                    self.balance[i] += amt
                    self._cash(i, "TOPUP", amt, tstamp, chan if chan != "SYSTEM" else "WEB")

        created = f"{ds} {hms(sec)}+07"
        updated = created
        if status == "CANCELED":
            updated = f"{ds} {hms(min(sec + int(60 + u[11] * 1700), 86399))}+07"
        elif status == "EXPIRED":
            updated = f"{ds} {hms(min(max(sec + 60, 16 * 3600 + 900), 86399))}+07"
        elif status == "REJECTED":
            updated = f"{ds} {hms(min(sec + 1, 86399))}+07"

        # ---- trade, fee, saldo, posisi
        if status in ("FILLED", "PARTIAL"):
            tds = mkt.date_str(trade_di)
            if is_stock:
                lots_total = units_o // 100
                if status == "PARTIAL" and lots_total >= 3:
                    fill = max(2, int(lots_total * 0.7))
                    parts = [fill // 2, fill - fill // 2]
                else:
                    status, parts = "FILLED", [lots_total]
                settle = mkt.date_str(min(trade_di + 2, len(mkt.ext) - 1))
            else:
                nav = float(mkt.nav[trade_di, col - N_STOCK])
                full_units = round(amount_o / nav, 4) if side == "BUY" else units_o
                if status == "PARTIAL":
                    parts = [round(full_units * 0.4, 4), round(full_units * 0.3, 4)]
                else:
                    parts = [full_units]
                settle = mkt.date_str(min(trade_di + 1, len(mkt.ext) - 1))
            fee_rate = FEE_OLD if (ds < "2023-07-01" or rng.random() < 0.007) else FEE_NEW
            for p_idx, q in enumerate(parts):
                tsec = min(trade_sec + 7 * p_idx, 86399)
                stamp = f"{tds} {hms(tsec)}+07"
                if is_stock:
                    price = float(np.clip(tick(float(mkt.low[trade_di, col]) + rng.random() * (float(mkt.high[trade_di, col]) - float(mkt.low[trade_di, col]))),
                                          float(mkt.low[trade_di, col]), float(mkt.high[trade_di, col])))
                    shares = q * 100
                    gross = round(price * shares, 2)
                else:
                    price, shares, gross = nav, q, round(q * nav, 2)
                tid = self._id("trade")
                buf.trades.append([tid, oid, stamp, shares, price, gross, settle, stamp, stamp])
                fee = tax = 0.0
                if is_stock:
                    fee = 0.0 if (side == "BUY" and promo) else round(gross * fee_rate, 2)
                    buf.fees.append([self._id("fee"), tid, "BROKER", fee, stamp, stamp])
                    if side == "SELL":
                        tax = round(gross * TAX_SELL, 2)
                        buf.fees.append([self._id("fee"), tid, "TAX_PPH", tax, stamp, stamp])
                before = self.units[i, col]
                if side == "BUY":
                    self.balance[i] -= gross + fee
                    self.cost[i, col] = (self.cost[i, col] * before + price * shares) / (before + shares)
                    self.units[i, col] = before + shares
                    if before <= 1e-9:
                        self.n_pos[i] += 1
                else:
                    if trade_di > di:                          # jual reksa dana lewat 13:00: dana masuk hari NAB berlaku
                        self.pending.setdefault(trade_di, []).append((i, gross - fee - tax))
                    else:
                        self.balance[i] += gross - fee - tax
                    after = before - shares
                    self.units[i, col] = 0.0 if after <= 1e-6 else after
                    if self.units[i, col] == 0.0:
                        self.cost[i, col] = 0.0
                        self.n_pos[i] -= 1
                updated = stamp
            if (side == "SELL" and not forced and self.panic_win[di] and not self.force[i]
                    and (prof < 2 or di - self.reg_day[i] < 126) and rng.random() < 0.30):
                self.force[i] = True                    # rule 5: 30% penjual panic menarik >=90% saldo lalu pergi
                self.churn_day[i] = di + int(rng.integers(3, 15))
                self.stats["panic_churners"] += 1
            if side == "BUY" and not is_stock and not self.seen_fund[i]:
                self.seen_fund[i] = True
                if rng.random() < 0.20:                  # rule 8: 20% pemegang reksa dana ikut auto-debit
                    self.ad_amt[i] = float(rng.integers(2, 21) * 50000)
                    self.ad_col[i] = col
        buf.orders.append([oid, int(i) + 1, col + 2, chan, promo, side, otype, units_o, amount_o, limit_o, status,
                           reason, override, created, updated])
        s = self.stats
        s[f"status_{status}"] += 1
        s["orders"] += 1
        s["stock_orders" if is_stock else "fund_orders"] += 1
        s["buy_orders" if side == "BUY" else "sell_orders"] += 1
        if mm:
            s["mismatch_orders"] += 1
            s["override_orders"] += override

    # ------------------------------------------------------------ satu hari bursa
    def day(self, di, n_orders):
        c, mkt, rng = self.coh, self.mkt, self.rng
        date = self.days[di]
        for i, amt in self.pending.pop(di, []):
            self.balance[i] += amt
        # 1) pendaftaran (termasuk yang jatuh di akhir pekan sebelum hari ini)
        while self.reg_ptr < c.N and pd.Timestamp(c.reg_ts[self.reg_ptr]).normalize() <= date:
            self._register(self.reg_ptr, di)
            self.reg_ptr += 1
        # 2) perubahan profil, revisi LQ45
        end_of_day = np.datetime64(date.strftime("%Y-%m-%d") + "T23:59:59")
        while self.ev_ptr < len(c.ev_ts) and c.ev_ts[self.ev_ptr] <= end_of_day:
            self._apply_event(self.ev_ptr)
            self.ev_ptr += 1
        self._revision(di)
        # 3) panic, penjualan paksa, penarikan churn
        self._forced_sells(di)
        self._churn_out(di)
        # 4) kasus kepatuhan, auto-debit, penarikan acak
        while self.sp_ptr < len(c.specials) and pd.Timestamp(c.specials[self.sp_ptr][0]) <= date:
            self._special(self.sp_ptr)
            self.sp_ptr += 1
        if di in self.ad_days:
            self._autodebit(di)
        self._random_withdrawals(di)
        # 5) order reguler
        w = self.prop * self.active * (self.start_day <= di) * np.where(di - self.reg_day <= 21, 2.0, 1.0)
        tot = w.sum()
        if n_orders <= 0 or tot <= 0:
            return
        idx = rng.choice(c.N, n_orders, p=w / tot)
        U = rng.random((n_orders, 12)).tolist()
        Z = rng.standard_normal((n_orders, 2)).tolist()
        wts = BASE_WEIGHT * np.exp(3 * mkt.ret20[di])
        cdfs = (np.cumsum(wts), np.cumsum(wts * self.lq), np.cumsum(wts * ~self.lq))
        c_row = mkt.close[di]
        panic = bool(self.panic_win[di])
        for k in sorted(range(n_orders), key=lambda q: U[q][6]):      # proses menurut jam order
            i = int(idx[k])
            d = self._decide(i, di, U[k], cdfs, panic, c_row)
            if d is None:
                continue
            self._execute(i, d[1], d[0], d[2], di, U[k], Z[k])

    def run_month(self, m, day_idx, target):
        """Jalankan semua hari bursa dalam satu bulan; target = jumlah order reguler bulan itu."""
        k = 3.9 if m in PROMO_IDX else 2.44
        n_ad = int(((self.ad_amt > 0) & self.active).sum())
        total = max(0, int(round(0.30 * target * k)) - n_ad)
        dows = np.array([self.days[d].weekday() for d in day_idx])
        f = np.array([1.05, 1.0, 1.0, 1.0, 0.9])[dows] * np.exp(0.12 * self.rng.standard_normal(len(day_idx)))
        f = f * np.where(self.panic_win[day_idx], 1.3, 1.0) * np.where(np.abs(self.mkt.ihsg_ret1[day_idx]) > 0.02, 1.2, 1.0)
        counts = self.rng.multinomial(total, f / f.sum())
        for d, n in zip(day_idx, counts):
            self.day(int(d), int(n))
        self.stats["target_orders_total"] += total
