#!/usr/bin/env bash
# ================= CONTEKAN =================
# Membangun ulang SELURUH data peta (folder ../data, file *.b64.txt) dari sumber terbuka:
#   OpenStreetMap (download.openstreetmap.fr) × Kontur Population × Mapzen Terrain Tiles (AWS).
# Butuh: Python 3.10+, curl, gunzip, dan  pip install osmium shapely numpy pillow h3
# Ruang disk kerja ±2 GB, RAM ±8 GB, waktu ±30–60 menit (tergantung internet & CPU).
#
# Cara pakai (terminal VS Code, dari folder peta-papua):   bash tools/jalankan_semua.sh
#
# Bagian yang bisa diganti (cari "GANTI:"):
# 1. Folder kerja unduhan      → KERJA        (bawaan: peta-papua/_kerja, tidak ikut git)
# 2. Versi data populasi       → KONTUR_TGL   (bawaan: 20261201 ← dipakai sekarang)
# 3. Jumlah unduhan paralel    → PARALEL      (bawaan: 8 ← dipakai | 4 jaringan lambat | 16 cepat)
# ============================================
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
export KERJA="${KERJA:-$HERE/../_kerja}"          # GANTI: folder kerja
export KONTUR_TGL="${KONTUR_TGL:-20261201}"       # GANTI: versi Kontur (lihat data.humdata.org, "Kontur Population")
PARALEL="${PARALEL:-8}"                           # GANTI: jumlah unduhan paralel
EKSTRAK_ID="papua west_papua highland_papua central_papua southwest_papua south_papua"
mkdir -p "$KERJA"/osm "$KERJA"/pop "$KERJA"/dem/8 "$KERJA"/dem/10 "$KERJA"/dem/12 "$KERJA"/work

echo "== 1/8 Unduh ekstrak OpenStreetMap"
for p in $EKSTRAK_ID; do
  curl -fsSL --retry 3 -o "$KERJA/osm/$p.osm.pbf" "https://download.openstreetmap.fr/extracts/asia/indonesia/${p}-latest.osm.pbf"
done
curl -fsSL --retry 3 -o "$KERJA/osm/papua_new_guinea.osm.pbf" "https://download.openstreetmap.fr/extracts/oceania/papua_new_guinea-latest.osm.pbf"

echo "== 2/8 Unduh populasi Kontur (H3 400 m)"
for c in ID PG; do
  f="kontur_population_${c}_${KONTUR_TGL}.gpkg"
  if [ ! -s "$KERJA/pop/$f" ]; then
    curl -fsSL --retry 3 -o "$KERJA/pop/$f.gz" "https://geodata-eu-central-1-kontur-public.s3.amazonaws.com/kontur_datasets/$f.gz"
    gunzip -f "$KERJA/pop/$f.gz"
  fi
done

echo "== 3/8 Unduh DEM pulau (terrarium z8)"
for x in $(seq 219 235); do for y in $(seq 127 136); do echo "$x $y"; done; done |
  xargs -P "$PARALEL" -n 2 sh -c 'curl -fsS --retry 3 -o "$KERJA/dem/8/$0_$1.png" "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/8/$0/$1.png" || true'

echo "== 4/8 Baca ekstrak OSM"
for p in $EKSTRAK_ID papua_new_guinea; do
  python3 "$HERE/extract.py" "$KERJA/osm/$p.osm.pbf" "$KERJA/work/$p.pkl"
done

echo "== 5/8 Garis pantai & penggabungan"
python3 "$HERE/coast.py"
python3 "$HERE/merge.py"

echo "== 6/8 Unduh DEM detail kota (z10 & z12)"
python3 "$HERE/dem_list.py"
for z in 10 12; do
  xargs -P "$PARALEL" -n 2 sh -c 'curl -fsS --retry 3 -o "$KERJA/dem/'"$z"'/$0_$1.png" "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/'"$z"'/$0/$1.png" || true' < "$KERJA/work/dl$z.txt"
done

echo "== 7/8 Bangun data peta"
python3 "$HERE/build.py"
python3 "$HERE/patch_base.py"

echo "== 8/8 Validasi & kemas ke data/ (teks base64)"
python3 "$HERE/decode.py" | tail -3
python3 "$HERE/kemas.py"
echo "Selesai. Data baru ada di $HERE/../data"
