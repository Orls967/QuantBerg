"""Koneksi database dan runner file SQL."""
import psycopg
from qb.config import DW_DSN, OLTP_RO_DSN, PROJECT_DIR


def dw():
    # ClientCursor WAJIB: execute() dengan parameter dan banyak statement sekaligus
    # hanya didukung cursor client-side.
    return psycopg.connect(DW_DSN, cursor_factory=psycopg.ClientCursor)


def oltp():
    return psycopg.connect(OLTP_RO_DSN)     # login read-only


def run_sql_file(conn, rel_path: str, **params):
    """Satu file = satu transaksi (commit saat blok `with conn` selesai).
    Selalu kirim params (walau kosong) supaya '%%' di file SQL menjadi '%'."""
    sql = (PROJECT_DIR / rel_path).read_text()
    with conn.cursor() as cur:
        cur.execute(sql, params)
