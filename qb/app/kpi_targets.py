"""Target KPI aplikasi (Perbaikan 12 butir 4).

Satu dict: kunci KPI -> target dan alasan singkat. Nilai di sini adalah ASUMSI awal yang akan
disesuaikan pemilik dengan laporan; kartu KPI menampilkannya sebagai "Target: … (asumsi)".
Jangan menambah target lain tanpa keputusan pemilik. Halaman Portofolio kinerja memakai IHSG
sebagai pembanding utama, bukan target.

Teks target dan alasan diambil dari i18n (kpi_target.<kunci>.value / .reason) agar ID/EN setara.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class KpiTarget:
    key: str          # kunci KPI (sama dengan KpiSpec.key di halaman)
    op: str           # "eq" (sama dengan), "le" (paling banyak), "ge" (paling sedikit)
    value: float      # nilai ambang dalam satuan KPI (rasio 0..1 untuk persen, hari untuk keterlambatan)
    reason_key: str   # kunci i18n alasan
    value_key: str    # kunci i18n teks target (mis. "Rp0", "≤ 2,8%")


KPI_TARGETS: dict[str, KpiTarget] = {
    "fee_var": KpiTarget("fee_var", "eq", 0.0, "kpi_target.fee_var.reason", "kpi_target.fee_var.value"),
    "fee_vt": KpiTarget("fee_vt", "eq", 0.0, "kpi_target.fee_vt.reason", "kpi_target.fee_vt.value"),
    "ov_rejected": KpiTarget("ov_rejected", "le", 0.028, "kpi_target.ov_rejected.reason", "kpi_target.ov_rejected.value"),
    "pl_crit_fail": KpiTarget("pl_crit_fail", "eq", 0.0, "kpi_target.pl_crit_fail.reason", "kpi_target.pl_crit_fail.value"),
    "pl_success_rate": KpiTarget("pl_success_rate", "ge", 1.0, "kpi_target.pl_success_rate.reason", "kpi_target.pl_success_rate.value"),
    "pl_lag_days": KpiTarget("pl_lag_days", "le", 1.0, "kpi_target.pl_lag_days.reason", "kpi_target.pl_lag_days.value"),
}


def target_met(key: str, actual: float | None) -> bool | None:
    """True/False bila aktual memenuhi/tidak memenuhi target; None bila tidak ada target atau data."""
    tgt = KPI_TARGETS.get(key)
    if tgt is None or actual is None:
        return None
    try:
        val = float(actual)
    except (TypeError, ValueError):
        return None
    if tgt.op == "eq":
        return abs(val - tgt.value) < 1e-9
    if tgt.op == "le":
        return val <= tgt.value + 1e-12
    return val >= tgt.value - 1e-12
