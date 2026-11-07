"""Mengisi OLTP (qb_oltp) dengan riwayat Januari 2021 - September 2026, satu transaksi per bulan.
Pakai:  PYTHONPATH=. python scripts/generate_history.py [--scale 0.05] [--months 3]
--scale  : skala jumlah nasabah/order (1.0 = penuh; 0.05 untuk uji cepat)
--months : berhenti setelah N bulan (uji cepat)
Deterministik (seed 20260101). Jika gagal di tengah, kosongkan tabel lalu ulangi dari awal:
  TRUNCATE ops.customers, ops.instruments, ops.promotions, ops.sim_log RESTART IDENTITY CASCADE;"""
import argparse
import csv
import time
from pathlib import Path
import numpy as np
import pandas as pd
from qb.config import OLTP_APP_DSN, PROJECT_DIR
from qb.generator import customers as C, dirty
from qb.generator.behavior import Sim
from qb.generator.instruments import PROMOS, instrument_rows, lq45_revisions
from qb.generator.market import Market, load_days
from qb.generator.writer import PgWriter

SEED = 20260101


def main(writer_factory=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--months", type=int, default=69)
    ap.add_argument("--dsn", default=OLTP_APP_DSN)
    a = ap.parse_args()
    t0 = time.time()
    rng = np.random.default_rng(SEED)
    days = load_days()
    mkt = Market(days)
    coh = C.build(rng, a.scale)
    revisions, lq0 = lq45_revisions(rng, days)
    inst_rows, inst_hist = instrument_rows(lq0)
    sim = Sim(rng, days, mkt, coh, lq0, revisions)
    quotas = dirty.make_quotas(rng, 69)
    w = (writer_factory or PgWriter)(a.dsn)
    if w.scalar("SELECT count(*) FROM ops.customers") > 0:
        raise SystemExit("ops.customers tidak kosong. Jalankan TRUNCATE (lihat docstring) lalu ulangi dari awal.")
    print(f"Nasabah akan dibuat: {coh.N:,}; hari bursa: {len(days)}; revisi LQ45: {len(revisions)}", flush=True)

    w.copy("promotions", [list(p) for p in PROMOS])
    w.copy("instruments", [list(r) for r in inst_rows])
    w.copy("instrument_history", [list(r) for r in inst_hist])
    w.commit()

    ledger = list(coh.ledger)
    months = pd.period_range("2021-01", "2026-09", freq="M")[: a.months]
    per_month = []
    for m, per in enumerate(months):
        day_idx = np.flatnonzero((days.year == per.year) & (days.month == per.month))
        cust, acct, hist0 = C.customer_rows(coh, np.flatnonzero(coh.reg_month == m))
        w.copy("customers", cust)
        w.copy("accounts", acct)
        w.copy("customer_profile_history", hist0)
        sim.run_month(m, day_idx, int(coh.cum_regs[m]))
        buf = sim.take()
        ledger += dirty.apply_month(buf, m, quotas, rng, lambda: sim._id("trade"))
        w.copy("cash_movements", buf.cash)
        w.copy("orders", buf.orders)
        w.copy("trades", buf.trades)
        w.copy("fee_charges", buf.fees)
        w.copy("customer_profile_history", buf.hist)
        w.update("customers", ["risk_profile", "income_band", "city", "province", "updated_at"], "customer_id", buf.upd_cust)
        w.update("accounts", ["status", "updated_at"], "account_id", buf.upd_acct)
        w.update("instruments", ["risk_level", "is_lq45", "updated_at"], "instrument_id", buf.upd_inst)
        w.copy("instrument_history", buf.inst_hist)
        w.commit()
        per_month.append((str(per), len(buf.orders), len(buf.trades), len(buf.cash), len(cust)))
        print(f"{per}  nasabah baru {len(cust):>5,}  order {len(buf.orders):>7,}  trade {len(buf.trades):>7,}  "
              f"kas {len(buf.cash):>6,}  ({time.time() - t0:,.0f} dtk)", flush=True)

    w.execute((Path(__file__).resolve().parents[1] / "sql" / "oltp" / "03_sync_sequences.sql").read_text())
    w.commit()
    ledger += sim.ledger
    write_key(ledger, per_month, sim)
    print_summary(sim, per_month, coh)
    w.close()


def write_key(ledger, per_month, sim):
    d = PROJECT_DIR / "docs" / "working"
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "06_planted_oltp_ids.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["masalah", "tabel", "id", "catatan"])
        wr.writerows(ledger)
    cnt = pd.Series([r[0] for r in ledger]).value_counts()
    md = d / "06_planted_issues.md"
    head = md.read_text(encoding="utf-8").split("## OLTP")[0] if md.exists() else "# Kunci jawaban masalah data yang sengaja ditanam\n\n"
    lines = ["## OLTP (generate_history.py, seed 20260101)", "", "| Masalah | Jumlah |", "|---|---|"]
    lines += [f"| {k} | {v:,} |" for k, v in cnt.items()]
    lines += ["", "ID baris lengkap ada di `06_planted_oltp_ids.csv`."]
    md.write_text(head.rstrip() + "\n\n" + "\n".join(lines) + "\n", encoding="utf-8")


def print_summary(sim, per_month, coh):
    s = sim.stats
    n = s["orders"]
    print("\n=== RINGKASAN ===")
    print(f"order {n:,} | trade {sum(p[2] for p in per_month):,} | mutasi kas {sum(p[3] for p in per_month):,}")
    print(f"saham {s['stock_orders'] / n:.1%} / reksa dana {s['fund_orders'] / n:.1%}; beli {s['buy_orders'] / n:.1%} / jual {s['sell_orders'] / n:.1%}")
    print("status: " + ", ".join(f"{k[7:]} {v / n:.1%}" for k, v in sorted(s.items()) if k.startswith("status_")))
    print(f"mismatch suitability {s['mismatch_orders'] / n:.1%} (override separuhnya: {s['override_orders']:,})")
    print(f"panic: {len(sim.panic_start)} kejadian, {s['panic_churners']:,} nasabah churn ({s['churned']:,} sudah dorman); perubahan LQ45: {s['lq45_changes']}")
    print(f"kasus kepatuhan dilewati karena nasabah sudah churn: {s['special_skipped']}")


if __name__ == "__main__":
    main()
