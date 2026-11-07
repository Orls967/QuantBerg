"""Menjalankan file SQL ETL lewat psql (tanpa psycopg), meniru psycopg ClientCursor:
%(nama)s diganti literal, '%%' menjadi '%', satu file = satu transaksi.
Koneksi dari environment: PGHOST, PGPORT, QB_TEST_DB, QB_TEST_ADMIN.
Password dipilih per user dari variabel .env: qb_admin -> QB_DW_PASSWORD, qb_etl -> QB_ETL_PASSWORD,
u_* -> QB_DEMO_PASSWORD (kosong = koneksi tanpa password / trust)."""
import os, re, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = os.environ.get("QB_TEST_DB", "qb_dw_test")
ADMIN = os.environ.get("QB_TEST_ADMIN", "qb_admin")


def _literal(v):
    if v is None:
        return "NULL"
    if isinstance(v, int):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def _password_for(user):
    if user == ADMIN:
        return os.environ.get("QB_DW_PASSWORD")
    if user == "qb_etl":
        return os.environ.get("QB_ETL_PASSWORD")
    if user.startswith("u_"):
        return os.environ.get("QB_DEMO_PASSWORD")
    return None


def psql(sql=None, file=None, user="qb_etl", db=DB, single_tx=True, check=True, env_password=None):
    args = ["psql", "-X", "-q", "-At", "-v", "ON_ERROR_STOP=1", "-U", user, "-d", db]
    if single_tx:
        args.append("-1")
    env = dict(os.environ)
    pw = env_password or _password_for(user)
    if pw:
        env["PGPASSWORD"] = pw
    if file:
        args += ["-f", str(file)]
        r = subprocess.run(args, text=True, capture_output=True, env=env)
    else:
        r = subprocess.run(args + ["-f", "-"], input=sql, text=True, capture_output=True, env=env)
    if check and r.returncode:
        raise RuntimeError(f"psql gagal ({user}): {r.stderr}")
    return r


def run_etl_file(rel_path, **params):
    sql = (ROOT / rel_path).read_text()
    sql = re.sub(r"%\((\w+)\)s", lambda m: _literal(params[m.group(1)]), sql).replace("%%", "%")
    return psql(sql)


def scalar(sql, user="qb_etl"):
    return psql(sql, user=user, single_tx=False).stdout.strip()
