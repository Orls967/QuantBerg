"""Menanam masalah kualitas data setelah data bersih dibuat. Setiap baris yang dirusak dicatat di ledger."""
import numpy as np

QUOTAS = {"neg_cash": 50, "future_order": 30, "zero_price": 20}


def make_quotas(rng, n_months):
    """Sebar jumlah tetap ke bulan-bulan (bukan bulan pertama) secara acak."""
    out = {}
    for k, n in QUOTAS.items():
        q = np.zeros(n_months, int)
        for m in rng.choice(np.arange(1, n_months), n, replace=True):
            q[m] += 1
        out[k] = q
    return out


def apply_month(buf, m, quotas, rng, new_trade_id):
    led = []
    # 1) double posting trade: ID baru, isi sama (0,3% trade)
    orig = list(buf.trades)
    for k in np.flatnonzero(rng.random(len(orig)) < 0.003):
        r = orig[int(k)]
        nid = new_trade_id()
        buf.trades.append([nid] + r[1:])
        led.append(("TRADE_GANDA", "trades", nid, f"salinan trade {r[0]}"))
    # 2) channel_code kosong (0,2% order, bukan auto-debit)
    for k in np.flatnonzero(rng.random(len(buf.orders)) < 0.002):
        r = buf.orders[int(k)]
        if r[3] != "SYSTEM":
            r[3] = None
            led.append(("CHANNEL_KOSONG", "orders", r[0], ""))
    # 3) nominal mutasi negatif
    cand = [r for r in buf.cash if r[2] == "TOPUP" and r[6] == "SUCCESS"]
    for k in rng.choice(len(cand), min(quotas["neg_cash"][m], len(cand)), replace=False) if cand else []:
        r = cand[int(k)]
        r[3] = -abs(r[3])
        led.append(("MUTASI_NEGATIF", "cash_movements", r[0], f"amount {r[3]:,.0f}"))
    # 4) created_at order di tahun 2030
    cand = [r for r in buf.orders if r[10] == "FILLED"]
    for k in rng.choice(len(cand), min(quotas["future_order"][m], len(cand)), replace=False) if cand else []:
        r = cand[int(k)]
        r[13] = "2030" + r[13][4:]
        led.append(("ORDER_TAHUN_2030", "orders", r[0], r[13]))
    # 5) harga trade 0
    cand = [r for r in buf.trades if r[4] and r[4] > 0 and r[5] > 1e5]
    for k in rng.choice(len(cand), min(quotas["zero_price"][m], len(cand)), replace=False) if cand else []:
        r = cand[int(k)]
        r[4] = 0.0
        led.append(("HARGA_TRADE_NOL", "trades", r[0], ""))
    return led
