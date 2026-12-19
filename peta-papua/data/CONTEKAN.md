# CONTEKAN data peta

Setiap file `*.b64.txt` di folder ini adalah **teks base64** (baris 76 karakter) dari data biner
ber-gzip. Teks dipakai karena bisa dilayani hosting mana pun (Live Server, GitHub Pages,
artifact claude.ai); halaman mendekode base64 → gzip → data. Jangan diedit manual.
Dibuat oleh `tools/build.py` → `tools/patch_base.py` → `tools/kemas.py`.
Bangun ulang: `bash tools/jalankan_semua.sh`. Validasi: `python3 tools/decode.py data/`.

| File | Ukuran | Isi (setelah base64 + gzip dibuka) |
|---|---|---|
| `base.b64.txt` | ±3,5 MB | JSON seluruh pulau: indeks chunk, garis pantai, provinsi, kabupaten, sungai, danau, jalan utama + graf rute, tempat, puncak, bandara, fasilitas, populasi, nama jalan |
| `dem.b64.txt` | ±3,1 MB | DEM pulau 2048 × 1151, Int16 little-endian (meter), baris utara → selatan |
| `p/00.b64.txt … p/27.b64.txt` | ±1,7 MB/paket | 5.300 chunk detail (bangunan, jalan, sungai, area, fasilitas, populasi, DEM kota) |

## Proyeksi (harus sama di `index.html` dan `tools/build.py`)
Web Mercator terskala, pusat 140° BT, 4° LS, satuan meter adegan:
```
K  = cos(4°)
x  = (R·lon_rad − R·140°_rad) · K
y  = (R·ln(tan(π/4 + lat/2)) − R·ln(tan(π/4 − 2°))) · K       R = 6378137
jarak sebenarnya = jarak adegan × cos(lat) / K
```
Koordinat di `base` dalam satuan 5 m (QB), di chunk dalam satuan 0,25 m (Q).

## Chunk (`p/NN.b64.txt`)
Satu chunk = satu tile web-mercator zoom 12 (±9,8 km). Satu paket = gabungan blob gzip beberapa chunk.
Baris indeks di `base.chunks` (offset & panjang dihitung pada byte paket setelah base64 dibuka):
`[tx, ty, paket, offset, panjang, jmlBangunan, jmlJalan, panjangJalan_m, jmlPOI, populasi, ukuranDEM, ox, oy]`.
Blob = gzip dari: `PPC2` · tabel string · DEM (0/33/65/129 sel, selisih zigzag) ·
bangunan (jumlah titik, tipe, tinggi×2, flag, [nama], titik selisih) ·
jalan (kelas, flag, nama, ref, titik) · sungai · area · garis lain · fasilitas · populasi.

### Kode kelas
- **Bangunan**: 0 umum · 1 rumah · 2 pondok · 3 komersial · 4 kantor/publik · 5 pendidikan · 6 kesehatan · 7 gereja · 8 masjid · 9 ibadah lain · 10 industri · 11 apartemen/hotel · 12 transportasi · 13 olahraga · 14 militer · 15 atap/garasi · 16 konstruksi
- **Jalan**: 0 tol · 1 trunk · 2 primer · 3 sekunder · 4 tersier · 5 desa · 6 permukiman · 7 lingkungan · 8 servis · 9 track · 10 setapak · 11 pembangunan; flag 1 jembatan · 2 terowongan · 4 satu arah · 8 tak beraspal · 16 penghubung · 32 bundaran
- **Fasilitas**: lihat `base.cats` (1 Rumah sakit … 32 Listrik & utilitas)
