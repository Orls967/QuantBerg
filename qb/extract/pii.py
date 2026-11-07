"""Penyamaran PII. Dipanggil di Python SEBELUM data masuk DW: DW tidak pernah melihat NIK, nama, email, atau telepon asli."""
import hashlib
import re
from qb.config import PII_SALT

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


def nik_hash(nik):     return hashlib.sha256((PII_SALT + nik.strip()).encode()).hexdigest() if nik and nik.strip() else None
def mask_name(name):   return " ".join(p[0] + "*" * (len(p) - 1) for p in name.split()) if name else None
def email_ok(email):   return bool(email and EMAIL_RE.match(email))
def email_domain(e):   return e.split("@")[-1].lower() if email_ok(e) else None
def phone_last3(ph):   return ph[-3:] if ph else None
