#!/usr/bin/env bash
# Cek ekspor Tableau: jumlah file, jumlah baris, dan tidak ada kolom ID nasabah / file AML.
# Jalankan dari root proyek: bash scripts/fase7_cek_csv.sh
D="${1:-exports/tableau}"
[ -d "$D" ] || { echo "Folder $D tidak ada. Jalankan task export_csv dulu."; exit 1; }
echo "=== File ekspor di $D ==="
n=0
for f in "$D"/*.csv; do
  [ -e "$f" ] || { echo "Tidak ada file csv."; exit 1; }
  rows=$(( $(wc -l < "$f") - 1 ))
  printf "%-42s %10d baris\n" "$(basename "$f")" "$rows"
  n=$((n+1))
done
echo "Jumlah file: $n (diharapkan 12)"
echo
echo "=== Cek privasi ==="
if grep -il "customer_id" "$D"/*.csv >/dev/null 2>&1; then
  echo "GAGAL: kolom customer_id ditemukan di:"; grep -il "customer_id" "$D"/*.csv
else
  echo "LULUS: tidak ada kolom customer_id di file mana pun"
fi
for x in compliance_alerts portfolio_performance_customer; do
  [ -e "$D/$x.csv" ] && echo "GAGAL: $x.csv tidak boleh diekspor" || echo "LULUS: $x.csv tidak diekspor"
done
ls "$D"/.*.tmp >/dev/null 2>&1 && echo "PERINGATAN: ada file .tmp sisa" || echo "LULUS: tidak ada file .tmp sisa"
