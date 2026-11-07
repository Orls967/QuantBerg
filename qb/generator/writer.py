"""Penulis ke PostgreSQL OLTP: COPY (psycopg 3) untuk baris baru, UPDATE untuk perubahan."""

COLS = {
    "promotions": "promo_code, promo_name, promo_type, start_date, end_date, fee_discount_pct",
    "instruments": "instrument_id, symbol, name, asset_class, sector, fund_type, mi_code, risk_level, is_lq45, board, "
                   "lot_size, is_tradable, listed_at, updated_at",
    "instrument_history": "hist_id, instrument_id, risk_level, is_lq45, board, effective_at",
    "customers": "customer_id, cif_no, full_name, nik, email, phone, birth_date, gender, city, province, occupation, "
                 "income_band, risk_profile, kyc_status, registered_at, updated_at, closed_at",
    "customer_profile_history": "hist_id, customer_id, risk_profile, income_band, kyc_status, city, effective_at",
    "accounts": "account_id, customer_id, sid, rdn_bank, rdn_no, status, opened_at, updated_at",
    "orders": "order_id, account_id, instrument_id, channel_code, promo_code, side, order_type, order_units, "
              "order_amount, limit_price, status, reject_reason, is_suitability_override, created_at, updated_at",
    "trades": "trade_id, order_id, trade_at, units, price, gross_amount, settlement_date, created_at, updated_at",
    "fee_charges": "fee_id, trade_id, fee_type, amount, created_at, updated_at",
    "cash_movements": "movement_id, account_id, movement_type, amount, bank_code, channel_code, status, created_at, updated_at",
}


class PgWriter:
    def __init__(self, dsn):
        import psycopg
        self.conn = psycopg.connect(dsn)

    def copy(self, table, rows):
        if not rows:
            return
        with self.conn.cursor() as cur:
            with cur.copy(f"COPY ops.{table} ({COLS[table]}) FROM STDIN") as cp:
                for r in rows:
                    cp.write_row(r)

    def update(self, table, set_cols, key_col, rows):
        """rows: [nilai_set_1, ..., nilai_set_n, nilai_kunci]"""
        if not rows:
            return
        sets = ", ".join(f"{c} = %s" for c in set_cols)
        with self.conn.cursor() as cur:
            cur.executemany(f"UPDATE ops.{table} SET {sets} WHERE {key_col} = %s", rows)

    def scalar(self, sql):
        with self.conn.cursor() as cur:
            cur.execute(sql)
            return cur.fetchone()[0]

    def execute(self, sql):
        with self.conn.cursor() as cur:
            cur.execute(sql)

    def commit(self):
        self.conn.commit()

    def close(self):
        self.conn.close()
