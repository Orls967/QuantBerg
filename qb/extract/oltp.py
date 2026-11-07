"""OLTP -> stg. Tabel biasa disalin dengan COPY (cepat, tanpa Python per baris); nasabah diproses per baris karena PII disamarkan."""
import psycopg
from qb.db import oltp, dw
from qb.extract.pii import nik_hash, mask_name, email_ok, email_domain, phone_last3

# tabel stg -> (SELECT dengan urutan kolom = urutan kolom stg, kolom waktu | None = ambil penuh)
TABLES = {
    "channels":   ("SELECT channel_code, channel_name FROM ops.channels", None),
    "promotions": ("SELECT promo_code, promo_name, promo_type, start_date, end_date, fee_discount_pct FROM ops.promotions", None),
    "instruments": ("SELECT instrument_id, symbol, name, asset_class, sector, fund_type, mi_code, risk_level, "
                    "is_lq45, board, lot_size, is_tradable, listed_at, updated_at FROM ops.instruments", None),
    "instrument_history": ("SELECT hist_id, instrument_id, risk_level, is_lq45, board, effective_at "
                           "FROM ops.instrument_history", "effective_at"),
    "customer_profile_history": ("SELECT hist_id, customer_id, risk_profile, income_band, kyc_status, city, "
                                 "effective_at FROM ops.customer_profile_history", "effective_at"),
    "accounts": ("SELECT account_id, customer_id, sid, rdn_bank, status, opened_at, updated_at "
                 "FROM ops.accounts", "updated_at"),            # rdn_no sengaja tidak diambil
    "orders": ("SELECT order_id, account_id, instrument_id, channel_code, promo_code, side, order_type, "
               "order_units, order_amount, limit_price, status, reject_reason, is_suitability_override, "
               "created_at, updated_at FROM ops.orders", "updated_at"),
    "trades": ("SELECT trade_id, order_id, trade_at, units, price, gross_amount, settlement_date, created_at, "
               "updated_at FROM ops.trades", "updated_at"),
    "fee_charges": ("SELECT fee_id, trade_id, fee_type, amount, created_at, updated_at FROM ops.fee_charges", "updated_at"),
    "cash_movements": ("SELECT movement_id, account_id, movement_type, amount, bank_code, channel_code, status, "
                       "created_at, updated_at FROM ops.cash_movements", "updated_at"),
}

CUSTOMER_SQL = ("SELECT customer_id, cif_no, full_name, nik, email, phone, birth_date, gender, city, province, "
                "occupation, income_band, risk_profile, kyc_status, registered_at, updated_at, closed_at "
                "FROM ops.customers WHERE updated_at >= %(ws)s AND updated_at < %(we)s ORDER BY customer_id")


def _s(x):
    return None if x is None else str(x)


def extract_customers(src, dst, ws, we) -> int:
    n = 0
    with src.cursor(name="cust") as cur, dst.cursor() as dcur:    # kursor bernama = streaming, memori kecil
        cur.itersize = 20000
        cur.execute(CUSTOMER_SQL, {"ws": ws, "we": we})
        with dcur.copy("COPY stg.customers FROM STDIN") as cp:
            for (cid, cif, name, nik, email, phone, birth, gender, city, prov, occ, inc, risk, kyc,
                 reg, upd, closed) in cur:
                cp.write_row([_s(cid), cif, nik_hash(nik), mask_name(name), email_domain(email),
                              "true" if email_ok(email) else "false", phone_last3(phone), _s(birth), gender,
                              city, prov, occ, inc, risk, kyc, _s(reg), _s(upd), _s(closed)])
                n += 1
    return n


def extract_oltp(ws, we) -> dict:
    """ws, we: string timestamp dengan offset, mis. '2020-12-01 00:00:00+07'. Return {tabel: jumlah baris}."""
    counts = {}
    with oltp() as src, dw() as dst:
        mog = psycopg.ClientCursor(src)               # hanya untuk menyusun query berparameter
        dst.execute("TRUNCATE " + ", ".join(f"stg.{t}" for t in [*TABLES, "customers"]), {})
        for table, (select, tcol) in TABLES.items():
            q = select + (f" WHERE {tcol} >= %(ws)s AND {tcol} < %(we)s" if tcol else "")
            q = mog.mogrify(q, {"ws": ws, "we": we})
            n = 0
            with src.cursor().copy(f"COPY ({q}) TO STDOUT") as out, dst.cursor().copy(f"COPY stg.{table} FROM STDIN") as cin:
                for chunk in out:
                    cin.write(chunk)
            with dst.cursor() as c:
                c.execute(f"SELECT count(*) FROM stg.{table}", {})
                n = c.fetchone()[0]
            counts[table] = n
        counts["customers"] = extract_customers(src, dst, ws, we)
        dst.commit()
    return counts
