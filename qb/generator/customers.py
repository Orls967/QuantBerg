"""Nasabah: jadwal pendaftaran (kurva logistik), atribut, jadwal perubahan profil, dan kasus kepatuhan."""
from dataclasses import dataclass, field
import numpy as np
import pandas as pd

PROFILES = ["konservatif", "moderat", "agresif"]
INCOME = ["<5jt", "5-10jt", "10-25jt", ">25jt"]
BANKS = ["BCA", "BRI", "Mandiri", "BNI", "CIMB"]
OCCUPATIONS = ["Karyawan Swasta", "PNS", "Wiraswasta", "Profesional", "Mahasiswa", "Ibu Rumah Tangga", "Pensiunan"]
CITIES = [  # kota, provinsi, bobot
    ("Jakarta Selatan", "DKI Jakarta", 9), ("Jakarta Barat", "DKI Jakarta", 7), ("Jakarta Timur", "DKI Jakarta", 7),
    ("Jakarta Pusat", "DKI Jakarta", 5), ("Jakarta Utara", "DKI Jakarta", 5), ("Bandung", "Jawa Barat", 7),
    ("Bekasi", "Jawa Barat", 6), ("Depok", "Jawa Barat", 4), ("Bogor", "Jawa Barat", 3), ("Tangerang", "Banten", 6),
    ("Surabaya", "Jawa Timur", 7), ("Malang", "Jawa Timur", 3), ("Sidoarjo", "Jawa Timur", 2),
    ("Semarang", "Jawa Tengah", 4), ("Yogyakarta", "DI Yogyakarta", 3), ("Medan", "Sumatera Utara", 4),
    ("Palembang", "Sumatera Selatan", 2), ("Makassar", "Sulawesi Selatan", 3), ("Denpasar", "Bali", 3),
    ("Balikpapan", "Kalimantan Timur", 2), ("Batam", "Kepulauan Riau", 2),
]
CITY_NAMES = [c[0] for c in CITIES]
CITY_PROV = [c[1] for c in CITIES]
CITY_P = np.array([c[2] for c in CITIES], dtype=float) / sum(c[2] for c in CITIES)
FIRST_M = ["Budi", "Agus", "Andi", "Rizky", "Dimas", "Fajar", "Hendra", "Eko", "Rudi", "Bayu", "Yoga", "Ilham", "Joko",
           "Aditya", "Reza", "Gilang", "Wahyu", "Arif", "Taufik", "Yusuf", "Dani", "Fikri", "Rangga", "Satria", "Bagas"]
FIRST_F = ["Siti", "Dewi", "Putri", "Ayu", "Rina", "Nur", "Sri", "Wulan", "Indah", "Lestari", "Maya", "Fitri", "Intan",
           "Ratna", "Anisa", "Dian", "Citra", "Novi", "Rani", "Yuni", "Sari", "Tika", "Vina", "Nadia", "Kartika"]
LAST = ["Santoso", "Wijaya", "Pratama", "Saputra", "Kusuma", "Hidayat", "Nugroho", "Setiawan", "Rahmawati", "Susanto",
        "Lestari", "Hakim", "Permana", "Utama", "Firmansyah", "Gunawan", "Siregar", "Nasution", "Hutapea", "Simanjuntak",
        "Lubis", "Harahap", "Purnomo", "Wibowo", "Rahman", "Maulana", "Ramadhan", "Anggraini", "Suryani", "Kurniawan"]
DOMAINS = ["gmail.com", "yahoo.com", "outlook.com", "icloud.com", "hotmail.com"]
DOMAIN_P = [0.58, 0.18, 0.12, 0.07, 0.05]
PROMO_IDX = {10, 30, 49}          # 2021-11, 2023-07, 2025-02 (indeks bulan sejak 2021-01)
N_MONTHS = 69
END_TS = np.datetime64("2026-09-28T18:00:00")


def monthly_registrations(scale):
    """Pendaftaran baru per bulan. N(t) logistik 4.000 -> ±61.700; bulan promo x1,8 dan
    tambahan itu diambil dari 2 bulan sesudahnya supaya total tetap."""
    n = np.round(66000 / (1 + 15.5 * np.exp(-0.07965 * np.arange(N_MONTHS))))
    base = np.diff(n, prepend=0.0)
    regs = base.copy()
    for p in PROMO_IDX:
        extra = 0.8 * base[p]
        regs[p] += extra
        regs[p + 1] -= extra / 2
        regs[p + 2] -= extra / 2
    regs = np.round(regs * scale).astype(int)
    return np.maximum(regs, 1)


@dataclass
class Cohort:
    N: int
    reg_ts: np.ndarray            # datetime64[s], terurut
    reg_month: np.ndarray         # indeks bulan 0..68 (nasabah pembuka = 0)
    is_opening: np.ndarray
    profile: np.ndarray           # 0/1/2 (nilai awal)
    income: np.ndarray
    city: np.ndarray              # indeks kota bersih (nilai awal)
    prop: np.ndarray              # kecenderungan bertransaksi
    bank: np.ndarray
    text: dict                    # kolom teks per nasabah
    ev_ts: np.ndarray = None      # jadwal perubahan profil (terurut)
    ev_idx: np.ndarray = None
    ev_kind: list = field(default_factory=list)
    ev_val: list = field(default_factory=list)
    specials: list = field(default_factory=list)    # (tanggal np.datetime64[D], idx, 'STRUCT'/'PASS')
    ledger: list = field(default_factory=list)      # (masalah, tabel, id, catatan)
    cum_regs: np.ndarray = None


def build(rng, scale):
    regs = monthly_registrations(scale)
    n_open = int(round(regs[0] * 0.9))
    parts = []
    a, b = np.datetime64("2019-03-01T00:00:00"), np.datetime64("2020-11-30T23:59:59")
    span = int((b - a) / np.timedelta64(1, "s"))
    parts.append((a + (rng.random(n_open) ** 0.6 * span).astype("int64").astype("timedelta64[s]"),
                  np.zeros(n_open, int), True))
    starts = pd.date_range("2021-01-01", periods=N_MONTHS + 1, freq="MS")
    for t in range(N_MONTHS):
        n = regs[t] - n_open if t == 0 else regs[t]
        ndays = (starts[t + 1] - starts[t]).days
        day = rng.integers(0, ndays, n)
        sec = rng.integers(7 * 3600, 22 * 3600, n)
        ts = np.datetime64(starts[t].to_datetime64(), "s") + day.astype("timedelta64[D]") + sec.astype("timedelta64[s]")
        parts.append((ts, np.full(n, t), False))
    ts = np.concatenate([p[0] for p in parts])
    month = np.concatenate([p[1] for p in parts])
    opening = np.concatenate([np.full(len(p[0]), p[2]) for p in parts])
    order = np.argsort(ts, kind="stable")
    ts, month, opening = ts[order], month[order], opening[order]
    N = len(ts)

    male = rng.random(N) < 0.55
    first = np.where(male, rng.choice(FIRST_M, N), rng.choice(FIRST_F, N))
    last = rng.choice(LAST, N)
    full = [f"{f} {l}" if rng.random() > 0.3 else f"{f} {rng.choice(FIRST_M if m else FIRST_F)} {l}"
            for f, l, m in zip(first, last, male)]
    age = np.clip(rng.normal(34, 9, N), 21, 65)
    birth = (ts - (age * 365.25 * 86400).astype("int64").astype("timedelta64[s]")).astype("datetime64[D]")
    prov = rng.integers(11, 95, N); kab = rng.integers(1, 40, N); kec = rng.integers(1, 30, N)
    seq = rng.integers(1, 9999, N)
    by = birth.astype("datetime64[Y]").astype(int) + 1970
    bm = birth.astype("datetime64[M]").astype(int) % 12 + 1
    bd = (birth - birth.astype("datetime64[M]")).astype(int) + 1
    bd = np.where(male, bd, bd + 40)
    nik = [f"{p:02d}{k:02d}{c:02d}{d:02d}{m:02d}{y % 100:02d}{s:04d}"
           for p, k, c, d, m, y, s in zip(prov, kab, kec, bd, bm, by, seq)]
    dom = rng.choice(DOMAINS, N, p=DOMAIN_P)
    email = [f"{f.lower()}.{l.lower()}{n}@{d}" for f, l, n, d in zip(first, last, rng.integers(1, 999, N), dom)]
    phone = [f"08{x}" for x in rng.integers(10**9, 10**10, N)]
    city = rng.choice(len(CITIES), N, p=CITY_P)
    occ = rng.choice(OCCUPATIONS, N, p=[.38, .12, .2, .12, .08, .06, .04])
    income = rng.choice(4, N, p=[.25, .35, .28, .12])
    profile = rng.choice(3, N, p=[.3, .4, .3])
    bank = rng.choice(len(BANKS), N, p=[.4, .2, .2, .1, .1])
    sid = [f"SID{x}" for x in rng.integers(10**11, 10**12, N)]
    rdn = [f"{x}" for x in rng.integers(10**9, 10**10, N)]
    prop = rng.lognormal(0, 0.9, N)
    prop[rng.random(N) < 0.12] *= 0.02                      # nasabah yang hampir tidak pernah transaksi
    city_txt = [CITY_NAMES[c] for c in city]
    ledger = []

    # ---- masalah kualitas pada data nasabah (kunci jawaban di ledger)
    k = lambda base: max(1, int(round(base * min(1.0, scale))))
    for i in rng.choice(N, k(200), replace=False):
        mode = int(rng.integers(0, 4))
        e = email[i]
        email[i] = [e.replace("@", ""), e.split(".com")[0], e.replace("@", "@@"), " " + e.upper()][mode]
        ledger.append(("EMAIL_TIDAK_VALID", "customers", int(i) + 1, email[i]))
    for i in rng.choice(N, k(100), replace=False):
        v = [city_txt[i].lower() + " ", city_txt[i].upper(), " " + city_txt[i]][int(rng.integers(0, 3))]
        city_txt[i] = v
        ledger.append(("VARIASI_KOTA", "customers", int(i) + 1, repr(v)))

    # ---- jadwal perubahan profil (rule 11): setiap nasabah paling banyak satu kali per jenis
    earliest = ts + np.timedelta64(90 * 86400, "s")
    elig = earliest < END_TS - np.timedelta64(30 * 86400, "s")
    evs = []

    def when(i):
        gap = int((END_TS - earliest[i]) / np.timedelta64(1, "s"))
        return earliest[i] + np.timedelta64(int(rng.integers(0, gap)), "s")

    for i in np.flatnonzero((rng.random(N) < 0.15) & elig):
        p = profile[i]
        new = {1: int(rng.choice([2, 0], p=[0.7, 0.3])), 0: int(rng.choice([1, 2], p=[0.8, 0.2])), 2: 1}[int(p)]
        evs.append((when(i), int(i), "profile", new))
    for i in np.flatnonzero((rng.random(N) < 0.05) & elig):
        cur = income[i]
        new = cur + 1 if cur == 0 else (cur - 1 if cur == 3 else cur + (1 if rng.random() < 0.65 else -1))
        evs.append((when(i), int(i), "income", int(new)))
    for i in np.flatnonzero((rng.random(N) < 0.03) & elig):
        new = int(rng.choice([j for j in range(len(CITIES)) if j != city[i]], p=None))
        evs.append((when(i), int(i), "city", new))
    evs.sort(key=lambda e: e[0])

    # ---- pola kepatuhan (rule 9)
    pool = np.flatnonzero((ts < np.datetime64("2025-10-01T00:00:00")) & elig)
    n_s, n_p = k(40), k(25)
    chosen = rng.choice(pool, n_s + n_p, replace=False)
    specials = []
    for j, i in enumerate(chosen):
        lo = (ts[i] + np.timedelta64(60 * 86400, "s")).astype("datetime64[D]")
        hi = np.datetime64("2026-09-15")
        d = lo + np.timedelta64(int(rng.integers(0, max(1, int((hi - lo) / np.timedelta64(1, "D"))))), "D")
        kind = "STRUCT" if j < n_s else "PASS"
        if kind == "STRUCT":                               # 4 top-up pada 4 hari berurutan
            specials += [(d + np.timedelta64(k, "D"), int(i), kind, k) for k in range(4)]
        else:
            specials.append((d, int(i), kind, 0))
        if kind == "PASS":
            prop[i] = 0.0                                   # tanpa transaksi sama sekali
    specials.sort(key=lambda s: s[0])

    prop = np.where(prop == 0, 0.0, prop)
    return Cohort(
        N=N, reg_ts=ts, reg_month=month, is_opening=opening, profile=profile.astype(np.int8),
        income=income.astype(np.int8), city=city.astype(np.int16), prop=prop, bank=bank.astype(np.int8),
        text={"name": full, "nik": nik, "email": email, "phone": phone, "birth": birth.astype(str),
              "gender": np.where(male, "L", "P"), "city": city_txt, "occupation": occ, "sid": sid, "rdn": rdn},
        ev_ts=np.array([e[0] for e in evs], dtype="datetime64[s]"), ev_idx=np.array([e[1] for e in evs], dtype=int),
        ev_kind=[e[2] for e in evs], ev_val=[e[3] for e in evs], specials=specials, ledger=ledger,
        cum_regs=np.cumsum(regs),
    )


def ts_str(t):
    """datetime64 -> 'YYYY-MM-DD HH:MM:SS+07' (waktu simulasi dianggap WIB)."""
    return str(np.datetime64(t, "s")).replace("T", " ") + "+07"


OPENING_UPDATED = "2020-12-01 00:00:00+07"      # nasabah pembuka 'dimigrasi' pada tanggal ini


def customer_rows(c, idx):
    cust, acct, hist = [], [], []
    for i in idx:
        reg = ts_str(c.reg_ts[i])
        upd = OPENING_UPDATED if c.is_opening[i] else reg
        cid = int(i) + 1
        ci = int(c.city[i])
        prov = CITY_PROV[ci]
        t = c.text
        cust.append([cid, f"CIF{cid:08d}", t["name"][i], t["nik"][i], t["email"][i], t["phone"][i], t["birth"][i],
                     t["gender"][i], t["city"][i], prov, t["occupation"][i], INCOME[c.income[i]],
                     PROFILES[c.profile[i]], "VERIFIED", reg, upd, None])
        acct.append([cid, cid, t["sid"][i], BANKS[c.bank[i]], t["rdn"][i], "ACTIVE",
                     reg, upd])
        hist.append([cid, cid, PROFILES[c.profile[i]], INCOME[c.income[i]], "VERIFIED", t["city"][i], upd])
    return cust, acct, hist
